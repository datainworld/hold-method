#!/usr/bin/env python3
"""HOLD 보호 경로 훅 (PreToolUse) — 원칙 H1 "사람의 역할", 규칙 R01·R04·R10.

사람이 소유한 경로(계약, 채점 기준, 이해관계자 정의서, 설정)를 에이전트가 고치려 하면
도구 실행 전에 막고, 이유와 할 일을 에이전트에게 돌려줍니다.

- 파일 도구(Edit, Write, MultiEdit, NotebookEdit): 대상 경로로 판정 (정확)
- Bash: 셸 명령을 단순 명령으로 해석해(shlex), 쓰기형 명령·리다이렉션·인터프리터 코드가 보호 경로를
  가리키면 차단. 글롭(`.c?aude/`), 중괄호(`{a,b}`), 대소문자·NTFS 변형(`HOLD.TOML`, `hold.toml::$DATA`),
  git 읽기 명령의 쓰기 옵션(`git show --output=…`)도 본다. 해석할 수 없는 명령에 보호 경로가 보이면 막는다.
  정적 해석이라 변수로 조립한 경로, 스크립트 파일 안의 쓰기는 여전히 못 본다 (알려진 한계, 부록 B).

종료 코드 0 = 허용, 2 = 차단 (stderr 메시지가 에이전트에게 전달됨).
보호 경로 목록은 hold.toml 의 [protect].paths 에서 읽습니다.
"""
from __future__ import annotations

import fnmatch
import json
import os
import re
import shlex
import sys
import time
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    tomllib = None  # type: ignore[assignment]

DEFAULT_PROTECTED = [
    "app/contracts/",
    "tests/contracts/",
    "tests/golden/",
    "tests/evals/",
    "docs/architecture/stakeholders.md",
    "hold.toml",
    ".importlinter",
    ".claude/",
]
FILE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
# 파일을 바꿀 수 있는 명령 (인자에 보호 경로가 보이면 차단)
WRITE_COMMANDS = {
    "tee", "rm", "rmdir", "unlink", "shred", "mv", "cp", "install", "ln", "rsync", "truncate", "chmod", "chown",
    "touch", "dd", "patch", "set-content", "out-file", "add-content", "remove-item", "move-item", "copy-item",
    "new-item", "rename-item", "clear-content",
}
IN_PLACE = {"sed": ("-i", "--in-place"), "perl": ("-i", "-pi"), "ruby": ("-i",)}
INTERPRETERS = {"python", "python3", "py", "node", "deno", "bun", "perl", "ruby", "php", "pwsh", "powershell"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
WRAPPERS = {"env", "command", "exec", "time", "nohup", "sudo", "nice", "builtin", "xargs", "timeout", "stdbuf", "setsid"}
GIT_WRITE_SUBS = {"checkout", "restore", "rm", "mv", "apply", "am", "reset", "clean", "stash", "switch"}
GIT_WRITE_OPTS = ("--output", "-o", "--output-directory", "--ext-diff")
GLOB_META = set("*?[")
_STREAM = re.compile(r":(?::?\$data|[^/:]*)$", re.I)


class ParseError(Exception):
    pass


MESSAGE = (
    "{path} 는 사람이 소유한 파일입니다 (HOLD H1). 수정하지 마세요.\n"
    "변경이 필요하면 작업을 멈추고, 무엇을 왜 바꿔야 하는지와 선택지를 사람에게 보고하세요.\n"
    "계약이나 채점 기준이 원인이라면 changes/ 아래에 intent.md 초안을 제안하는 것도 방법입니다."
)


def project_root() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()


def load_config(root: Path) -> dict:
    cfg_file = root / "hold.toml"
    if tomllib is None or not cfg_file.exists():
        return {}
    with cfg_file.open("rb") as fh:
        return tomllib.load(fh)


def protected_paths(cfg: dict) -> list[str]:
    paths = cfg.get("protect", {}).get("paths") or DEFAULT_PROTECTED
    return [p.replace("\\", "/") for p in paths]


def norm(p: str) -> str:
    """대소문자·구분자·NTFS 대체 스트림·끝의 점과 공백을 정규화한 posix 문자열 (Windows 에서 같은 파일을 가리키는 변형)."""
    s = p.replace("\\", "/").strip().strip("'\"")
    last = s.rsplit("/", 1)[-1]
    if ":" in last:
        s = s[: len(s) - len(last)] + _STREAM.sub("", last)
    parts = [seg.rstrip(" .") if seg not in (".", "..") else seg for seg in s.split("/")]
    return "/".join(parts).casefold()


def to_relative(raw: str, root: Path) -> str:
    raw = raw.replace("\\", "/")
    p = Path(raw)
    if p.is_absolute() or re.match(r"^[A-Za-z]:/", raw):
        try:
            return Path(os.path.normpath(raw)).resolve().relative_to(root).as_posix()
        except (ValueError, OSError):
            try:
                rn, pn = norm(str(root)), norm(os.path.normpath(raw).replace("\\", "/"))
                rn = re.sub(r"^[a-z]:", "", rn)
                pn = re.sub(r"^[a-z]:", "", pn)
                if pn.startswith(rn.rstrip("/") + "/"):
                    return pn[len(rn.rstrip("/")) + 1:]
            except Exception:  # noqa: BLE001
                pass
            return p.as_posix()  # 프로젝트 밖 경로: 보호 대상 아님
    return Path(os.path.normpath(raw)).as_posix()


def is_protected(rel: str, protected: list[str]) -> str | None:
    n = norm(rel)
    n = re.sub(r"^(?:\./)+", "", n)
    for p in protected:
        pn = norm(p)
        if p.endswith("/"):
            pn = pn.rstrip("/")
            if n == pn or n.startswith(pn + "/"):
                return p
        elif n == pn:
            return p
    return None


def expand_braces(tok: str) -> list[str]:
    m = re.search(r"\{([^{}]*,[^{}]*)\}", tok)
    if not m:
        return [tok]
    out: list[str] = []
    for alt in m.group(1).split(","):
        out += expand_braces(tok[: m.start()] + alt + tok[m.end():])
    return out[:64]


def token_hit(tok: str, root: Path, protected: list[str]) -> str | None:
    """토큰이 보호 경로를 가리키면 그 보호 항목을. 그대로의 경로, --opt=값, 중괄호, 글롭, 대소문자 변형을 본다."""
    if tok.startswith("-"):
        if "=" not in tok:
            return None
        tok = tok.split("=", 1)[1]
    for t in expand_braces(tok):
        if not t:
            continue
        rel = to_relative(t, root)
        hit = is_protected(rel, protected)
        if hit:
            return hit
        if GLOB_META & set(t):
            segs = re.sub(r"^(?:\./)+", "", norm(rel)).split("/")
            for p in protected:
                psegs = norm(p).rstrip("/").split("/")
                if len(segs) >= len(psegs):
                    # 같은 깊이까지 패턴이 보호 경로와 맞고, 폴더 보호이거나 깊이가 같으면
                    if fnmatch.fnmatchcase("/".join(psegs), "/".join(segs[: len(psegs)])) and \
                            (p.endswith("/") or len(segs) == len(psegs)):
                        return p
                elif fnmatch.fnmatchcase("/".join(psegs[: len(segs)]), "/".join(segs)):
                    return p  # 더 짧은 패턴(예: rm -rf a*)은 보호 경로를 통째로 지울 수 있다
    return None


def mentions(text: str, protected: list[str]) -> str | None:
    """명령 문자열 어딘가에 보호 경로가 글자로 들어 있는가 (해석 실패·인터프리터 코드용, 대소문자 무시)."""
    n = norm(text)
    for p in protected:
        pn = norm(p).rstrip("/")
        if pn and pn in n:
            return p
    return None


def split_commands(cmd: str, depth: int = 0) -> list[tuple[list[str], list[str]]]:
    """셸 명령을 (argv, 쓰기 리다이렉션 대상) 목록으로. 연산자, 명령·프로세스 치환, bash -c, 래퍼(env 등)를 다룬다."""
    if depth > 4:
        raise ParseError("중첩이 너무 깊습니다")
    text = (cmd.replace("\\\r\n", " ").replace("\\\n", " ").replace("`", " ; ")
            .replace("\r\n", "\n").replace("\n", " ; "))
    lex = shlex.shlex(text, posix=True, punctuation_chars=";&|()<>")
    lex.whitespace_split = True
    try:
        tokens = list(lex)
    except ValueError as e:
        raise ParseError(str(e)) from e
    out: list[tuple[list[str], list[str]]] = []
    cur: list[str] = []
    redirects: list[str] = []
    expect = False
    for tok in tokens:
        if tok and set(tok) <= set(";&|()<>"):
            if "(" in tok or ")" in tok or set(tok) & set(";|") or tok in ("&", "&&"):
                if cur or redirects:
                    out.extend(_finish(cur, redirects, depth))
                cur, redirects, expect = [], [], False
                continue
            expect = ">" in tok          # > >> &> >| 는 쓰기 대상, < 는 읽기
            continue
        if expect:
            if tok not in ("/dev/null", "&1", "&2", "1", "2") and not re.fullmatch(r"&\d", tok):
                redirects.append(tok)
            expect = False
            continue
        if tok == "$":
            continue
        cur.append(tok)
    if cur or redirects:
        out.extend(_finish(cur, redirects, depth))
    return out


def _finish(tokens: list[str], redirects: list[str], depth: int) -> list[tuple[list[str], list[str]]]:
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", t):
            i += 1
            continue
        if t.rsplit("/", 1)[-1] in WRAPPERS:
            i += 1
            while i < len(tokens) and tokens[i].startswith("-"):
                i += 1
            if t.rsplit("/", 1)[-1] == "timeout" and i < len(tokens):
                i += 1
            continue
        break
    argv = tokens[i:]
    result = [(argv, redirects)]
    for t in tokens + redirects:
        for m in re.finditer(r"[$<>]\((.*)\)", t, re.S):
            result += split_commands(m.group(1), depth + 1)
    if argv and argv[0].rsplit("/", 1)[-1] in SHELLS:
        for j, a in enumerate(argv[1:], 1):
            if a == "-c" or (a.startswith("-") and not a.startswith("--") and "c" in a[1:]):
                if j + 1 < len(argv):
                    result += split_commands(argv[j + 1], depth + 1)
                break
    if argv and argv[0] == "eval":
        result += split_commands(" ".join(argv[1:]), depth + 1)
    return result


def check_bash(cmd: str, root: Path, protected: list[str]) -> str | None:
    """보호 경로를 바꿀 수 있는 셸 명령이면 차단 메시지를, 아니면 None."""
    tail = "\n(셸 명령으로 보호 경로를 바꾸는 것도 같은 규칙입니다.)"
    try:
        cmds = split_commands(cmd)
    except ParseError:
        hit = mentions(cmd, protected)
        return MESSAGE.format(path=hit) + "\n(명령을 해석할 수 없는데 보호 경로가 들어 있어 막았습니다. 단순한 형태로 다시 실행하세요.)" if hit else None
    for argv, redirects in cmds:
        for r in redirects:
            hit = token_hit(r, root, protected)
            if hit:
                return MESSAGE.format(path=r) + "\n(셸 리다이렉션으로 보호 경로를 바꾸는 것도 같은 규칙입니다.)"
        if not argv:
            continue
        exe = argv[0].rsplit("/", 1)[-1].casefold()
        exe = re.sub(r"\.exe$", "", exe)
        args = argv[1:]
        hits = [h for h in (token_hit(a, root, protected) for a in args) if h]
        if exe in WRITE_COMMANDS and hits:
            return MESSAGE.format(path=hits[0]) + tail
        if exe in IN_PLACE and hits and any(a == o or a.startswith(o) for a in args for o in IN_PLACE[exe]):
            return MESSAGE.format(path=hits[0]) + tail
        if exe == "git" and len(args) >= 1:
            sub_i = next((k for k, a in enumerate(args) if not a.startswith("-")), None)
            sub = args[sub_i] if sub_i is not None else ""
            rest = args[sub_i + 1:] if sub_i is not None else []
            if sub in GIT_WRITE_SUBS and (hits or sub in ("clean",) and mentions(cmd, protected)):
                return MESSAGE.format(path=(hits or [mentions(cmd, protected)])[0]) + tail
            for a in rest:
                for o in GIT_WRITE_OPTS:
                    if a == o or a.startswith(o + "="):
                        val = a.split("=", 1)[1] if "=" in a else (rest[rest.index(a) + 1] if rest.index(a) + 1 < len(rest) else "")
                        h = token_hit(val, root, protected) if val else None
                        if h or (a.startswith("--ext-diff") and hits):
                            return MESSAGE.format(path=h or hits[0]) + "\n(git 출력 옵션으로 보호 경로에 쓰는 것도 같은 규칙입니다.)"
        if exe.startswith("python") and exe not in INTERPRETERS:
            exe = "python"
        if exe in INTERPRETERS:
            code_flags = ("-c", "-e", "--eval", "-Command", "-command", "-r")
            for j, a in enumerate(args):
                if a in code_flags and j + 1 < len(args):
                    hit = mentions(args[j + 1], protected)
                    if hit:
                        return MESSAGE.format(path=hit) + "\n(인라인 코드로 보호 경로를 여는 것도 막습니다. 읽기만 할 때는 cat·grep 을 쓰세요.)"
    return None


def log(root: Path, cfg: dict, record: dict) -> None:
    rel = cfg.get("paths", {}).get("hook_log", ".hold/logs/hooks.jsonl")
    try:
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **record}, ensure_ascii=False) + "\n")
    except OSError:
        pass  # 로그 실패는 판정에 영향을 주지 않음


def check(data: dict, root: Path, cfg: dict) -> tuple[bool, str]:
    """(허용 여부, 메시지)를 돌려준다."""
    tool = data.get("tool_name", "")
    tool_input = data.get("tool_input") or {}
    protected = protected_paths(cfg)

    if tool in FILE_TOOLS:
        raw = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
        if not raw:
            return True, ""
        rel = to_relative(raw, root)
        hit = is_protected(rel, protected)
        if hit:
            return False, MESSAGE.format(path=rel)
        return True, ""

    if tool == "Bash":
        msg = check_bash(tool_input.get("command") or "", root, protected)
        if msg:
            return False, msg
        return True, ""

    return True, ""


def main() -> int:
    root = project_root()
    cfg = load_config(root)
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0  # 입력을 읽지 못하면 막지 않는다 (훅 고장이 작업을 멈추지 않게)
    allowed, message = check(data, root, cfg)
    if not allowed:
        log(root, cfg, {"hook": "protect_paths", "verdict": "block", "tool": data.get("tool_name"), "detail": message.splitlines()[0]})
        print(message, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

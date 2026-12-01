#!/usr/bin/env python3
"""HOLD 보호 경로 훅 (PreToolUse) — 원칙 H1 "사람의 역할", 규칙 R1 (사람 소유 파일은 고치지 않는다).

사람이 소유한 경로(계약, 채점 기준, 이해관계자 정의서, 승인 기록, 설정, 검사 스크립트)를 에이전트가
고치려 하면 도구 실행 전에 막고, 이유와 할 일을 에이전트에게 돌려줍니다.

- 파일 도구(Edit, Write, MultiEdit, NotebookEdit): 대상 경로로 판정 (대소문자·NTFS 변형 정규화)
- Bash: 명령을 단순 명령으로 해석해(shlex) 판정합니다.
  · 작업 폴더: 훅 입력의 cwd 와 명령 안의 cd/pushd, git -C 를 따라간다
  · 지우기·옮기기(rm, mv, git checkout -- …, find -delete …)는 보호 경로의 **상위 폴더**를 가리켜도 막는다
  · 복사(cp, rsync, install)는 **대상**만 본다 (보호 경로에서 읽어 복사하는 것은 허용)
  · 쓰기 리다이렉션, sed -i, tee, dd of=, curl -o, tar -C, PowerShell 쓰기 명령
  · 인터프리터 코드(python -c, 히어독 `python - <<'PY'`, node -e …)에 보호 경로가 보이면 막는다
  · 히어독 본문은 셸·인터프리터에 들어갈 때만 코드로 보고, 그 밖에는 데이터로 본다 (커밋 메시지 등)
  · 복합문(if/for/{ }), 래퍼(env, sudo -u, nice -n, uv run …), 중첩 셸, 명령 치환을 따라간다
  · 보호 경로에 커밋하지 않은 변경이 있으면 작업 트리 전체를 되돌리는 git 명령(reset --hard, stash, clean)을 막는다
  · 사람만 실행하는 스크립트(hold_init.py, approve.py)는 막는다
  해석할 수 없는 명령은, 보호 경로와 쓰기형 단어가 함께 보일 때만 막는다.
- 실행 전 보호 경로의 스냅샷을 남기고, post_edit.py 가 Bash 실행 뒤 비교해 바뀐 보호 파일을 바로 보고한다
  (정적 해석이 놓친 쓰기 — 변수로 조립한 경로, 스크립트 파일, 포매터 — 를 결과로 잡는다).

설정(hold.toml)을 읽지 못하면 기본 보호 목록으로 판정하고 경고한다 (fail-closed). 훅 자체가 실패하면 막는다.
종료 코드 0 = 허용, 2 = 차단 (stderr 메시지가 에이전트에게 전달됨).
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import time
from dataclasses import dataclass, field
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
    "docs/architecture/module-map.md",
    "docs/hold/approvals.toml",
    "docs/hold/kit.lock.json",
    "docs/hold/snapshots/",
    "hold.toml",
    ".importlinter",
    ".pre-commit-config.yaml",
    ".claude/",
    "scripts/check_views.py",
    "scripts/gen_views.py",
    "scripts/gen_dashboard.py",
    "scripts/approve.py",
]
HUMAN_ONLY_SCRIPTS = {"hold_init.py", "approve.py"}
FILE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}

DELETE_LIKE = {"rm", "rmdir", "unlink", "shred", "del", "erase", "rd", "ri", "remove-item", "chmod", "chown", "chgrp"}
MOVE_LIKE = {"mv", "move", "move-item", "mi", "rename-item", "ren", "rni"}
COPY_LIKE = {"cp", "install", "rsync", "copy-item", "copy", "cpi", "ln", "xcopy", "robocopy"}
DIRECT_WRITE = {"tee", "truncate", "touch", "patch", "set-content", "sc", "out-file", "add-content", "ac",
                "new-item", "ni", "clear-content", "clc"}
FORMATTERS = {"black", "ruff", "prettier", "isort", "autopep8", "yapf", "eslint", "biome", "dprint"}
OPT_TARGET = {  # 쓰기 대상이 옵션 값으로 오는 명령: (옵션들, 상위 폴더도 막나)
    "curl": (("-o", "--output"), False),
    "wget": (("-O", "--output-document", "-P", "--directory-prefix"), True),
    "unzip": (("-d",), True),
    "tar": (("-C", "--directory"), True),
}
IN_PLACE_SHORT = {"sed": "i", "perl": "i", "ruby": "i"}
CODE_FLAGS = {"node": ("-e", "--eval", "-p", "--print"), "deno": ("eval",), "bun": ("-e", "--eval"),
              "perl": ("-e", "-E"), "ruby": ("-e",), "php": ("-r",),
              "pwsh": ("-command", "-c"), "powershell": ("-command", "-c")}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
WRAPPERS = {"env", "command", "exec", "time", "nohup", "sudo", "doas", "nice", "ionice", "builtin", "xargs",
            "timeout", "stdbuf", "setsid", "chronic", "unbuffer"}
WRAPPER_VALUE_OPTS = {"-u", "--user", "-g", "--group", "-n", "--adjustment", "-s", "--signal", "-k", "--kill-after",
                      "-C", "--chdir", "-I", "-i", "-L", "-d", "-P", "-E", "-c", "-t"}
RUNNERS = {"uv", "poetry", "pdm", "hatch", "pipenv", "rye", "pipx", "conda"}   # <runner> run …
RESERVED = {"if", "then", "else", "elif", "fi", "for", "while", "until", "do", "done", "case", "esac",
            "{", "}", "!", "function", "select", "in"}
GIT_VALUE_GLOBALS = {"-c", "-C", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}
GIT_PATH_WRITE = {"checkout", "restore", "rm", "mv", "clean"}
GIT_TREE_RESET = {"reset", "stash", "clean", "checkout", "restore", "switch"}
GIT_OUTPUT_SUBS = {"show", "diff", "log", "format-patch", "archive", "bundle", "cat-file"}
GIT_OUTPUT_OPTS = ("--output", "-o", "--output-directory")
WRITE_HINT = re.compile(r"\b(rm|mv|cp|tee|sed|perl|truncate|chmod|dd|git|python\d*|node|Remove-Item|Set-Content|Out-File)\b|>")
GLOB_META = set("*?[")
_STREAM = re.compile(r":(?::?\$data|[^/:]*)$", re.I)
HEREDOC = re.compile(r"(?<!<)<<(?!<)(-?)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")
SNAP = ".hold/logs/protect_snap.json"

MESSAGE = (
    "{path} 는 사람이 소유한 파일입니다 (HOLD H1). 수정하지 마세요.\n"
    "변경이 필요하면 작업을 멈추고, 무엇을 왜 바꿔야 하는지와 선택지를 사람에게 보고하세요.\n"
    "계약이나 채점 기준이 원인이라면 changes/ 아래에 spec.md 초안을, 결정이 필요하면 docs/issues/ 에 "
    "'결정 필요' 이슈를 제안하세요."
)


class ParseError(Exception):
    pass


@dataclass
class SimpleCmd:
    argv: list[str]
    redirects: list[str] = field(default_factory=list)   # 쓰기 리다이렉션 대상
    stdin_code: list[str] = field(default_factory=list)  # 히어독·히어스트링 본문


# ── 설정 ─────────────────────────────────────────────────────────────

def project_root() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()


def load_config(root: Path) -> tuple[dict, str | None]:
    """(설정, 오류 메시지). 읽지 못하면 빈 설정과 오류를 돌려준다 — 판정은 기본 목록으로 (fail-closed)."""
    cfg_file = root / "hold.toml"
    if not cfg_file.exists():
        return {}, None
    if tomllib is None:
        return {}, "Python 3.11 미만이라 hold.toml 을 읽지 못했습니다. 기본 보호 목록으로 판정합니다."
    try:
        with cfg_file.open("rb") as fh:
            return tomllib.load(fh), None
    except Exception as e:  # noqa: BLE001
        return {}, f"hold.toml 을 읽지 못했습니다 ({e}). 기본 보호 목록으로 판정합니다. 사람에게 알리세요."


def protected_paths(cfg: dict, root: Path | None = None) -> list[str]:
    paths = cfg.get("protect", {}).get("paths") or DEFAULT_PROTECTED
    out = []
    for p in paths:
        p = str(p).replace("\\", "/")
        if root is not None and not p.endswith("/") and (root / p).is_dir():
            p += "/"   # 폴더인데 끝 '/' 를 빠뜨린 경우
        out.append(p)
    return out


# ── 경로 ─────────────────────────────────────────────────────────────

def norm(p: str) -> str:
    """대소문자·구분자·NTFS 대체 스트림·끝의 점과 공백을 정규화한 posix 문자열 (Windows 에서 같은 파일을 가리키는 변형)."""
    s = p.replace("\\", "/").strip().strip("'\"")
    last = s.rsplit("/", 1)[-1]
    if ":" in last:
        s = s[: len(s) - len(last)] + _STREAM.sub("", last)
    parts = [seg.rstrip(" .") if seg not in (".", "..") else seg for seg in s.split("/")]
    return "/".join(parts).casefold()


def to_relative(raw: str, root: Path, base: str = ".") -> str:
    """프로젝트 루트 기준 상대 경로. base 는 루트 기준 작업 폴더."""
    raw = raw.replace("\\", "/")
    if raw.startswith("~"):
        return raw  # 홈 폴더: 프로젝트 밖
    is_abs = raw.startswith("/") or bool(re.match(r"^[A-Za-z]:/", raw))
    joined = raw if is_abs else os.path.join(str(root), base, raw)
    try:
        return Path(os.path.normpath(joined)).resolve().relative_to(root).as_posix()
    except (ValueError, OSError):
        rn = re.sub(r"^[a-z]:", "", norm(str(root))).rstrip("/")
        pn = re.sub(r"^[a-z]:", "", norm(os.path.normpath(joined).replace("\\", "/")))
        if pn == rn:
            return "."
        if pn.startswith(rn + "/"):
            return pn[len(rn) + 1:]
        return "../" + raw  # 프로젝트 밖


def is_protected(rel: str, protected: list[str], ancestor: bool = False) -> str | None:
    """rel 이 보호 경로(또는 그 안)이면 그 항목. ancestor=True 면 보호 경로를 품은 상위 폴더도."""
    n = re.sub(r"^(?:\./)+", "", norm(rel)).rstrip("/")
    if n.startswith("../"):
        return None
    for p in protected:
        pn = norm(p).rstrip("/")
        if p.endswith("/"):
            if n == pn or n.startswith(pn + "/"):
                return p
        elif n == pn:
            return p
        if ancestor and (n in ("", ".") or pn.startswith(n + "/")):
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


def path_hit(tok: str, root: Path, protected: list[str], base: str = ".", ancestor: bool = False) -> str | None:
    """경로 토큰이 보호 경로를 가리키면 그 항목. --opt=값, 중괄호, 글롭, 대소문자 변형, 상위 폴더(ancestor)를 본다."""
    if tok.startswith("-"):
        if "=" not in tok:
            return None
        tok = tok.split("=", 1)[1]
    for t in expand_braces(tok):
        if not t:
            continue
        rel = to_relative(t, root, base)
        hit = is_protected(rel, protected, ancestor)
        if hit:
            return hit
        if GLOB_META & set(t):
            segs = re.sub(r"^(?:\./)+", "", norm(rel)).split("/")
            for p in protected:
                psegs = norm(p).rstrip("/").split("/")
                if len(segs) >= len(psegs):
                    if fnmatch.fnmatchcase("/".join(psegs), "/".join(segs[: len(psegs)])) and \
                            (p.endswith("/") or len(segs) == len(psegs)):
                        return p
                elif fnmatch.fnmatchcase("/".join(psegs[: len(segs)]), "/".join(segs)):
                    return p   # 짧은 패턴(rm -rf a*)은 보호 경로를 통째로 지울 수 있다
    return None


def mentions(text: str, protected: list[str]) -> str | None:
    """텍스트(인터프리터 코드 등)에 보호 경로가 경로 경계에 맞게 들어 있는가 (대소문자 무시)."""
    n = norm(text)
    for p in protected:
        pn = re.escape(norm(p).rstrip("/"))
        if pn and re.search(r"(?<![\w.~-])(?<!~/)" + pn + r"(?![\w.-])", n):
            return p
    return None


# ── 셸 해석 ──────────────────────────────────────────────────────────

def extract_heredocs(cmd: str) -> tuple[str, list[str]]:
    """히어독 본문을 떼어 내고 자리표시(__HOLD_HEREDOC_n__)로 바꾼다."""
    lines = cmd.replace("\r\n", "\n").split("\n")
    out, bodies = [], []
    i = 0
    while i < len(lines):
        line = lines[i]
        marks = list(HEREDOC.finditer(line))
        if not marks:
            out.append(line)
            i += 1
            continue
        new, last = [], 0
        delims = []
        for m in marks:
            new.append(line[last:m.start()] + f"<< __HOLD_HEREDOC_{len(bodies) + len(delims)}__")
            delims.append((m.group(3), m.group(1) == "-"))
            last = m.end()
        new.append(line[last:])
        out.append("".join(new))
        i += 1
        for delim, strip_tabs in delims:
            body = []
            while i < len(lines):
                cand = lines[i].lstrip("\t") if strip_tabs else lines[i]
                i += 1
                if cand.strip() == delim:
                    break
                body.append(lines[i - 1])
            bodies.append("\n".join(body))
    return "\n".join(out), bodies


def split_commands(cmd: str, depth: int = 0, bodies: list[str] | None = None) -> list[SimpleCmd]:
    if depth > 6:
        raise ParseError("중첩이 너무 깊습니다")
    if bodies is None:
        cmd, bodies = extract_heredocs(cmd)
    text = (cmd.replace("\\\r\n", " ").replace("\\\n", " ").replace("`", " ; ")
            .replace("\r\n", "\n").replace("\n", " ; "))
    lex = shlex.shlex(text, posix=True, punctuation_chars=";&|()<>")
    lex.whitespace_split = True
    try:
        tokens = list(lex)
    except ValueError as e:
        raise ParseError(str(e)) from e
    out: list[SimpleCmd] = []
    cur: list[str] = []
    sc = SimpleCmd([])
    expect = None   # "write" | "read" | "heredoc" | "herestring"
    for tok in tokens:
        if tok and set(tok) <= set(";&|()<>"):
            if ">" in tok:
                expect = "write"            # > >> &> >| 2>
                continue
            if tok in ("<<", "<<-"):
                expect = "heredoc"
                continue
            if tok == "<<<":
                expect = "herestring"
                continue
            if tok == "<":
                expect = "read"
                continue
            if cur or sc.redirects or sc.stdin_code:
                sc.argv = cur
                out.extend(_finish(sc, depth, bodies))
            cur, sc, expect = [], SimpleCmd([]), None
            continue
        if expect == "write":
            if tok not in ("/dev/null", "&1", "&2", "1", "2", "-") and not re.fullmatch(r"&?\d", tok):
                sc.redirects.append(tok)
            expect = None
            continue
        if expect == "heredoc":
            m = re.fullmatch(r"__HOLD_HEREDOC_(\d+)__", tok)
            if m and int(m.group(1)) < len(bodies):
                sc.stdin_code.append(bodies[int(m.group(1))])
            expect = None
            continue
        if expect == "herestring":
            sc.stdin_code.append(tok)
            expect = None
            continue
        if expect == "read":
            expect = None
            continue
        if tok == "$":
            continue
        cur.append(tok)
    if cur or sc.redirects or sc.stdin_code:
        sc.argv = cur
        out.extend(_finish(sc, depth, bodies))
    return out


def _strip_prefix(tokens: list[str]) -> list[str]:
    """예약어, 변수 대입, 래퍼(env, sudo -u x, nice -n 10, uv run …)를 벗긴 argv."""
    i = 0
    while i < len(tokens):
        t = tokens[i]
        base = t.rsplit("/", 1)[-1]
        if t in RESERVED:
            i += 1
            continue
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", t):
            i += 1
            continue
        if base in WRAPPERS:
            i += 1
            while i < len(tokens) and tokens[i].startswith("-"):
                i += 2 if tokens[i] in WRAPPER_VALUE_OPTS and "=" not in tokens[i] else 1
            if base == "timeout" and i < len(tokens):
                i += 1   # 시간 값
            continue
        if base in RUNNERS and i + 1 < len(tokens) and tokens[i + 1] in ("run", "exec"):
            i += 2
            while i < len(tokens) and tokens[i].startswith("-"):
                i += 1
            continue
        break
    return tokens[i:]


def _finish(sc: SimpleCmd, depth: int, bodies: list[str]) -> list[SimpleCmd]:
    argv = _strip_prefix(sc.argv)
    sc.argv = argv
    result = [sc]
    for t in argv + sc.redirects:
        for m in re.finditer(r"[$<>]\((.*)\)", t, re.S):
            result += split_commands(m.group(1), depth + 1, bodies)
    if not argv:
        return result
    exe = exe_name(argv[0])
    if exe in SHELLS:
        for j, a in enumerate(argv[1:], 1):
            if a == "-c" or (a.startswith("-") and not a.startswith("--") and a.endswith("c")):
                if j + 1 < len(argv):
                    result += split_commands(argv[j + 1], depth + 1, bodies)
                break
        else:
            for code in sc.stdin_code:   # bash <<EOF … EOF
                result += split_commands(code, depth + 1, [])
    if exe == "eval":
        result += split_commands(" ".join(argv[1:]), depth + 1, bodies)
    if exe == "cmd" and len(argv) > 2 and argv[1].casefold() in ("/c", "/k"):
        result += split_commands(" ".join(argv[2:]), depth + 1, bodies)
    return result


def exe_name(tok: str) -> str:
    e = tok.replace("\\", "/").rsplit("/", 1)[-1].casefold()
    e = re.sub(r"\.(exe|cmd|bat|ps1)$", "", e)
    if re.fullmatch(r"python\d*(\.\d+)?|py", e):
        return "python"
    return e


def operands(args: list[str]) -> list[str]:
    """옵션이 아닌 인자 ('--' 뒤는 모두 인자)."""
    out, after = [], False
    for a in args:
        if after:
            out.append(a)
        elif a == "--":
            after = True
        elif not a.startswith("-") or a == "-":
            out.append(a)
    return out


def interpreter_code(exe: str, args: list[str], sc: SimpleCmd) -> list[str]:
    code: list[str] = []
    if exe == "python":
        for j, a in enumerate(args):
            if re.fullmatch(r"-[A-Za-z]*c", a) and j + 1 < len(args):
                code.append(args[j + 1])
                break
            if not a.startswith("-"):
                break
        if not operands(args) or "-" in args:
            code += sc.stdin_code
    elif exe in CODE_FLAGS:
        flags = CODE_FLAGS[exe]
        for j, a in enumerate(args):
            if a.casefold() in flags and j + 1 < len(args):
                code.append(" ".join(args[j + 1:]) if exe in ("pwsh", "powershell") else args[j + 1])
        if not operands(args) or "-" in args:
            code += sc.stdin_code
    return code


def protected_dirty(root: Path, protected: list[str]) -> list[str]:
    """보호 경로에 커밋하지 않은 변경(추적 안 되는 파일 포함)이 있는가."""
    try:
        res = subprocess.run(["git", "status", "--porcelain", "--", *[p.rstrip("/") for p in protected]],
                             cwd=root, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return []
    return [line[3:] for line in res.stdout.splitlines() if line.strip()] if res.returncode == 0 else []


def check_bash(cmd: str, root: Path, protected: list[str], cwd: str = ".") -> str | None:
    """보호 경로를 바꿀 수 있는 셸 명령이면 차단 메시지를, 아니면 None."""
    tail = "\n(셸 명령으로 보호 경로를 바꾸는 것도 같은 규칙입니다.)"
    try:
        cmds = split_commands(cmd)
    except ParseError:
        hit = mentions(cmd, protected)
        if hit and WRITE_HINT.search(cmd):
            return MESSAGE.format(path=hit) + "\n(명령을 해석할 수 없는데 보호 경로와 쓰기형 명령이 함께 보여 막았습니다. 단순한 형태로 다시 실행하세요.)"
        return None
    base: str | None = cwd
    start = cwd
    for sc in cmds:
        argv = sc.argv
        if base is None and (argv or sc.redirects):
            # 해석할 수 없는 cd 뒤: 상대 경로를 판정할 수 없으므로 쓰기 흔적이 있으면 막는다
            words = argv + sc.redirects
            if sc.redirects or (argv and exe_name(argv[0]) in DELETE_LIKE | MOVE_LIKE | COPY_LIKE | DIRECT_WRITE | {"sed", "git", "python", "find"}):
                if any(not w.startswith("-") for w in words[1:] + sc.redirects):
                    return ("cd 대상을 해석할 수 없어(변수·~·글롭) 그 뒤의 쓰기 명령이 보호 경로를 건드리는지 판정하지 못했습니다. "
                            "프로젝트 루트 기준 경로로 다시 실행하세요.")
        b = base or "."
        for r in sc.redirects:
            hit = path_hit(r, root, protected, b)
            if hit:
                return MESSAGE.format(path=r) + "\n(셸 리다이렉션으로 보호 경로를 바꾸는 것도 같은 규칙입니다.)"
        if not argv:
            continue
        exe = exe_name(argv[0])
        args = argv[1:]
        ops = operands(args)

        if exe in ("cd", "pushd", "chdir", "set-location", "sl"):
            target = ops[0] if ops else "~"
            if re.search(r"[$~*?\[{`]", target) or target == "-":
                base = None
            else:
                rel = to_relative(target, root, b)
                base = None if rel.startswith("../") else rel
            continue
        if exe == "popd":
            base = start
            continue

        for t in argv:
            name = t.replace("\\", "/").rsplit("/", 1)[-1]
            if name == "approve.py" and "--list" in argv:
                continue                       # 승인 기록 대조(읽기)는 에이전트도 볼 수 있다
            if name in HUMAN_ONLY_SCRIPTS:
                return f"{t} 는 사람이 실행하는 스크립트입니다 (키트 설치·업그레이드, 승인 기록). 필요하면 멈추고 사람에게 요청하세요."

        def any_hit(items: list[str], ancestor: bool) -> str | None:
            for a in items:
                h = path_hit(a, root, protected, b, ancestor)
                if h:
                    return h
            return None

        if exe in DELETE_LIKE or exe in MOVE_LIKE:
            hit = any_hit(ops, True)
            if not hit and exe in MOVE_LIKE and len(ops) >= 2:
                dest = ops[-1]
                hit = any_hit([f"{dest.rstrip('/')}/{Path(s).name}" for s in ops[:-1]], False)
            if hit:
                return MESSAGE.format(path=hit) + tail
        if exe in COPY_LIKE:
            dest = None
            for j, a in enumerate(args):
                if a in ("-t", "--target-directory") and j + 1 < len(args):
                    dest = args[j + 1]
                elif a.startswith("--target-directory="):
                    dest = a.split("=", 1)[1]
            srcs = ops if dest else ops[:-1]
            dest = dest or (ops[-1] if len(ops) >= 2 else None)
            if dest:
                hit = path_hit(dest, root, protected, b) or any_hit(
                    [f"{dest.rstrip('/')}/{Path(s.rstrip('/')).name}" for s in srcs], False)
                if hit:
                    return MESSAGE.format(path=hit) + tail
        if exe in DIRECT_WRITE:
            hit = any_hit(ops, False)
            if hit:
                return MESSAGE.format(path=hit) + tail
        if exe == "dd":
            hit = any_hit([a[3:] for a in args if a.startswith("of=")], False)
            if hit:
                return MESSAGE.format(path=hit) + tail
        if exe in OPT_TARGET:
            opts, anc = OPT_TARGET[exe]
            vals = []
            for j, a in enumerate(args):
                for o in opts:
                    if a == o and j + 1 < len(args):
                        vals.append(args[j + 1])
                    elif a.startswith(o + "=") or (len(o) == 2 and a.startswith(o) and len(a) > 2 and not a.startswith("--")):
                        vals.append(a.split("=", 1)[1] if "=" in a else a[2:])
            hit = any_hit(vals, anc)
            if hit:
                return MESSAGE.format(path=hit) + tail
        if exe in FORMATTERS:
            hit = any_hit(ops, False)   # 보호 경로를 직접 적은 경우. 폴더 전체 포맷은 실행 뒤 결과 검사가 잡는다
            if hit:
                return MESSAGE.format(path=hit) + "\n(포매터·자동 수정으로 보호 경로를 바꾸는 것도 같은 규칙입니다. 설정에서 보호 경로를 제외하세요.)"
        if exe in IN_PLACE_SHORT:
            flag = IN_PLACE_SHORT[exe]
            inplace = any(a == "--in-place" or a.startswith("--in-place=") or
                          (a.startswith("-") and not a.startswith("--") and flag in a[1:]) for a in args)
            if inplace:
                hit = any_hit(ops, False)
                if hit:
                    return MESSAGE.format(path=hit) + tail
        if exe == "find" and any(a in ("-delete", "-exec", "-execdir", "-ok", "-fprint") for a in args):
            roots = []
            for a in args:
                if a.startswith("-") or a in ("(", ")", "!"):
                    break
                roots.append(a)
            hit = any_hit(roots or ["."], True)
            if hit:
                return MESSAGE.format(path=hit) + tail
        if exe == "git":
            gb = b
            i = 0
            while i < len(args) and args[i].startswith("-"):
                if args[i] == "-C" and i + 1 < len(args):
                    gb = to_relative(args[i + 1], root, b)
                i += 2 if args[i] in GIT_VALUE_GLOBALS and "=" not in args[i] else 1
            sub = args[i] if i < len(args) else ""
            rest = args[i + 1:]
            paths = [a for a in operands(rest)]
            if "--" in rest:
                paths = rest[rest.index("--") + 1:]
            if sub in GIT_PATH_WRITE:
                for a in paths:
                    h = path_hit(a, root, protected, gb, True)
                    if h:
                        return MESSAGE.format(path=h) + tail
            if sub in GIT_OUTPUT_SUBS:
                for j, a in enumerate(rest):
                    for o in GIT_OUTPUT_OPTS:
                        val = None
                        if a == o and j + 1 < len(rest):
                            val = rest[j + 1]
                        elif a.startswith(o + "="):
                            val = a.split("=", 1)[1]
                        if val and path_hit(val, root, protected, gb, o == "--output-directory"):
                            return MESSAGE.format(path=val) + "\n(git 출력 옵션으로 보호 경로에 쓰는 것도 같은 규칙입니다.)"
            whole_tree = (sub == "reset" and "--hard" in rest) or (sub == "stash" and not any(
                a in ("list", "show") for a in rest)) or (sub == "clean" and any(re.fullmatch(r"-[a-zA-Z]*f[a-zA-Z]*", a) for a in rest)) \
                or (sub in ("checkout", "restore", "switch") and any(a in (".", ":/", "-f", "--force") for a in rest))
            if whole_tree and sub in GIT_TREE_RESET:
                dirty = protected_dirty(root, protected)
                if dirty:
                    return ("보호 경로에 커밋하지 않은 사람의 변경이 있어, 작업 트리를 되돌리는 git 명령을 막았습니다: "
                            + ", ".join(dirty[:5]) + "\n사람에게 먼저 커밋하거나 보존하도록 요청하세요.")
        code = interpreter_code(exe, args, sc)
        for c in code:
            hit = mentions(c, protected)
            if hit:
                return MESSAGE.format(path=hit) + "\n(인터프리터 코드로 보호 경로를 여는 것도 막습니다. 읽기만 할 때는 cat·grep 을 쓰세요.)"
    return None


# ── 결과 기반 검사용 스냅샷 (post_edit.py 가 Bash 실행 뒤 비교) ─────────────

def protected_files(root: Path, protected: list[str]) -> list[Path]:
    files: list[Path] = []
    for p in protected:
        t = root / p.rstrip("/")
        if t.is_file():
            files.append(t)
        elif t.is_dir():
            files += [f for f in t.rglob("*") if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc"]
    return sorted(set(files))


def snapshot(root: Path, protected: list[str]) -> dict[str, str]:
    snap: dict[str, str] = {}
    for f in protected_files(root, protected)[:5000]:
        try:
            st = f.stat()
            if st.st_size <= (1 << 20):
                snap[f.relative_to(root).as_posix()] = hashlib.sha256(f.read_bytes()).hexdigest()
            else:
                snap[f.relative_to(root).as_posix()] = f"size:{st.st_size}:mtime:{st.st_mtime_ns}"
        except OSError:
            continue
    return snap


def save_snapshot(root: Path, protected: list[str]) -> None:
    try:
        f = root / SNAP
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(snapshot(root, protected)), encoding="utf-8")
    except OSError:
        pass


def snapshot_diff(root: Path, protected: list[str]) -> list[str]:
    f = root / SNAP
    if not f.exists():
        return []
    try:
        before = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    after = snapshot(root, protected)
    changed = [p for p in sorted(before.keys() | after.keys()) if before.get(p) != after.get(p)]
    return changed


# ── 훅 ───────────────────────────────────────────────────────────────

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
    protected = protected_paths(cfg, root)

    if tool in FILE_TOOLS:
        raw = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
        if not raw:
            return True, ""
        rel = to_relative(raw, root)
        if is_protected(rel, protected):
            return False, MESSAGE.format(path=rel)
        return True, ""

    if tool == "Bash":
        cwd = data.get("cwd") or str(root)
        base = to_relative(cwd, root)
        msg = check_bash(tool_input.get("command") or "", root, protected, "." if base.startswith("../") else base)
        if msg:
            return False, msg
        save_snapshot(root, protected)
        return True, ""

    return True, ""


def main() -> int:
    root = project_root()
    try:
        cfg, cfg_error = load_config(root)
        if cfg_error:
            print("HOLD 경고: " + cfg_error, file=sys.stderr)
        raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")   # Windows 기본 인코딩이 아니라 UTF-8 로
        data = json.loads(raw) if raw.strip() else {}
        allowed, message = check(data, root, cfg)
    except Exception as e:  # noqa: BLE001 — 훅이 고장 나면 막는다 (fail-closed)
        print(f"HOLD 보호 훅이 실패했습니다 ({type(e).__name__}: {e}). 안전을 위해 이 도구 호출을 막았습니다. 사람에게 알리세요.",
              file=sys.stderr)
        return 2
    if not allowed:
        log(root, cfg, {"hook": "protect_paths", "verdict": "block", "rules": ["R2" if "approve.py" in message.splitlines()[0] else "R1"], "tool": data.get("tool_name"), "detail": message.splitlines()[0]})
        print(message, file=sys.stderr)
        return 2
    return 0


def _utf8_stdio() -> None:
    """파이프로 읽는 쪽(코딩 에이전트, CI, Windows 콘솔 밖)에도 한국어 출력이 깨지거나 죽지 않게 UTF-8 로."""
    for stream in (sys.stdout, sys.stderr):
        try:
            if not stream.isatty():
                stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass


if __name__ == "__main__":
    _utf8_stdio()
    sys.exit(main())

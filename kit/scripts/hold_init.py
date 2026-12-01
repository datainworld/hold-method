#!/usr/bin/env python3
"""HOLD 키트 설치·업그레이드 — **사람이 실행합니다** (프로젝트 안에서는 보호 훅이 에이전트의 실행을 막습니다).

    python kit/scripts/hold_init.py --target ../my-project --profile lite     # 새 설치
    python kit/scripts/hold_init.py --target ../my-project                    # 같은 판: 빠진 파일만 채움
    python kit/scripts/hold_init.py --target ../my-project --upgrade          # 판 올리기 (아래 절차)

- 새 설치: 모든 파일을 쓰고, 이 판의 키트 파일 해시를 docs/hold/kit.lock.json 에 남깁니다 (프로젝트 단위 동결, 8장).
- 같은 판 재실행: 없는 파일만 씁니다. 이미 있는 파일은 덮어쓰지 않고, 키트 파일이 판과 다르면 알려 줍니다.
- 판 올리기: 사람이 먼저 hold.toml 의 [hold].version 을 새 판으로 고친 뒤 --upgrade 로 실행합니다.
  키트 소유 파일(훅, 스크립트, 스킬, 양식)만 교체하고, 사람 소유 파일(hold.toml, CLAUDE.md, 정의서, 뷰, 모듈 지도,
  승인 기록, 마찰 기록)은 절대 덮어쓰지 않습니다. 판이 맞지 않으면 아무것도 쓰지 않고 멈춥니다.
.claude/settings.json 이 이미 있으면 HOLD 의 훅과 거부 목록만 합칩니다(원래 항목은 그대로). CLAUDE.md 가 이미 있으면
HOLD 규칙을 CLAUDE.hold.md 로 쓰고 기존 CLAUDE.md 끝에 가져오기 한 줄(@CLAUDE.hold.md)을 더합니다.
다른 코딩 에이전트(AGENTS.md 를 읽는 도구)를 위해 AGENTS.md 가 없으면 CLAUDE.md 를 가리키는 AGENTS.md 를 씁니다.
훅·pre-commit 의 파이썬 명령은 이 컴퓨터에서 찾을 수 있는 것(python3 또는 python)으로 씁니다.

처음 설치는 사람이 시킨 코딩 에이전트가 실행해도 됩니다(INSTALL.md). 설치된 프로젝트에서는 보호 훅이 이 스크립트를
막으므로, 판 올리기는 사람이 실행합니다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent  # hold-method/kit
HOLD_VERSION = "0.2"

# (키트 안 원본, 프로젝트 안 위치)
COPIES = [
    ("hooks/protect_paths.py", ".claude/hooks/protect_paths.py"),
    ("hooks/post_edit.py", ".claude/hooks/post_edit.py"),
    ("scripts/check_views.py", "scripts/check_views.py"),
    ("scripts/gen_views.py", "scripts/gen_views.py"),
    ("scripts/gen_dashboard.py", "scripts/gen_dashboard.py"),
    ("scripts/approve.py", "scripts/approve.py"),
    ("skills/hold-spec/SKILL.md", ".claude/skills/hold-spec/SKILL.md"),
    ("skills/hold-architecture/SKILL.md", ".claude/skills/hold-architecture/SKILL.md"),
    ("skills/hold-views/SKILL.md", ".claude/skills/hold-views/SKILL.md"),
    ("skills/hold-report/SKILL.md", ".claude/skills/hold-report/SKILL.md"),
    ("templates/CLAUDE.md", "CLAUDE.md"),
    ("templates/stakeholders.md", "docs/architecture/stakeholders.md"),
    ("templates/context.md", "docs/architecture/views/context.md"),
    ("templates/module-map.md", "docs/architecture/module-map.md"),
    ("templates/change/spec.md", "changes/_template/spec.md"),
    ("templates/change/plan.md", "changes/_template/plan.md"),
    ("templates/module-CLAUDE.md", "docs/hold/templates/module-CLAUDE.md"),
    ("templates/friction.md", "docs/hold/friction.md"),
    ("templates/issue.md", "docs/issues/_template.md"),
    ("templates/mockup/_template.html", "docs/mockups/_template.html"),
    ("templates/approvals.toml", "docs/hold/approvals.toml"),
    ("templates/ci/hold-check.yml", "docs/hold/templates/ci-hold-check.yml"),
    ("templates/importlinter.example", ".importlinter"),
    ("templates/pre-commit-config.yaml", ".pre-commit-config.yaml"),
]
# 키트 소유 파일: 판에 묶이고(kit.lock), --upgrade 때 교체된다. 나머지는 사람 소유이거나 프로젝트가 고쳐 쓰는 양식.
KIT_OWNED = {dst for src, dst in COPIES if src.startswith(("hooks/", "scripts/", "skills/"))}
UPGRADE_REPLACE = KIT_OWNED | {dst for src, dst in COPIES if dst.startswith(("changes/_template/", "docs/hold/templates/"))
                               or dst.endswith("_template.md") or dst.endswith("_template.html")}
# friction.md 는 사람이 쓰는 기록이라 업그레이드 때도 교체하지 않는다
LOCK = "docs/hold/kit.lock.json"
HOOK_FILES = (".claude/hooks/protect_paths.py", ".claude/hooks/post_edit.py")
AGENTS_MD = """# AGENTS.md

이 프로젝트는 HOLD 방법론을 따릅니다. 작업 전에 [CLAUDE.md](CLAUDE.md)를 읽고 그 규칙(R1~R8)과 흐름을 그대로 따르세요.

- Claude Code 가 아닌 에이전트에서는 보호 훅이 돌지 않습니다. 보호 경로(`hold.toml [protect].paths`)를 고치지 말고,
  커밋 전 검사(`pre-commit install`)와 CI(`docs/hold/templates/ci-hold-check.yml`)를 켜 두세요.
- 승인(`scripts/approve.py`)과 키트 설치·판 올리기(`hold_init.py`)는 사람이 실행합니다.
"""

EMPTY_DIRS = ["docs/adr", "docs/issues", "docs/mockups", "docs/architecture/views/generated", "tests/contracts", "tests/golden", "tests/evals"]
GITIGNORE_LINES = [".env", ".env.*", ".venv/", "__pycache__/", ".hold/logs/", ".hold/dashboard/", ".hold/state/"]


def python_cmd() -> str:
    """훅·pre-commit 이 부를 파이썬 명령. Windows 는 python, 그 밖에는 python3 이 있으면 python3."""
    if os.name == "nt":
        return "python"
    return "python3" if shutil.which("python3") else "python"


def hold_settings(py: str) -> dict:
    text = (KIT / "settings/settings.json").read_text(encoding="utf-8")
    return json.loads(text.replace('"python \\"$CLAUDE_PROJECT_DIR', f'"{py} \\"$CLAUDE_PROJECT_DIR'))


def merge_settings(existing: dict, hold: dict) -> dict:
    """기존 설정에 HOLD 의 거부 목록과 훅을 더한다. 예전에 넣은 HOLD 훅은 바꿔 끼운다(판 올리기·파이썬 명령 변경)."""
    out = json.loads(json.dumps(existing))
    deny = out.setdefault("permissions", {}).setdefault("deny", [])
    for d in hold.get("permissions", {}).get("deny", []):
        if d not in deny:
            deny.append(d)
    hooks = out.setdefault("hooks", {})
    for event, entries in hold.get("hooks", {}).items():
        keep = [e for e in hooks.get(event, [])
                if not any(h in json.dumps(e) for h in ("hooks/protect_paths.py", "hooks/post_edit.py"))]
        hooks[event] = keep + entries
    return out


def guard_works(root: Path, py: str) -> bool:
    """설치한 보호 훅이 보호 경로 편집을 실제로 막는가 (exit 2)."""
    log = root / ".hold/logs/hooks.jsonl"          # 시험 차단은 방법론 점검표에 세지 않는다
    size = log.stat().st_size if log.exists() else None
    payload = json.dumps({"tool_name": "Edit", "tool_input": {"file_path": str(root / "hold.toml")}})
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(root)}
    env.pop("CLAUDECODE", None)
    try:
        r = subprocess.run([shutil.which(py) or sys.executable, str(root / HOOK_FILES[0])], input=payload,
                           capture_output=True, text=True, env=env, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return False
    finally:
        try:
            if size is None:
                log.unlink(missing_ok=True)
            else:
                with log.open("r+b") as fh:
                    fh.truncate(size)
        except OSError:
            pass
    return r.returncode == 2


def kit_tag() -> str | None:
    """이 키트를 받은 판 태그 (git 으로 받았을 때). 패치 판(v0.N.x)을 받아도 키트 판 표기는 0.N 이다."""
    try:
        r = subprocess.run(["git", "-C", str(KIT.parent), "describe", "--tags", "--exact-match", "HEAD"],
                           capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else None


def write(dst: Path, text: str | None, src: Path | None, force: bool, done: list[str], skipped: list[str], root: Path) -> None:
    rel = dst.relative_to(root).as_posix()
    if dst.exists() and not force:
        skipped.append(rel)
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    if text is not None:
        dst.write_text(text, encoding="utf-8")
    else:
        shutil.copyfile(src, dst)  # type: ignore[arg-type]
    done.append(rel)


def digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def kit_lock() -> dict:
    return {"version": HOLD_VERSION,
            "files": {dst: digest(KIT / src) for src, dst in COPIES if dst in KIT_OWNED}}


def project_version(root: Path) -> str | None:
    f = root / "hold.toml"
    if not f.exists():
        return None
    m = re.search(r'^\s*version\s*=\s*"([^"]+)"', f.read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else "0.1"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="HOLD 키트 설치·업그레이드 (사람이 실행)")
    ap.add_argument("--target", type=Path, required=True, help="설치할 프로젝트 폴더")
    ap.add_argument("--profile", choices=["lite", "standard", "regulated"], default="lite")
    ap.add_argument("--upgrade", action="store_true",
                    help="판 올리기: hold.toml 의 version 을 사람이 먼저 새 판으로 고친 뒤 실행. 키트 소유 파일만 교체")
    args = ap.parse_args(argv)

    root = args.target.resolve()
    root.mkdir(parents=True, exist_ok=True)
    done: list[str] = []
    skipped: list[str] = []
    pv = project_version(root)
    if pv is not None and pv != HOLD_VERSION:
        print(f"이 프로젝트는 HOLD v{pv} 를 고정했습니다 (hold.toml). 이 키트는 v{HOLD_VERSION} 입니다. 아무것도 쓰지 않았습니다.\n"
              f"판을 올리려면 사람이 hold.toml 의 version 을 \"{HOLD_VERSION}\" 으로 고치고, 그 이유를 이슈로 남긴 뒤 "
              "--upgrade 로 다시 실행하세요 (8장 동결: 프로젝트 단위).", file=sys.stderr)
        return 2
    if args.upgrade and pv is None:
        print("hold.toml 이 없습니다. --upgrade 는 이미 설치된 프로젝트에만 씁니다.", file=sys.stderr)
        return 2

    # hold.toml — 프로필을 채워서 (있으면 절대 덮어쓰지 않음)
    toml = (KIT / "templates/hold.toml").read_text(encoding="utf-8")
    toml = re.sub(r'profile = "\w+"', f'profile = "{args.profile}"', toml, count=1)
    write(root / "hold.toml", toml, None, False, done, skipped, root)

    py = python_cmd()
    notes: list[str] = []

    # 기존 CLAUDE.md 가 있으면 HOLD 규칙을 따로 쓰고 가져오기 한 줄만 더한다 (기존 내용은 그대로)
    claude_md = root / "CLAUDE.md"
    merged_claude = False
    if pv is None and claude_md.exists() and "HOLD 방법론" not in claude_md.read_text(encoding="utf-8"):   # 첫 설치만
        write(root / "CLAUDE.hold.md", None, KIT / "templates/CLAUDE.md", args.upgrade, done, skipped, root)
        text = claude_md.read_text(encoding="utf-8")
        if "@CLAUDE.hold.md" not in text:
            with claude_md.open("a", encoding="utf-8") as fh:
                fh.write(("" if text.endswith("\n") else "\n") + "\n# HOLD 방법론 규칙\n@CLAUDE.hold.md\n")
            done.append("CLAUDE.md (+ @CLAUDE.hold.md)")
            merged_claude = True
            notes.append("기존 CLAUDE.md 는 그대로 두고, HOLD 규칙을 CLAUDE.hold.md 로 써서 끝에 가져오기 한 줄을 더했습니다.")

    differs: list[str] = []
    for src, dst in COPIES:
        replace = args.upgrade and dst in UPGRADE_REPLACE
        if not replace and dst in KIT_OWNED and (root / dst).exists() and digest(root / dst) != digest(KIT / src):
            differs.append(dst)
        write(root / dst, None, KIT / src, replace, done, skipped, root)

    # pre-commit 의 파이썬 명령을 이 컴퓨터에 맞춘다 (새로 쓴 경우만)
    pc = root / ".pre-commit-config.yaml"
    if ".pre-commit-config.yaml" in done and py != "python":
        pc.write_text(pc.read_text(encoding="utf-8").replace("entry: python ", f"entry: {py} "), encoding="utf-8")

    # .claude/settings.json — 없으면 쓰고, 있으면 HOLD 의 훅·거부 목록만 합친다
    settings_dst = root / ".claude/settings.json"
    hold = hold_settings(py)
    merge_note = ""
    if settings_dst.exists():
        try:
            merged = merge_settings(json.loads(settings_dst.read_text(encoding="utf-8") or "{}"), hold)
            settings_dst.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            done.append(".claude/settings.json (HOLD 훅·거부 목록 합침)")
        except (ValueError, AttributeError):
            alt = root / ".claude/settings.hold.json"
            alt.write_text(json.dumps(hold, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            done.append(".claude/settings.hold.json")
            merge_note = ("기존 .claude/settings.json 을 읽지 못해 .claude/settings.hold.json 으로 썼습니다. "
                          "hooks·permissions 항목을 직접 합치세요. 합치기 전에는 보호 훅이 돌지 않습니다.")
    else:
        settings_dst.parent.mkdir(parents=True, exist_ok=True)
        settings_dst.write_text(json.dumps(hold, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        done.append(".claude/settings.json")

    # 다른 코딩 에이전트용 안내 (AGENTS.md 를 읽는 도구)
    agents = root / "AGENTS.md"
    if not agents.exists():
        agents.write_text(AGENTS_MD, encoding="utf-8")
        done.append("AGENTS.md")
    elif "HOLD" not in agents.read_text(encoding="utf-8"):
        with agents.open("a", encoding="utf-8") as fh:
            fh.write("\n" + AGENTS_MD.split("\n", 2)[2])
        done.append("AGENTS.md (+ HOLD 안내)")

    for d in EMPTY_DIRS:
        p = root / d
        p.mkdir(parents=True, exist_ok=True)
        keep = p / ".gitkeep"
        if not any(p.iterdir()):
            keep.touch()

    gi = root / ".gitignore"
    existing = gi.read_text(encoding="utf-8").splitlines() if gi.exists() else []
    add = [line for line in GITIGNORE_LINES if line not in existing]
    if add:
        with gi.open("a", encoding="utf-8") as fh:
            if existing and existing[-1].strip():
                fh.write("\n")
            fh.write("# HOLD\n" + "\n".join(add) + "\n")
        done.append(".gitignore (+" + ", ".join(add) + ")")

    lock = root / LOCK
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text(json.dumps(kit_lock(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    done.append(LOCK)

    guard = guard_works(root, py)
    if merged_claude:
        skipped = [x for x in skipped if x != "CLAUDE.md"]
    tag = kit_tag()
    print(f"HOLD v{HOLD_VERSION} 키트{f'(받은 태그 {tag})' if tag else ''}를 {'업그레이드' if args.upgrade else '설치'}했습니다: "
          f"{root} (profile={args.profile})")
    print(f"  보호 훅 시험: {'통과 (보호 경로 편집을 막음)' if guard else '실패 — 훅이 보호 경로를 막지 못했습니다. 사람에게 알리세요'}"
          f" · 훅의 파이썬 명령: {py}")
    for n in notes:
        print("  " + n)
    for d in differs:
        print(f"  ! 키트 파일이 이 판과 다릅니다 (덮어쓰지 않음): {d} — 판에 맞추려면 --upgrade, 아니면 마찰 기록")
    print(f"  새로 쓴 파일 {len(done)}개, 이미 있어 건너뛴 파일 {len(skipped)}개")
    for s in skipped:
        print(f"  - 건너뜀: {s}")
    if merge_note:
        print("  ! " + merge_note)
    if args.upgrade:
        print(f"\n판 올리기 끝. {py} scripts/check_views.py 가 통과하면 커밋하고, Claude Code 를 다시 시작하세요.")
        return 0 if guard else 1
    print(
        "\n다음 할 일 (착수, 방법론 2장)\n"
        "  1. docs/architecture/stakeholders.md — 누구를 위한 시스템인가 (사람과 연관 시스템, SH-ID). 에이전트가 초안, 사람이 확정\n"
        "  2. docs/architecture/views/context.md — 시스템 경계 그림. 에이전트가 그리고 사람이 확인\n"
        "  3. docs/architecture/module-map.md — 모듈 후보. 사람이 확정 (.importlinter 의 모듈 이름도 맞춘다)\n"
        f"  4. {py} scripts/check_views.py 가 경고 없이 통과할 때까지 고친다\n"
        f"  5. {py} scripts/gen_dashboard.py → .hold/dashboard/index.html 을 브라우저로 연다\n"
        "  6. 커밋한다\n"
        "  7. Claude Code 를 다시 시작한다. 그때부터 보호 훅이 정의서·승인 기록 등 사람 소유 파일을 지킨다\n"
        "  (다른 코딩 에이전트: AGENTS.md 를 따르고, pre-commit install 로 커밋 전 검사를 켠다)"
    )
    return 0 if guard else 1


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

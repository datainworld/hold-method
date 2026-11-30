#!/usr/bin/env python3
"""HOLD 키트 설치·업그레이드 — **사람이 실행합니다** (프로젝트 안에서는 보호 훅이 에이전트의 실행을 막습니다).

    python kit/scripts/hold_init.py --target ../my-project --profile lite     # 새 설치
    python kit/scripts/hold_init.py --target ../my-project                    # 같은 판: 빠진 파일만 채움
    python kit/scripts/hold_init.py --target ../my-project --upgrade          # 판 올리기 (아래 절차)

- 새 설치: 모든 파일을 쓰고, 이 판의 키트 파일 해시를 docs/hold/kit.lock.json 에 남깁니다 (프로젝트 단위 동결, 8장).
- 같은 판 재실행: 없는 파일만 씁니다. 이미 있는 파일은 덮어쓰지 않고, 키트 파일이 판과 다르면 알려 줍니다.
- 판 올리기: 사람이 먼저 hold.toml 의 [hold].version 을 새 판으로 고친 뒤 --upgrade 로 실행합니다.
  키트 소유 파일(훅, 스크립트, 스킬, 양식)만 교체하고, 사람 소유 파일(hold.toml, CLAUDE.md, 정의서, 뷰, 모듈 지도,
  승인 기록, 측정 시트)은 절대 덮어쓰지 않습니다. 판이 맞지 않으면 아무것도 쓰지 않고 멈춥니다.
.claude/settings.json 이 이미 있으면 .claude/settings.hold.json 으로 따로 쓰고, 합치는 방법을 안내합니다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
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
    ("skills/hold-intent/SKILL.md", ".claude/skills/hold-intent/SKILL.md"),
    ("skills/hold-architecture/SKILL.md", ".claude/skills/hold-architecture/SKILL.md"),
    ("skills/hold-views/SKILL.md", ".claude/skills/hold-views/SKILL.md"),
    ("skills/hold-report/SKILL.md", ".claude/skills/hold-report/SKILL.md"),
    ("templates/CLAUDE.md", "CLAUDE.md"),
    ("templates/stakeholders.md", "docs/architecture/stakeholders.md"),
    ("templates/context.md", "docs/architecture/views/context.md"),
    ("templates/module-map.md", "docs/architecture/module-map.md"),
    ("templates/change/intent.md", "changes/_template/intent.md"),
    ("templates/change/spec.md", "changes/_template/spec.md"),
    ("templates/change/plan.md", "changes/_template/plan.md"),
    ("templates/module-CLAUDE.md", "docs/hold/templates/module-CLAUDE.md"),
    ("templates/friction.md", "docs/hold/friction/_template.md"),
    ("templates/issue.md", "docs/issues/_template.md"),
    ("templates/mockup/_template.html", "docs/mockups/_template.html"),
    ("templates/approvals.toml", "docs/hold/approvals.toml"),
    ("templates/ci/hold-check.yml", "docs/hold/templates/ci-hold-check.yml"),
    ("templates/measurement.csv", "docs/hold/measurement.csv"),
    ("templates/importlinter.example", ".importlinter"),
    ("templates/pre-commit-config.yaml", ".pre-commit-config.yaml"),
]
# 키트 소유 파일: 판에 묶이고(kit.lock), --upgrade 때 교체된다. 나머지는 사람 소유이거나 프로젝트가 고쳐 쓰는 양식.
KIT_OWNED = {dst for src, dst in COPIES if src.startswith(("hooks/", "scripts/", "skills/"))}
UPGRADE_REPLACE = KIT_OWNED | {dst for src, dst in COPIES if dst.startswith(("changes/_template/", "docs/hold/templates/"))
                               or dst.endswith("_template.md") or dst.endswith("_template.html")}
LOCK = "docs/hold/kit.lock.json"

EMPTY_DIRS = ["docs/adr", "docs/issues", "docs/mockups", "docs/architecture/views/generated", "tests/contracts", "tests/golden", "tests/evals"]
GITIGNORE_LINES = [".env", ".env.*", ".venv/", "__pycache__/", ".hold/logs/", ".hold/dashboard/"]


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
              f"판을 올리려면 사람이 hold.toml 의 version 을 \"{HOLD_VERSION}\" 으로 고치고, 그 변경을 intent 로 남긴 뒤 "
              "--upgrade 로 다시 실행하세요 (8장 동결: 프로젝트 단위).", file=sys.stderr)
        return 2
    if args.upgrade and pv is None:
        print("hold.toml 이 없습니다. --upgrade 는 이미 설치된 프로젝트에만 씁니다.", file=sys.stderr)
        return 2

    # hold.toml — 프로필을 채워서 (있으면 절대 덮어쓰지 않음)
    toml = (KIT / "templates/hold.toml").read_text(encoding="utf-8")
    toml = re.sub(r'profile = "\w+"', f'profile = "{args.profile}"', toml, count=1)
    write(root / "hold.toml", toml, None, False, done, skipped, root)

    differs: list[str] = []
    for src, dst in COPIES:
        replace = args.upgrade and dst in UPGRADE_REPLACE
        if not replace and dst in KIT_OWNED and (root / dst).exists() and digest(root / dst) != digest(KIT / src):
            differs.append(dst)
        write(root / dst, None, KIT / src, replace, done, skipped, root)

    # .claude/settings.json — 이미 있으면 따로 쓴다
    settings_src = KIT / "settings/settings.json"
    settings_dst = root / ".claude/settings.json"
    if settings_dst.exists():
        write(root / ".claude/settings.hold.json", None, settings_src, True, done, skipped, root)
        merge_note = "기존 .claude/settings.json 이 있어 .claude/settings.hold.json 으로 썼습니다. hooks·permissions 항목을 직접 합치세요."
    else:
        write(settings_dst, None, settings_src, True, done, skipped, root)
        merge_note = ""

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

    print(f"HOLD v{HOLD_VERSION} 키트를 {'업그레이드' if args.upgrade else '설치'}했습니다: {root} (profile={args.profile})")
    for d in differs:
        print(f"  ! 키트 파일이 이 판과 다릅니다 (덮어쓰지 않음): {d} — 판에 맞추려면 --upgrade, 아니면 마찰 기록")
    print(f"  새로 쓴 파일 {len(done)}개, 이미 있어 건너뛴 파일 {len(skipped)}개")
    for s in skipped:
        print(f"  - 건너뜀: {s}")
    if merge_note:
        print("  ! " + merge_note)
    print(
        "\n다음 할 일 (Stage 0)\n"
        "  1. docs/architecture/stakeholders.md 에 사람과 연관 시스템을 적는다\n"
        "  2. docs/architecture/views/context.md 에 컨텍스트 뷰를 그린다\n"
        "  3. .importlinter 의 모듈 이름을 프로젝트에 맞게 고친다\n"
        "  4. python scripts/check_views.py 가 통과하면 커밋한다\n"
        "  5. python scripts/gen_dashboard.py 로 비주얼 도구를 만들어 .hold/dashboard/index.html 을 연다"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

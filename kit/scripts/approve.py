#!/usr/bin/env python3
"""HOLD 승인 — 원칙 H1 "사람의 역할", 규칙 R2. **사람이 실행합니다.**

사람의 확정을 보호 경로의 승인 기록 docs/hold/approvals.toml 에 내용 해시와 함께 남깁니다.
대시보드와 검사는 문서의 글자가 아니라 이 기록을 봅니다. 승인 뒤 내용이 바뀌면 검사가 무엇이 바뀌었는지 알려 줍니다.

  변경 승인 (관문 1)   python scripts/approve.py changes/20261108-dining
      spec 의 결정 절(문제와 원하는 결과·요구사항·계약 질문), 그 변경의 목업, spec 이 링크한 ADR,
      계약 초안, 골든 테스트 초안(golden_*.py)을 한 번에 승인합니다. 검사(check_views)가 실패하면 승인하지 않습니다.
      골든 테스트 초안은 승인과 함께 tests/golden/ 으로 옮겨 설치합니다 (채점 기준은 사람 소유).
  계약 확정 (관문 2)   python scripts/approve.py changes/20261108-dining --contract app/contracts/travel.py
      계약 초안을 그 자리로 옮기고 계약 클래스 뷰를 다시 만듭니다. 그 뒤 사람이 커밋합니다.
  결정 승인            python scripts/approve.py docs/issues/ISS-001-x.md
      결정 필요 이슈의 "## 결정" 절을 기록하고, 이슈를 닫습니다(상태·닫힘 날짜).
  ADR 단독 승인        python scripts/approve.py docs/adr/0002-x.md     (변경과 무관한 ADR 만)
  대조                 python scripts/approve.py --list

승인자(--by)를 주지 않으면 git 의 user.name 을 씁니다.
에이전트는 이 스크립트를 실행할 수 없고(보호 훅이 막음, CLAUDECODE 세션은 거부), 승인 기록 파일도 고칠 수 없습니다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gen_dashboard as g  # noqa: E402

HEADER = ("# HOLD 승인 기록 — 사람 소유 (보호 경로). python scripts/approve.py 로 사람이 추가합니다.\n"
          "# file: 승인한 변경 폴더나 파일, part: 절(비면 전체), sha256: 그때의 내용 해시, parts: 변경 승인에 묶인 것들.\n")


def q(v: str) -> str:
    return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"') + '"'


def write_all(path: Path, records: list[dict]) -> None:
    lines = [HEADER]
    for r in records:
        lines.append("[[approval]]")
        for k in ("file", "part", "sha256", "by", "date"):
            lines.append(f"{k} = {q(r.get(k, ''))}")
        if r.get("parts"):
            lines.append("parts = [\n" + "".join(f"  {q(x)},\n" for x in r["parts"]) + "]")
        lines.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def git_user(root: Path) -> str | None:
    try:
        out = subprocess.run(["git", "config", "user.name"], cwd=root, capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None


def normalize(rel: str, paths: dict) -> str:
    """changes/<폴더>/spec.md 처럼 변경 안의 파일을 주면 그 변경 폴더로."""
    changes = paths["changes"].rstrip("/")
    parts = rel.split("/")
    if rel.startswith(changes + "/") and len(parts) > len(changes.split("/")) + 1:
        return "/".join(parts[: len(changes.split("/")) + 1])
    return rel


def kind_of(root: Path, paths: dict, rel: str) -> str | None:
    changes, issues, adr = (paths[k].rstrip("/") for k in ("changes", "issues", "adr"))
    name = rel.rsplit("/", 1)[-1]
    if rel.startswith(changes + "/") and rel.count("/") == changes.count("/") + 1 and not name.startswith(("_", ".")) \
            and (root / rel).is_dir():
        return "change"
    if rel.startswith(issues + "/") and rel.endswith(".md") and not name.startswith("_"):
        return "issue"
    if rel.startswith(adr + "/") and rel.endswith(".md"):
        return "adr"
    return None


def close_issue(path: Path, date: str) -> None:
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"^(\s*-\s*상태\s*[:：]\s*).*$", r"\g<1>닫힘", text, count=1, flags=re.M)
    text = re.sub(r"^(\s*-\s*닫힘\s*[:：]).*$", rf"\g<1> {date}", text, count=1, flags=re.M)
    path.write_text(text, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="HOLD 승인 (사람이 실행)")
    ap.add_argument("target", nargs="?", help="변경 폴더(changes/…), 결정 필요 이슈, 또는 ADR")
    ap.add_argument("--by", help="승인자 (기본: git user.name)")
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--contract", metavar="경로", help="관문 2: 변경의 contract_draft.py 를 이 경로(app/contracts/…)로 옮겨 확정")
    ap.add_argument("--list", action="store_true", help="승인 기록과 지금 내용을 대조해 보여 준다")
    ap.add_argument("--root", type=Path, default=Path(os.environ.get("CLAUDE_PROJECT_DIR") or "."))
    args = ap.parse_args(argv)
    root = args.root.resolve()
    if os.environ.get("CLAUDECODE") is not None and not args.list:
        print("승인은 사람이 합니다. 에이전트 세션(CLAUDECODE)에서는 승인 기록을 쓰지 않습니다.", file=sys.stderr)
        return 2
    cfg = g.load_config(root)
    paths = {**g.DEFAULT_PATHS, **cfg.get("paths", {})}
    store = root / paths["approvals"]
    errors: list[str] = []
    current = g.load_approvals(root, paths["approvals"], errors)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1

    if args.list:
        m = g.collect(root)
        bad = {e.split(":", 1)[0] for e in m.errors if "(R2)" in e}
        for (key, part), rec in sorted(current.items()):
            state = "승인 뒤 변경" if key in bad else "일치"
            print(f"{state:10} {key}{' [' + part + ']' if part else ''} · {rec.get('by', '')} · {rec.get('date', '')}")
        return 0

    if not args.target:
        ap.error("승인할 대상(변경 폴더, 결정 필요 이슈, ADR)이 필요합니다")
    t = Path(args.target)
    given = (t.resolve().relative_to(root) if t.is_absolute() else t).as_posix().rstrip("/")
    if not (root / given).exists():
        print(f"{given} 이(가) 없습니다.", file=sys.stderr)
        return 1
    rel = normalize(given, paths)
    kind = kind_of(root, paths, rel)
    if kind is None:
        print(f"{rel} 은(는) 승인 대상이 아닙니다. 승인은 변경 폴더(changes/<폴더>), 결정 필요 이슈, ADR 만 받습니다.",
              file=sys.stderr)
        return 1
    by = args.by or git_user(root)
    if not by:
        ap.error("--by 가 필요합니다 (git user.name 도 비어 있음)")

    if kind == "change" and args.contract:
        draft = root / rel / "contract_draft.py"
        dest = root / args.contract
        if not draft.exists():
            print(f"{rel}/contract_draft.py 가 없습니다.", file=sys.stderr)
            return 1
        if (rel, "") not in current:
            print(f"{rel} 은(는) 아직 변경 승인(관문 1) 전입니다. 먼저 python scripts/approve.py {rel}", file=sys.stderr)
            return 1
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(draft), str(dest))
        gv = root / "scripts/gen_views.py"
        if gv.exists():
            subprocess.run([sys.executable, str(gv)], cwd=root)
        print(f"계약 확정: {rel}/contract_draft.py → {args.contract}. 계약 테스트를 tests/contracts/ 에 두고 함께 커밋하세요.")
        return 0

    if kind == "change":
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        try:
            import check_views  # noqa: E402
            report = check_views.run(root, [root / rel])
            blocking = [f for f in report.failures if "(R2)" not in f]
            if blocking:
                print("검사를 통과하지 않은 변경은 승인하지 않습니다. 에이전트에게 고치게 하세요:\n  - " + "\n  - ".join(blocking),
                      file=sys.stderr)
                return 1
        except ImportError:
            pass
        comps = g.change_components(root, paths, Path(rel).name)
        hashes = g.component_hashes(root, comps)
        key, part, h, parts = rel, "", g.combined_hash(hashes), [f"{k}={v}" for k, v in sorted(hashes.items())]
        old = current.get((rel, ""))
        if old:
            before = {x.split("=", 1)[0] for x in old.get("parts", [])}
            gone = sorted(before - set(hashes))
            if gone:
                print("이전 승인에 있었는데 이번에는 빠진 것: " + ", ".join(gone))
    elif kind == "issue":
        h = g.approval_hash(root / rel, "결정")
        body = g.section(g.read(root / rel), "결정") or ""
        if h is None or not re.sub(r"<!--.*?-->", "", body, flags=re.S).strip():
            print(f"{rel} 의 '## 결정' 절이 비어 있습니다. 결정을 먼저 적으세요.", file=sys.stderr)
            return 1
        key, part, parts = rel, "결정", []
    else:
        h = g.approval_hash(root / rel, None)
        key, part, parts = rel, "", []
        if h is None:
            print(f"{rel} 이 없거나 비어 있습니다.", file=sys.stderr)
            return 1

    current[(key, part)] = {"file": key, "part": part, "sha256": h, "by": by, "date": args.date, "parts": parts}
    write_all(store, [current[k] for k in sorted(current)])
    print(f"승인 기록: {key}{' [' + part + ']' if part else ''} · {by} · {args.date}  → {paths['approvals']}")
    for x in parts:
        print("  포함: " + x.split("=", 1)[0])
    if kind == "change":
        golden = root / "tests/golden"
        for f in sorted((root / rel).glob("golden_*.py")):
            golden.mkdir(parents=True, exist_ok=True)
            dest = golden / ("test_" + f.name[len("golden_"):] if not f.name[len("golden_"):].startswith("test_") else f.name[len("golden_"):])
            shutil.copyfile(f, dest)
            print(f"  골든 테스트 설치: {f.relative_to(root).as_posix()} → {dest.relative_to(root).as_posix()}")
    if kind == "issue":
        close_issue(root / rel, args.date)
        print("  이슈를 닫았습니다 (상태: 닫힘, 닫힘 날짜).")
    print("승인 기록과 함께 커밋하세요.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

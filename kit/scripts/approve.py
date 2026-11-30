#!/usr/bin/env python3
"""HOLD 승인 기록 — 원칙 H1 "사람의 역할", 규칙 R24. **사람이 실행합니다.**

사람의 확정(요구사항 승인, 결정 필요 이슈 닫기, 목업 승인, ADR 승인)을 보호 경로의 승인 기록
docs/hold/approvals.toml 에 내용 해시와 함께 남깁니다. 대시보드와 검사는 문서의 "상태: approved" 글자가 아니라
이 기록을 봅니다. 승인한 뒤 내용이 바뀌면 검사가 "승인 후 변경"으로 실패합니다.

에이전트는 이 스크립트를 실행할 수 없고(보호 훅이 막음), 승인 기록 파일도 고칠 수 없습니다(보호 경로).

사용법:
  python scripts/approve.py changes/20261108-dining/spec.md --by SH-D01     # 요구사항 절 승인
  python scripts/approve.py docs/issues/ISS-001-x.md --by SH-U01            # 결정 절 승인 (이슈를 닫기 전에)
  python scripts/approve.py docs/mockups/result.html --by SH-U01            # 파일 전체 승인
  python scripts/approve.py --list                                          # 승인 기록과 현재 내용 대조
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gen_dashboard as g  # noqa: E402

HEADER = ("# HOLD 승인 기록 — 사람 소유 (보호 경로). python scripts/approve.py 로 사람이 추가합니다.\n"
          "# 각 항목: 승인한 파일, 절(part, 비면 파일 전체), 그때의 내용 해시, 승인자, 날짜.\n")


def default_part(rel: str) -> str:
    name = Path(rel).name
    if name == "spec.md":
        return "요구사항"
    if "/issues/" in "/" + rel and rel.endswith(".md"):
        return "결정"
    return ""


def q(v: str) -> str:
    return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"') + '"'


def write_all(path: Path, records: list[dict]) -> None:
    lines = [HEADER]
    for r in records:
        lines.append("[[approval]]")
        for k in ("file", "part", "sha256", "by", "date"):
            lines.append(f"{k} = {q(r.get(k, ''))}")
        lines.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="HOLD 승인 기록 (사람이 실행)")
    ap.add_argument("file", nargs="?", help="승인할 파일 (프로젝트 루트 기준)")
    ap.add_argument("--part", help="승인할 '## 절' 이름. 기본: spec=요구사항, 이슈=결정, 그 밖=파일 전체")
    ap.add_argument("--by", help="승인자 (이름 또는 SH-ID)")
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--list", action="store_true", help="승인 기록과 현재 내용을 대조해 보여 준다")
    ap.add_argument("--root", type=Path, default=Path(os.environ.get("CLAUDE_PROJECT_DIR") or "."))
    args = ap.parse_args(argv)
    root = args.root.resolve()
    if os.environ.get("CLAUDECODE") is not None and not args.list:
        print("승인은 사람이 합니다. 에이전트 세션(CLAUDECODE)에서는 승인 기록을 쓰지 않습니다.", file=sys.stderr)
        return 2
    cfg = g.load_config(root)
    rel_store = {**g.DEFAULT_PATHS, **cfg.get("paths", {})}["approvals"]
    store = root / rel_store
    errors: list[str] = []
    current = g.load_approvals(root, rel_store, errors)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    if args.list:
        for (f, part), r in sorted(current.items()):
            h = g.approval_hash(root / f, part or None)
            state = "일치" if h == r.get("sha256") else ("대상 없음" if h is None else "승인 후 변경됨")
            print(f"{state:8} {f} [{part or '파일 전체'}] · {r.get('by', '')} · {r.get('date', '')}")
        return 0
    if not args.file or not args.by:
        ap.error("승인할 파일과 --by 가 필요합니다")
    rel = Path(args.file).resolve().relative_to(root).as_posix() if Path(args.file).is_absolute() else Path(args.file).as_posix()
    part = default_part(rel) if args.part is None else args.part
    if not part:  # 파일 전체를 승인하면 상태 표시도 해시에 들어가므로, 상태를 먼저 승인으로 바꿔야 한다
        text = g.read(root / rel)
        meta = g.MOCKUP_META.search(text)
        label = (dict(x.split("=", 1) for x in meta.group(1).replace(" ", "").split(";") if "=" in x).get("상태", "")
                 if meta else g.status_of(text))
        if g.status_kind(label) != "approved":
            print(f"{rel} 의 상태 표시가 승인이 아닙니다('{label}'). 파일 전체를 승인하므로 상태를 approved/승인으로 먼저 고친 뒤 실행하세요.",
                  file=sys.stderr)
            return 1
    h = g.approval_hash(root / rel, part or None)
    if h is None:
        print(f"{rel} 에 '{part or '파일 전체'}' 내용이 없습니다.", file=sys.stderr)
        return 1
    current[(rel, part)] = {"file": rel, "part": part, "sha256": h, "by": args.by, "date": args.date}
    write_all(store, [current[k] for k in sorted(current)])
    print(f"승인 기록: {rel} [{part or '파일 전체'}] · {args.by} · {args.date}\n  → {rel_store}")
    print("문서의 상태 표시(spec 의 상태: approved, 이슈의 상태: 닫힘)를 맞게 고치고, 승인 기록과 함께 커밋하세요.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

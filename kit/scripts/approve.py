#!/usr/bin/env python3
"""HOLD 승인 기록 — 원칙 H1 "사람의 역할", 규칙 R2. **사람이 실행합니다.**

사람의 확정을 보호 경로의 승인 기록 docs/hold/approvals.toml 에 내용 해시와 함께 남깁니다.
대시보드와 검사는 문서의 글자가 아니라 이 기록을 봅니다. 승인한 뒤 내용이 바뀌면 검사가 "승인 뒤 변경"으로 실패합니다.

승인은 두 가지뿐입니다.
  변경 승인 (관문 1)  python scripts/approve.py changes/20261108-dining --by SH-D01
                      spec 의 요구사항 절, 그 변경의 목업, spec 이 링크한 ADR, 계약 초안을 한 번에 승인합니다.
  결정 승인           python scripts/approve.py docs/issues/ISS-001-x.md --by SH-U01
                      결정 필요 이슈의 "## 결정" 절. 이 기록이 있어야 이슈를 닫을 수 있습니다.
(변경과 무관한 ADR 은 파일 하나로도 승인할 수 있습니다: python scripts/approve.py docs/adr/0001-x.md --by …)

  python scripts/approve.py --list      # 승인 기록과 지금 내용을 대조

에이전트는 이 스크립트를 실행할 수 없고(보호 훅이 막음, CLAUDECODE 세션은 거부), 승인 기록 파일도 고칠 수 없습니다.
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


def target_of(root: Path, paths: dict, rel: str) -> tuple[str, str, str, list[str]] | str:
    """(기록 키, 절, 해시, 묶인 것들) 또는 오류 메시지."""
    p = root / rel
    changes = paths["changes"].rstrip("/")
    if p.is_dir() and rel.startswith(changes + "/"):
        cid = Path(rel).name
        if not (p / "spec.md").exists():
            return f"{rel} 에 spec.md 가 없습니다"
        hashes = g.component_hashes(root, g.change_components(root, paths, cid))
        if hashes.get(f"{rel}/spec.md#요구사항") == "없음":
            return f"{rel}/spec.md 에 '## 요구사항' 절이 없습니다"
        return rel, "", g.combined_hash(hashes), [f"{k}={v}" for k, v in sorted(hashes.items())]
    if rel.startswith(paths["issues"].rstrip("/") + "/"):
        h = g.approval_hash(p, "결정")
        if h is None:
            return f"{rel} 에 '## 결정' 절이 없습니다. 결정을 먼저 적으세요"
        return rel, "결정", h, []
    h = g.approval_hash(p, None)
    if h is None:
        return f"{rel} 이 없거나 비어 있습니다"
    return rel, "", h, []


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="HOLD 승인 기록 (사람이 실행)")
    ap.add_argument("target", nargs="?", help="변경 폴더(changes/…) 또는 결정 필요 이슈 또는 ADR")
    ap.add_argument("--by", help="승인자 (이름 또는 SH-ID)")
    ap.add_argument("--date", default=dt.date.today().isoformat())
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
        for (key, part), rec in sorted(current.items()):
            t = target_of(root, paths, key) if part != "결정" else (key, "결정", g.approval_hash(root / key, "결정"), [])
            now = t[2] if isinstance(t, tuple) else None
            state = "일치" if now == rec.get("sha256") else ("대상 없음" if now is None else "승인 뒤 변경됨")
            print(f"{state:10} {key}{' [' + part + ']' if part else ''} · {rec.get('by', '')} · {rec.get('date', '')}")
        return 0
    if not args.target or not args.by:
        ap.error("승인할 대상과 --by 가 필요합니다")
    t = Path(args.target)
    rel = (t.resolve().relative_to(root) if t.is_absolute() else t).as_posix().rstrip("/")
    res = target_of(root, paths, rel)
    if isinstance(res, str):
        print(res, file=sys.stderr)
        return 1
    key, part, h, parts = res
    current[(key, part)] = {"file": key, "part": part, "sha256": h, "by": args.by, "date": args.date, "parts": parts}
    write_all(store, [current[k] for k in sorted(current)])
    print(f"승인 기록: {key}{' [' + part + ']' if part else ''} · {args.by} · {args.date}  → {paths['approvals']}")
    for x in parts:
        print("  포함: " + x.split("=", 1)[0])
    if part == "결정":
        print("이제 이슈의 상태를 닫힘으로, 닫힘 날짜를 적고 승인 기록과 함께 커밋하세요.")
    else:
        print("승인 기록과 함께 커밋하세요.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

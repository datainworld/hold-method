#!/usr/bin/env python3
"""HOLD 승인 — 원칙 H1 "사람의 역할", 규칙 R2. **사람이 실행합니다.**

사람의 확정을 보호 경로의 승인 기록 docs/hold/approvals.toml 에 내용 해시와 함께 남깁니다.
대시보드와 검사는 문서의 글자가 아니라 이 기록을 봅니다. 승인 뒤 내용이 바뀌면 검사가 무엇이 바뀌었는지 알려 줍니다.

  변경 승인 (관문 1)   python scripts/approve.py changes/20261108-dining
      spec 의 결정 절(문제와 원하는 결과·요구사항·계약 질문), 그 변경의 목업, spec 이 링크한 ADR,
      계약 초안, 골든 테스트 초안(golden_*.py)을 한 번에 승인합니다. 검사(check_views)가 실패하면 승인하지 않습니다.
      골든 테스트 초안은 승인과 함께 tests/golden/ 으로 옮깁니다 (채점 기준은 사람 소유). 같은 이름의 다른 골든이
      이미 있으면 덮어쓰지 않고 거부합니다. 다시 승인할 때는 이전 승인과 무엇이 다른지 보여 줍니다.
  계약 확정 (관문 2)   python scripts/approve.py changes/20261108-dining --contract app/contracts/travel.py
      spec 의 '## 계약 질문'에 답을 적은 뒤 실행합니다. 계약 초안이 승인 때와 같은지 대조하고, 답을 기록하고,
      초안을 그 자리로 옮기고, 계약 클래스 뷰를 다시 만듭니다. 그 밖의 것이 승인 뒤에 바뀌었으면 거부합니다.
  결정 승인            python scripts/approve.py docs/issues/ISS-001-x.md
      결정 필요 이슈의 "## 결정" 절을 기록하고, 이슈를 닫습니다(상태·닫힘 날짜).
  ADR 단독 승인        python scripts/approve.py docs/adr/0002-x.md     (변경과 무관한 ADR 만)
  대조                 python scripts/approve.py --list

승인자(--by)를 주지 않으면 git 의 user.name 을 씁니다. 승인 기록은 사람이 커밋하므로 커밋 작성자도 남습니다.
에이전트는 이 스크립트로 승인할 수 없고(보호 훅이 막음, CLAUDECODE 세션은 거부), 승인 기록 파일도 고칠 수 없습니다.
"""
from __future__ import annotations

import sys

if __name__ == "__main__" and sys.path and sys.path[0] and \
        sys.path[0].replace("\\", "/").rstrip("/") == __file__.replace("\\", "/").rsplit("/", 1)[0]:
    del sys.path[0]          # scripts/ 의 파일이 표준 모듈(difflib 등)을 가리지 않게. 키트 스크립트는 경로로 불러온다

import argparse
import datetime as dt
import difflib
import importlib.util
import os
import re
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load_kit(name: str):
    """키트 스크립트를 파일 경로로 불러온다 (같은 이름의 폴더로 가릴 수 없게)."""
    path = HERE / f"{name}.py"
    mod = sys.modules.get(name)
    if mod is not None and getattr(mod, "__file__", None) == str(path):
        return mod
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


g = load_kit("gen_dashboard")

HEADER = ("# HOLD 승인 기록 — 사람 소유 (보호 경로). python scripts/approve.py 로 사람이 추가합니다.\n"
          "# file: 승인한 변경 폴더나 파일, part: 절(비면 전체), sha256: 그때의 내용 해시, time: 승인 시각,\n"
          "# parts: 변경 승인에 묶인 것들 (handoff: 줄은 사람이 옮겨 확정한 초안과 그 위치).\n")


def q(v: str) -> str:
    return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"') + '"'


def write_all(path: Path, records: list[dict]) -> None:
    lines = [HEADER]
    for r in records:
        lines.append("[[approval]]")
        for k in ("file", "part", "sha256", "by", "date", "time"):
            if k == "time" and not r.get("time"):
                continue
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
    depth = len(changes.split("/"))
    if rel.startswith(changes + "/") and len(parts) > depth + 1:
        return "/".join(parts[: depth + 1])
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


def issue_meta(text: str) -> dict[str, str]:
    meta = {}
    for line in text.splitlines()[:20]:
        mm = re.match(r"^\s*-\s*([^:：]+)[:：]\s*(.*)$", line)
        if mm:
            meta[mm.group(1).strip()] = re.sub(r"\s+#.*$", "", mm.group(2)).strip()
    return meta


def close_issue(path: Path, date: str) -> None:
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"^(\s*-\s*상태\s*[:：]\s*).*$", r"\g<1>닫힘", text, count=1, flags=re.M)
    if re.search(r"^\s*-\s*닫힘\s*[:：]", text, flags=re.M):
        text = re.sub(r"^(\s*-\s*닫힘\s*[:：]).*$", rf"\g<1> {date}", text, count=1, flags=re.M)
    else:   # 닫힘 줄이 없으면 상태 줄 바로 아래에 넣는다
        text = re.sub(r"^(\s*-\s*상태\s*[:：].*)$", rf"\g<1>\n- 닫힘: {date}", text, count=1, flags=re.M)
    path.write_text(text, encoding="utf-8")


def show_diff(before: dict[str, str], now: dict[str, str], title: str) -> list[str]:
    lines = []
    for k in sorted(before.keys() | now.keys()):
        if k not in now:
            lines.append(f"  빠짐      {k}")
        elif k not in before:
            lines.append(f"  추가      {k}")
        elif before[k] != now[k]:
            lines.append(f"  바뀜      {k}")
    if lines:
        print(title)
        print("\n".join(lines))
    return lines


def check_change_passes(root: Path, rel: str) -> list[str]:
    check_views = load_kit("check_views")
    report = check_views.run(root, [root / rel])
    return [f for f in report.failures if "(R2)" not in f]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="HOLD 승인 (사람이 실행)")
    ap.add_argument("target", nargs="?", help="변경 폴더(changes/…), 결정 필요 이슈, 또는 ADR")
    ap.add_argument("--by", help="승인자 (기본: git user.name)")
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--contract", metavar="경로", help="관문 2: 변경의 contract_draft.py 를 이 경로(app/contracts/….py)로 옮겨 확정")
    ap.add_argument("--list", action="store_true", help="승인 기록마다 지금 내용과 대조해 보여 준다")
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
        for (key, part), rec in sorted(current.items()):
            state = m.approval_status.get((key, part), "검사 안 됨")
            print(f"{state:8} {key}{' [' + part + ']' if part else ''} · {rec.get('by', '')} · {rec.get('date', '')}")
        return 0

    if not args.target:
        ap.error("승인할 대상(변경 폴더, 결정 필요 이슈, ADR)이 필요합니다")
    t = Path(args.target)
    try:
        given = (t.resolve().relative_to(root) if t.is_absolute() else t).as_posix().rstrip("/")
    except ValueError:
        print(f"{t} 은(는) 프로젝트 밖입니다.", file=sys.stderr)
        return 1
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
    stamp = dt.datetime.now().isoformat(timespec="microseconds")

    if args.contract:
        if kind != "change":
            print("--contract 는 변경 폴더와 함께 씁니다.", file=sys.stderr)
            return 1
        return contract(root, paths, rel, args.contract, current, store, by, args.date, stamp)

    handoffs: list[tuple[Path, Path]] = []
    if kind == "change":
        blocking = check_change_passes(root, rel)
        if blocking:
            print("검사를 통과하지 않은 변경은 승인하지 않습니다. 에이전트에게 고치게 하세요:\n  - " + "\n  - ".join(blocking),
                  file=sys.stderr)
            return 1
        comps = g.change_components(root, paths, Path(rel).name)
        hashes = g.component_hashes(root, comps)
        old = current.get((rel, ""))
        if old:
            old_parts, old_handed = g.record_parts(old)
            show_diff({k: v for k, v in old_parts.items() if k not in old_handed or k in hashes}, hashes,
                      "이전 승인과 다른 것 (확인하고 승인하세요):")
        # 다른 변경이 승인한 공유 파일을 넘겨받는가
        for (okey, opart), orec in sorted(current.items()):
            if opart or okey == rel or not g.read(root / okey / "spec.md"):
                continue
            for k, h in g.record_parts(orec)[0].items():
                if k in hashes and hashes[k] != h:
                    print(f"넘겨받음: {k} — {okey} 가 승인한 내용과 다릅니다. 이 승인이 지금 내용을 확정합니다.")
        # 골든 초안 → tests/golden (덮어쓰지 않는다)
        golden_dir = root / paths["tests"] / "golden"
        dests: dict[Path, Path] = {}
        for f in sorted((root / rel).glob("golden_*.py")):
            dest = golden_dir / g.golden_dest(f.name)
            if dest in dests:
                print(f"골든 초안 {dests[dest].name} 와 {f.name} 이 같은 곳({dest.relative_to(root).as_posix()})으로 갑니다. "
                      "이름을 바꾸게 하세요.", file=sys.stderr)
                return 1
            if dest.exists() and dest.read_bytes() != f.read_bytes():
                print(f"{dest.relative_to(root).as_posix()} 에 다른 골든 테스트가 이미 있습니다. 사람 소유 채점 기준이라 덮어쓰지 않습니다. "
                      f"초안 {f.relative_to(root).as_posix()} 의 이름을 바꾸게 하세요.", file=sys.stderr)
                return 1
            dests[dest] = f
            handoffs.append((f, dest))
        key, part, h = rel, "", g.combined_hash(hashes)
        parts = [f"{k}={v}" for k, v in sorted(hashes.items())]
        parts += [f"{g.HANDOFF}{src.relative_to(root).as_posix()}={dst.relative_to(root).as_posix()}"
                  for src, dst in handoffs]
    elif kind == "issue":
        text = g.read(root / rel)
        if issue_meta(text).get("유형") != "결정 필요":
            print(f"{rel} 은(는) 결정 필요 이슈가 아닙니다. 결정 승인은 유형이 '결정 필요'인 이슈만 받습니다.", file=sys.stderr)
            return 1
        h = g.approval_hash(root / rel, "결정")
        body = g.section(text, "결정") or ""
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

    current[(key, part)] = {"file": key, "part": part, "sha256": h, "by": by, "date": args.date, "time": stamp,
                            "parts": parts}
    write_all(store, [current[k] for k in sorted(current)])
    print(f"승인 기록: {key}{' [' + part + ']' if part else ''} · {by} · {args.date}  → {paths['approvals']}")
    for x in parts:
        if not x.startswith(g.HANDOFF):
            print("  포함: " + x.split("=", 1)[0])
    for src, dst in handoffs:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        print(f"  골든 테스트 설치: {src.relative_to(root).as_posix()} → {dst.relative_to(root).as_posix()}")
    if kind == "issue":
        close_issue(root / rel, args.date)
        print("  이슈를 닫았습니다 (상태: 닫힘, 닫힘 날짜).")
    print("승인 기록과 함께 커밋하세요.")
    return 0


def contract(root: Path, paths: dict, rel: str, target: str, current: dict, store: Path,
             by: str, date: str, stamp: str) -> int:
    """관문 2: 계약 질문의 답과 계약 확정을 한 번에 기록한다."""
    draft = root / rel / "contract_draft.py"
    rec = current.get((rel, ""))
    if rec is None:
        print(f"{rel} 은(는) 아직 변경 승인(관문 1) 전입니다. 먼저 python scripts/approve.py {rel}", file=sys.stderr)
        return 1
    if not draft.exists():
        done = g.record_parts(rec)[1].get(f"{rel}/contract_draft.py")
        print(f"이미 확정되었습니다: {rel}/contract_draft.py → {done}" if done else f"{rel}/contract_draft.py 가 없습니다.",
              file=sys.stderr)
        return 1
    contracts_dir = (root / paths["contracts"]).resolve()
    dest = (root / target).resolve()
    try:
        dest_rel = dest.relative_to(root).as_posix()
        dest.relative_to(contracts_dir)
    except ValueError:
        print(f"{target} 은(는) 계약 폴더({paths['contracts']}) 밖입니다. 계약은 그 안의 .py 파일로만 확정합니다.", file=sys.stderr)
        return 1
    if dest.suffix != ".py" or dest.is_dir() or str(target).endswith("/"):
        print(f"{target} 은(는) .py 파일 경로가 아닙니다.", file=sys.stderr)
        return 1
    before, handed = g.record_parts(rec)
    now = g.component_hashes(root, g.change_components(root, paths, Path(rel).name))
    owners = g.collect(root).owners         # 더 나중의 변경 승인이 맡은 공유 파일은 이 변경이 대조하지 않는다
    draft_key = f"{rel}/contract_draft.py"
    cq_key = f"{rel}/spec.md#{g.CONTRACT_QUESTIONS}"
    if before.get(draft_key) != now.get(draft_key):
        print(f"계약 초안이 변경 승인 뒤에 바뀌었습니다({draft_key}). 사람이 승인한 초안이 아니므로 확정하지 않습니다. "
              f"바뀐 초안을 보고 다시 승인하세요: python scripts/approve.py {rel}", file=sys.stderr)
        return 1
    other = [k for k in sorted(before.keys() | now.keys())
             if k not in (draft_key, cq_key) and before.get(k) != now.get(k)
             and not (k in handed and not (root / k).exists())                       # 사람이 옮긴 초안
             and owners.get(k.split("#", 1)[0], rel) == rel]
    if other:
        print("변경 승인 뒤에 계약 질문 말고도 바뀐 것이 있습니다. 먼저 다시 승인하세요"
              f"(python scripts/approve.py {rel}):\n  - " + "\n  - ".join(other), file=sys.stderr)
        return 1
    spec_text = g.read(root / rel / "spec.md")
    print(f"확정할 계약 질문과 답 ({cq_key}):")
    print("\n".join("  " + x for x in (g.section(spec_text, g.CONTRACT_QUESTIONS) or "(없음)").strip().splitlines()))
    try:   # git 이 있으면 마지막 커밋과의 차이도 보인다
        old = subprocess.run(["git", "show", f"HEAD:{rel}/spec.md"], cwd=root, capture_output=True, text=True, timeout=5)
        if old.returncode == 0:
            a = (g.section(old.stdout, g.CONTRACT_QUESTIONS) or "").strip().splitlines()
            b = (g.section(spec_text, g.CONTRACT_QUESTIONS) or "").strip().splitlines()
            diff = [x for x in difflib.unified_diff(a, b, lineterm="", n=0) if x[:1] in "+-" and x[:3] not in ("+++", "---")]
            if diff:
                print("마지막 커밋과 다른 줄:\n" + "\n".join("  " + x for x in diff))
    except (OSError, subprocess.SubprocessError):
        pass
    if before.get(cq_key) != now.get(cq_key):
        print(f"계약 질문의 답을 기록합니다: {cq_key}")
    if dest.exists():
        old, new = dest.read_text(encoding="utf-8").splitlines(), draft.read_text(encoding="utf-8").splitlines()
        diff = [x for x in difflib.unified_diff(old, new, dest_rel, draft_key, lineterm="", n=0)
                if x.startswith(("+", "-")) and not x.startswith(("+++", "---"))]
        print(f"기존 계약 {dest_rel} 을(를) 바꿉니다 (+{sum(x.startswith('+') for x in diff)} "
              f"-{sum(x.startswith('-') for x in diff)}줄):")
        print("\n".join("  " + x for x in diff[:30]))
    parts = {**before, cq_key: now.get(cq_key, "없음")}
    hand = {**handed, draft_key: dest_rel}
    current[(rel, "")] = {**rec, "parts": [f"{k}={v}" for k, v in sorted(parts.items())]
                          + [f"{g.HANDOFF}{k}={v}" for k, v in sorted(hand.items())],
                          "sha256": g.combined_hash(parts), "by": by, "date": date, "time": stamp}
    write_all(store, [current[k] for k in sorted(current)])
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(draft), str(dest))
    gv = HERE / "gen_views.py"
    if gv.exists():
        subprocess.run([sys.executable, str(gv), "--root", str(root)], cwd=root)
    print(f"계약 확정: {draft_key} → {dest_rel} (승인 기록에 넘겨줌으로 남김). 계약 테스트를 tests/contracts/ 에 두고 함께 커밋하세요.")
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

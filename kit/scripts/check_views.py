#!/usr/bin/env python3
"""HOLD 산출물 검사 — 원칙 H1·H3·H4·H8, 규칙 R4(산출물은 검사기를 통과한다)·R2(승인 기록), 프로젝트 판 고정(8장).

검사하는 것 (프로필에 따라 다름):
  착수     이해관계자 정의서에 ID가 하나 이상 있고, 컨텍스트 뷰에 mermaid 블록이 있다
  spec.md  "## 문제와 원하는 결과", "## 요구사항"(RQ-ID), "## 영향"(정의서 SH-ID), "## 그림"(sequenceDiagram,
           Standard 이상은 컴포넌트 뷰도)이 있고, 링크한 목업 파일이 있다
  plan.md  "## 모듈별 작업 범위" 절과 "## 일정" 표가 있다
  공통     산출물에 적힌 SH-ID 가 모두 정의서에 있다
           RQ-ID 가 유일하고, 참조가 모두 정의돼 있고, 일정 표·이슈의 형식이 맞다 (gen_dashboard.py 의 검사)
           승인 기록(docs/hold/approvals.toml)과 지금 내용이 같다 — 승인 뒤에 바뀌면 실패 (R2)
           설치된 키트 파일이 hold.toml 이 고정한 판의 키트와 같다 (docs/hold/kit.lock.json)
           mermaid 블록이 렌더링된다 (mmdc 가 설치된 경우에만, 없으면 경고)

사용법:
  python scripts/check_views.py                 # 프로젝트 전체 검사
  python scripts/check_views.py changes/20261110-dining   # 변경 하나만 검사
종료 코드: 0 통과, 1 실패.
"""
from __future__ import annotations

import sys

if __name__ == "__main__" and sys.path and sys.path[0] and \
        sys.path[0].replace("\\", "/").rstrip("/") == __file__.replace("\\", "/").rsplit("/", 1)[0]:
    del sys.path[0]          # scripts/ 의 파일이 표준 모듈을 가리지 않게. 키트 스크립트끼리는 경로로 불러온다

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    tomllib = None  # type: ignore[assignment]

SH_ID = re.compile(r"\bSH-[A-Z]\d{2,3}\b")
RQ_LINE = re.compile(r"^\s*[-*]\s*RQ-\d{3,4}\s*[:：]", re.M)
MERMAID_BLOCK = re.compile(r"```mermaid\s*\n(.*?)```", re.S)
COMPONENT_KINDS = ("C4Component", "C4Container", "flowchart", "graph ")
SKIP_LINE = re.compile(r"^\s*>?\s*생략\s*:", re.M)
PLACEHOLDER = re.compile(r"<예\s*[:：]|\|\s*<[^<>|/!][^<>|]*>\s*\||\"<[^<>\"/!][^<>\"]*>\"")   # 양식 자리표시: <예: …>, 표 칸·그림 상자 전체가 <…>
FLOW_SKIP = re.compile(r"^\s*>?\s*흐름\s*생략\s*:\s*\S", re.M)   # 데이터·문구만 바뀌는 변경: 시퀀스 대신 이유 한 줄

DEFAULTS = {
    "stakeholders": "docs/architecture/stakeholders.md",
    "context_view": "docs/architecture/views/context.md",
    "changes": "changes",
}


@dataclass
class Report:
    failures: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def fail(self, where: Path | str, msg: str) -> None:
        self.failures.append(f"FAIL {where}\n  - {msg}")

    def warn(self, msg: str) -> None:
        self.warnings.append(f"WARN {msg}")


def load_config(root: Path) -> dict:
    f = root / "hold.toml"
    if tomllib is None or not f.exists():
        return {}
    try:
        with f.open("rb") as fh:
            return tomllib.load(fh)
    except Exception as e:  # noqa: BLE001
        return {"_error": f"hold.toml 을 읽지 못했습니다: {e}"}


def check_kit_lock(root: Path, cfg: dict, report: Report) -> None:
    """프로젝트가 고정한 판(hold.toml)과 설치된 키트 파일이 같은가 (8장 동결: 프로젝트 단위)."""
    lock_f = root / "docs/hold/kit.lock.json"
    if not lock_f.exists():
        report.warn("docs/hold/kit.lock.json 이 없어 키트 판 고정을 확인하지 못했습니다 (v0.1 설치본이면 사람이 --upgrade)")
        return
    try:
        lock = json.loads(lock_f.read_text(encoding="utf-8"))
    except ValueError as e:
        report.fail("docs/hold/kit.lock.json", f"읽지 못했습니다: {e}")
        return
    want = str(cfg.get("hold", {}).get("version", ""))
    if want and lock.get("version") != want:
        report.fail("hold.toml", f"고정한 판 v{want} 와 설치된 키트 판 v{lock.get('version')} 이 다릅니다. 사람이 hold_init.py --upgrade 로 맞추세요")
    for rel, h in sorted(lock.get("files", {}).items()):
        f = root / rel
        if not f.exists():
            report.fail(rel, "고정한 판의 키트 파일이 없습니다")
        elif hashlib.sha256(f.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != h:
            report.fail(rel, f"키트 파일이 고정한 판(v{lock.get('version')})과 다릅니다. 검사 장치를 고치지 말고 사람에게 보고하세요 (R1)")


def sections(text: str) -> dict[str, str]:
    """'## 제목' 단위로 본문을 나눈다. 키는 제목 텍스트."""
    out: dict[str, str] = {}
    current = None
    buf: list[str] = []
    for line in text.splitlines():
        if line.startswith("## "):
            if current is not None:
                out[current] = "\n".join(buf)
            current, buf = line[3:].strip(), []
        elif current is not None:
            buf.append(line)
    if current is not None:
        out[current] = "\n".join(buf)
    return out


def find_section(secs: dict[str, str], name: str) -> str | None:
    for title, body in secs.items():
        if title == name or title.startswith(name + " ") or title.startswith(name + "("):
            return body
    return None


def registry_ids(path: Path) -> set[str]:
    if not path.exists():
        return set()
    ids = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and SH_ID.fullmatch(cells[0]):
            ids.add(cells[0])
    return ids


def check_mermaid_render(blocks: list[str], where: Path, report: Report) -> None:
    mmdc = shutil.which("mmdc")
    if not mmdc:
        return
    for i, block in enumerate(blocks, 1):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "in.mmd"
            src.write_text(block, encoding="utf-8")
            res = subprocess.run([mmdc, "-i", str(src), "-o", str(Path(tmp) / "out.svg")],
                                 capture_output=True, text=True)
            if res.returncode != 0:
                first = (res.stderr or res.stdout).strip().splitlines()[:1]
                report.fail(where, f"mermaid 블록 {i}이(가) 렌더링되지 않습니다: {' '.join(first)}")


def check_ids(text: str, known: set[str], where: Path, report: Report) -> None:
    for sid in sorted(set(SH_ID.findall(text)) - known):
        report.fail(where, f"{sid} 는 이해관계자 정의서에 없는 ID 입니다. 정의서에 추가를 제안하거나 ID를 고치세요")


def check_stage0(root: Path, paths: dict, report: Report) -> set[str]:
    reg = root / paths["stakeholders"]
    ids = registry_ids(reg)
    if not reg.exists():
        report.fail(reg.relative_to(root), "이해관계자 정의서가 없습니다 (착수)")
    elif not ids:
        report.fail(reg.relative_to(root), "정의서 표에 SH-ID 행이 하나도 없습니다. 예: | SH-U01 | 여행자 | 사용자 | …")
    ctx = root / paths["context_view"]
    if not ctx.exists():
        report.fail(ctx.relative_to(root), "시스템 컨텍스트 뷰 파일이 없습니다 (착수)")
    else:
        blocks = MERMAID_BLOCK.findall(ctx.read_text(encoding="utf-8"))
        if not blocks:
            report.fail(ctx.relative_to(root), "컨텍스트 뷰에 mermaid 블록이 없습니다")
        check_mermaid_render(blocks, ctx.relative_to(root), report)
    # 착수가 끝나지 않음: 양식의 자리표시(<예: …>, <모듈> 같은 칸)가 남아 있다 (경고 — 착수 중에는 정상)
    for f in (reg, ctx, root / paths.get("module_map", "docs/architecture/module-map.md")):
        if f.exists():
            body = re.sub(r"<!--.*?-->", "", f.read_text(encoding="utf-8"), flags=re.S)
            if PLACEHOLDER.search(body):
                report.warn(f"{f.relative_to(root).as_posix()}: 양식의 자리표시(<예: …> 등)가 남아 있습니다. 착수가 끝나지 않았습니다")
    return ids


SPEC_SECTION_NAMES = ("문제와 원하는 결과", "요구사항", "영향", "계약 질문", "그림", "열린 질문")


def check_change(change: Path, root: Path, ids: set[str], profile: str, report: Report) -> None:
    """변경 하나 = spec.md + plan.md (R4). 작은 변경은 changes/ 가 아니라 docs/issues/ 로 한다."""
    rel = change.relative_to(root)
    spec, plan = change / "spec.md", change / "plan.md"

    if not spec.exists():
        report.fail(rel, "spec.md 가 없습니다. 작은 변경(버그 수정 등)이면 changes/ 대신 docs/issues/ 이슈로 하세요 (R4)")
    else:
        text = spec.read_text(encoding="utf-8")
        secs = sections(text)
        titles = [line[3:].strip() for line in text.splitlines() if line.startswith("## ")]
        for t in sorted({t for t in titles if titles.count(t) > 1}):
            report.fail(rel / "spec.md", f"'## {t}' 절이 둘 이상입니다. 승인이 어느 절을 덮는지 모호해집니다 (R4)")
        for name in SPEC_SECTION_NAMES:   # '## 요구사항 (보충)' 처럼 이름이 같은 절도 둘이면 실패
            same = [t for t in titles if t == name or t.startswith(name + " ") or t.startswith(name + "(")]
            if len(same) > 1 and len(set(same)) > 1:
                report.fail(rel / "spec.md", f"'## {name}' 로 시작하는 절이 둘 이상입니다({', '.join(same)}). 한 절에 모으세요 (R4)")
        req_body = find_section(secs, "요구사항")
        preamble = text.split("\n## ", 1)[0] if not text.startswith("## ") else ""
        if any(RQ_LINE.match(line) for line in preamble.splitlines()):
            report.fail(rel / "spec.md", "첫 절 앞에 요구사항 정의 줄(- RQ-…:)이 있습니다. 요구사항은 '## 요구사항' 절에만 적습니다 (R4)")
        for title, body in secs.items():   # 요구사항 정의 줄은 '## 요구사항' 절에만 (다른 절의 RQ 정의는 승인을 빠져나간다)
            if body is req_body:
                continue
            if any(RQ_LINE.match(line) for line in body.splitlines()):
                report.fail(rel / "spec.md", f"'## {title}' 절에 요구사항 정의 줄(- RQ-…:)이 있습니다. 요구사항은 '## 요구사항' 절에만 적습니다 (R4)")
        if find_section(secs, "문제와 원하는 결과") is None:
            report.fail(rel / "spec.md", "'## 문제와 원하는 결과' 절이 없습니다 (R4)")
        reqs = find_section(secs, "요구사항")
        if reqs is None:
            report.fail(rel / "spec.md", "'## 요구사항' 절이 없습니다 (R4)")
        elif not RQ_LINE.search(reqs):
            report.fail(rel / "spec.md", "'## 요구사항'에 RQ-ID 가 붙은 요구사항이 없습니다. 예: - RQ-001: 도시와 인원을 받아 후보를 돌려준다 (R4)")
        impact = find_section(secs, "영향")
        if impact is None:
            report.fail(rel / "spec.md", "'## 영향' 절이 없습니다 (R4)")
        elif not SH_ID.search(impact):
            report.fail(rel / "spec.md", "'## 영향'에 이해관계자 정의서 ID(SH-…)가 없습니다 (R4)")
        pics = find_section(secs, "그림")
        if pics is None:
            report.fail(rel / "spec.md", "'## 그림' 절이 없습니다 (R4)")
        else:
            blocks = MERMAID_BLOCK.findall(pics)
            if not any(b.lstrip().startswith("sequenceDiagram") for b in blocks) and not FLOW_SKIP.search(pics):
                report.fail(rel / "spec.md", "'## 그림'에 sequenceDiagram 블록이 없습니다 (핵심 흐름, 실패 경로 포함). 흐름이 바뀌지 않으면 '흐름 생략: 이유' (R4)")
            if profile in ("standard", "regulated") and not any(b.lstrip().startswith(COMPONENT_KINDS) for b in blocks):
                if not SKIP_LINE.search(pics):
                    report.fail(rel / "spec.md", "'## 그림'에 컴포넌트 뷰(C4 또는 flowchart)가 없습니다. 바뀌지 않으면 '생략: 이유' (R4)")
        check_ids(text, ids, rel / "spec.md", report)
        check_mermaid_render(MERMAID_BLOCK.findall(text), rel / "spec.md", report)

    if plan.exists():
        text = plan.read_text(encoding="utf-8")
        psecs = sections(text)
        if find_section(psecs, "모듈별 작업 범위") is None:
            report.fail(rel / "plan.md", "'## 모듈별 작업 범위' 절이 없습니다 (모듈 = worktree 단위) (R4)")
        if find_section(psecs, "일정") is None:
            report.fail(rel / "plan.md", "'## 일정' 표가 없습니다. 작업·모듈·요구사항·예정 시작·예정 완료·실제 완료·상태 (R4)")
        check_ids(text, ids, rel / "plan.md", report)


def load_kit(name: str):
    """키트 스크립트를 파일 경로로 불러온다. 같은 이름의 폴더·모듈로 가릴 수 없게 (R1)."""
    import importlib.util
    path = Path(__file__).resolve().parent / f"{name}.py"
    if not path.is_file():
        raise ImportError(name)
    mod = sys.modules.get(name)
    if mod is not None and getattr(mod, "__file__", None) == str(path):
        return mod
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def check_trace(root: Path, only: list[Path] | None, report: Report) -> None:
    """요구사항 추적·승인 기록 정합성 (R2·R4). gen_dashboard.py 의 검사를 함께 돌린다."""
    try:
        gen_dashboard = load_kit("gen_dashboard")
    except ImportError:
        report.fail("scripts/gen_dashboard.py", "없습니다. 요구사항 추적·승인 검사(R2·R4)를 할 수 없습니다")
        return
    errors, _warnings = gen_dashboard.validate(root)
    if only:  # 변경 하나만 검사할 때는 그 변경의 오류만 (나머지는 커밋 전 전체 검사가 잡는다)
        prefixes = []
        for p in only:
            try:
                base = p.relative_to(root).as_posix() if p.is_absolute() else p.as_posix()
            except ValueError:
                continue
            prefixes += [base + "/", base + ":", base + ")"]   # 폴더 안 파일, 변경 승인(키 = 폴더), 요구사항의 변경
        errors = [e for e in errors if any(e.startswith(px) or (" " + px) in e or ("(" + px) in e for px in prefixes)]
    for e in errors:
        where, _, msg = e.partition(": ")
        report.fail(where, msg)


def run(root: Path, only: list[Path] | None = None, profile: str | None = None) -> Report:
    cfg = load_config(root)
    report = Report()
    if cfg.get("_error"):
        report.fail("hold.toml", cfg["_error"])
        return report
    paths = {**DEFAULTS, **cfg.get("paths", {})}
    profile = (profile or cfg.get("hold", {}).get("profile") or "lite").lower()
    check_kit_lock(root, cfg, report)
    ids = check_stage0(root, paths, report)

    changes_dir = root / paths["changes"]
    if only:
        targets = []
        for p in only:
            t = (p if p.is_absolute() else root / p).resolve()
            try:
                t.relative_to(root)
            except ValueError:
                report.fail(str(p), "프로젝트 밖의 폴더입니다")
                continue
            targets.append(t)
    elif changes_dir.exists():
        targets = sorted(p for p in changes_dir.iterdir() if p.is_dir() and not p.name.startswith(("_", ".")))
    else:
        targets = []
    for change in targets:
        if change.is_dir():
            check_change(change, root, ids, profile, report)
    check_trace(root, targets if only else None, report)
    if not shutil.which("mmdc"):
        report.warn("mmdc(mermaid-cli)가 없어 렌더 검사를 생략했습니다. 설치: npm i -g @mermaid-js/mermaid-cli")
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="HOLD 산출물·필수 뷰 검사")
    ap.add_argument("changes", nargs="*", type=Path, help="검사할 변경 폴더 (생략하면 전체)")
    ap.add_argument("--root", type=Path, default=Path(os.environ.get("CLAUDE_PROJECT_DIR") or "."))
    ap.add_argument("--profile", choices=["lite", "standard", "regulated"])
    args = ap.parse_args(argv)
    report = run(args.root.resolve(), args.changes or None, args.profile)
    for w in report.warnings:
        print(w, file=sys.stderr)
    if report.failures:
        print("\n".join(report.failures))
        return 1
    print("OK  HOLD 산출물 검사 통과")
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

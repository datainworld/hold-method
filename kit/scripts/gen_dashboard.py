#!/usr/bin/env python3
"""HOLD 비주얼 도구 생성 — 원칙 H8 "보이게 만든다", 규칙 R4(추적 검사)·R5(생성)·R2(승인 기록 대조).

사람과 에이전트가 같은 그림을 보고 이야기하도록, 커밋된 산출물에서 HTML 대시보드 하나를 만듭니다.
탭 세 개가 비주얼 도구 세 종입니다 (방법론 3.6절).

  공정 현황  사람의 결정 대기, 변경 현황(관문 셋), 계획 대비 진행, 요구사항 추적표, 세부 공정표, 이슈 관리표,
             방법론 점검표(자동: 훅 기록·검사 결과·마찰 기록)
  아키텍처   컨텍스트 뷰, 모듈 지도와 모듈 의존(사실), 계약 클래스 뷰, 핵심 흐름(단계별 재생), 이해관계자, ADR
  제품 목업  docs/mockups/*.html 목록과 미리보기

대시보드는 산출물에서 **생성**합니다. 손으로 고치지 않습니다 (다시 만들면 덮어씁니다).
원본을 고치면 그림이 바뀝니다: spec.md 의 RQ-ID, plan.md 의 "## 일정" 표, docs/issues/, docs/mockups/, docs/hold/friction.md.
"승인"은 승인 기록(docs/hold/approvals.toml)과 지금 내용의 해시가 같을 때만 표시합니다.

사용법:
  python scripts/gen_dashboard.py                  # .hold/dashboard/index.html 생성 (Git 밖)
  python scripts/gen_dashboard.py --check          # 추적 정합성만 검사 (끊긴 참조가 있으면 종료 코드 1)
  python scripts/gen_dashboard.py --snapshot gate2 # docs/hold/snapshots/<날짜>-gate2.html 로 보존본 (Regulated 감리 제출)
"""
from __future__ import annotations

import sys

if __name__ == "__main__" and sys.path and sys.path[0] and \
        sys.path[0].replace("\\", "/").rstrip("/") == __file__.replace("\\", "/").rsplit("/", 1)[0]:
    del sys.path[0]          # scripts/ 의 파일이 표준 모듈을 가리지 않게. 키트 스크립트끼리는 경로로 불러온다

import argparse
import ast
import datetime as dt
import hashlib
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    tomllib = None  # type: ignore[assignment]

RQ_ID = re.compile(r"\bRQ-\d{3,4}\b")
RQ_LINE = re.compile(r"^\s*[-*]\s*(RQ-\d{3,4})\s*[:：]\s*(.+?)\s*$")
SH_ID = re.compile(r"\bSH-[A-Z]\d{2,3}\b")
MERMAID_BLOCK = re.compile(r"```mermaid\s*\n(.*?)```", re.S)
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MOCKUP_META = re.compile(r"<!--\s*hold-mockup:(.*?)-->", re.S)
TITLE_TAG = re.compile(r"<title>(.*?)</title>", re.S | re.I)

SCHEDULE_COLUMNS = ["작업", "모듈", "요구사항", "예정 시작", "예정 완료", "실제 완료", "상태"]
SCHEDULE_STATES = {"예정", "진행", "완료", "보류"}
ISSUE_TYPES = {"결함", "개선", "위험", "결정 필요", "사고"}   # 결함·개선 = 작은 변경
ISSUE_STATES = {"열림", "진행", "닫힘"}
# 승인은 문서의 "상태" 글자가 아니라 승인 기록(docs/hold/approvals.toml)으로만 판정한다 (R2)
# 변경 하나가 지나는 길: 사람이 멈춰서 보는 관문은 셋 (2장)
STAGES = ["spec 작성", "승인 · 관문 1", "계약 확정 · 관문 2", "구현", "PR · 관문 3"]
RULES = [
    ("R1", "사람 소유 파일(보호 경로·비밀)은 고치지 않는다"),
    ("R2", "사람이 고를 일은 고르지 않는다 — 확정은 승인 기록으로"),
    ("R3", "모듈은 공개 창구로만, 계약을 깨지 않는다"),
    ("R4", "산출물은 검사기를 통과한다"),
    ("R5", "그림과 대시보드는 생성한다"),
    ("R6", "진행과 완료는 사실대로 보인다"),
    ("R7", "버그는 재현 테스트부터"),
    ("R8", "불편은 그날 한 줄로 남긴다"),
]
WEB_RULES = [("W1", "웹 지원 기준·정책·가이드 버전은 사람이 고정한다"),
             ("W2", "프런트엔드 코드는 고정된 가이드 검사를 통과한다")]
WEB_RULE_MAP = {"R14": "W1", "R17": "W1", "R15": "W2", "R16": "W2", "R18": "R2"}   # 웹 키트의 옛 번호
FRICTION_LINE = re.compile(r"^\s*[-*+]\s*(\d{4}[-./]\d{1,2}[-./]\d{1,2})\s*[·ㆍ|\-–—:]\s*(.+)$")
RULE_REF = re.compile(r"(?<![\w-])(R\d{1,2}|W[12]|H(?:10|[1-9]))(?![\w-])")
# v0.2 초안 번호로 적은 마찰도 새 번호로 센다 (5장 대응표)
OLD_RULE_MAP = {"R01": "R1", "R07": "R1", "R10": "R2", "R18": "R2", "R22": "R2", "R24": "R2",
                "R02": "R3", "R03": "R3", "R04": "R3", "R05": "R4", "R06": "R4", "R19": "R4", "R20": "R4", "R23": "R4",
                "R08": "R5", "R21": "R5", "R09": "R6", "R11": "R6", "R12": "R7", "R13": "R8",
                "R14": "W1", "R17": "W1", "R15": "W2", "R16": "W2"}
PRINCIPLES = [f"H{i}" for i in range(1, 11)]
# 칸마다 근거가 되는 장치가 있는가 (없으면 0 대신 "—")
HOOK_SOURCES = {"R1", "R2", "R3", "R4", "R5"}
NOW_SOURCES = {"R1", "R2", "R4", "R6"}
DATE_MIN, DATE_MAX = dt.date(2000, 1, 1), dt.date(2100, 12, 31)

DEFAULT_PATHS = {
    "stakeholders": "docs/architecture/stakeholders.md",
    "context_view": "docs/architecture/views/context.md",
    "module_map": "docs/architecture/module-map.md",
    "changes": "changes",
    "contracts": "app/contracts",
    "modules": "app/modules",
    "agent": "app/agent",
    "generated_views": "docs/architecture/views/generated",
    "adr": "docs/adr",
    "issues": "docs/issues",
    "mockups": "docs/mockups",
    "tests": "tests",
    "approvals": "docs/hold/approvals.toml",
    "friction": "docs/hold/friction.md",
    "hook_log": ".hold/logs/hooks.jsonl",
    "dashboard": ".hold/dashboard/index.html",
    "snapshots": "docs/hold/snapshots",
}
MERMAID_SRC = "https://cdn.jsdelivr.net/npm/mermaid@11.17.2/dist/mermaid.esm.min.mjs"


# ── 산출물 읽기 ──────────────────────────────────────────────────────

class ConfigError(Exception):
    pass


def load_config(root: Path) -> dict:
    f = root / "hold.toml"
    if tomllib is None or not f.exists():
        return {}
    try:
        with f.open("rb") as fh:
            return tomllib.load(fh)
    except Exception as e:  # noqa: BLE001
        raise ConfigError(f"hold.toml 을 읽지 못했습니다: {e}") from e


def read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def sections(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    current, buf = None, []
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


def section(text: str, name: str) -> str | None:
    for title, body in sections(text).items():
        if title == name or title.startswith(name + " ") or title.startswith(name + "("):
            return body
    return None


def first_heading(text: str, default: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return default


def split_row(line: str) -> list[str]:
    """마크다운 표의 한 행. '\\|' 이스케이프는 칸 구분자가 아니다."""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", s)]


def md_tables(text: str) -> list[list[list[str]]]:
    """마크다운 파이프 표들을 [행][칸] 으로. 구분선 행은 뺀다."""
    tables, cur = [], []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("|"):
            cells = split_row(s)
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue
            cur.append(cells)
        elif cur:
            tables.append(cur)
            cur = []
    if cur:
        tables.append(cur)
    return tables


def norm_text(text: str) -> str:
    return "\n".join(line.rstrip() for line in text.replace("\r\n", "\n").split("\n")).strip() + "\n"


SPEC_DECISION_SECTIONS = ("문제와 원하는 결과", "요구사항", "계약 질문")   # spec 에서 변경 승인이 덮는 절 (결정 절)
CONTRACT_QUESTIONS = "계약 질문"         # 관문 2 에서 사람이 답을 적는 절 (--contract 가 함께 기록)
HANDOFF = "handoff:"                     # 승인 기록의 넘겨줌 줄: handoff:<초안>=<확정 위치> (사람이 옮겨 확정함)
MD_LINK = re.compile(r"\]\(\s*(<[^>]+>|[^)\s]+)")


CONTRACT_ASKED = "계약 질문 (질문)"      # 계약 질문 절에서 답(→ 뒤)을 뺀 질문만. 관문 2 에서 질문이 바뀌면 안 된다


def question_lines(body: str) -> str:
    body = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    return "\n".join(re.split(r"\s*(?:→|->)", line, maxsplit=1)[0].rstrip() for line in body.splitlines() if line.strip())


def approval_hash(path: Path, part: str | None) -> str | None:
    """승인 대상의 내용 해시. part 가 있으면 그 '## 절' 본문, 없으면 파일 전체."""
    text = read(path)
    if not text:
        return None
    if part == CONTRACT_ASKED:
        body = section(text, CONTRACT_QUESTIONS)
        if body is None:
            return None
        text = question_lines(body)
    elif part:
        body = section(text, part)
        if body is None:
            return None
        text = body
    return hashlib.sha256(norm_text(text).encode("utf-8")).hexdigest()


def load_approvals(root: Path, rel: str, errors: list[str]) -> dict[tuple[str, str], dict]:
    f = root / rel
    if not f.exists() or tomllib is None:
        return {}
    try:
        data = tomllib.loads(read(f))
    except Exception as e:  # noqa: BLE001
        errors.append(f"{rel}: 승인 기록을 읽지 못했습니다 ({e})")
        return {}
    out = {}
    for a in data.get("approval", []):
        out[(str(a.get("file", "")), str(a.get("part", "")))] = a
    return out


def mockup_meta(text: str) -> dict[str, str] | None:
    mm = MOCKUP_META.search(text)
    if not mm:
        return None
    meta = {}
    for part in mm.group(1).split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            meta[k.strip()] = v.strip()
    return meta


def mockup_files(root: Path, paths: dict) -> list[Path]:
    mdir = root / paths["mockups"]
    if not mdir.exists():
        return []
    return sorted(f for f in mdir.rglob("*.html")
                  if not any(part.startswith(("_", ".")) for part in f.relative_to(mdir).parts))


def spec_targets(root: Path, paths: dict, cid: str, text: str) -> set[str]:
    """spec 이 가리키는 목업·ADR (있든 없든): 마크다운 링크 대상(공백·%20·<…> 포함)과 본문에 적힌 경로."""
    rel = f"{paths['changes']}/{cid}"
    mock_dir, adr_dir = paths["mockups"].rstrip("/"), paths["adr"].rstrip("/")
    out: set[str] = set()
    for m in re.finditer(re.escape(mock_dir) + r"/[\w./\-]+?\.html|" + re.escape(adr_dir) + r"/[\w./\-]+?\.md", text):
        out.add(m.group(0))
    base = root.resolve()
    for m in MD_LINK.finditer(text):
        t = urllib.parse.unquote(m.group(1).strip("<>").split("#", 1)[0]).strip()
        if not t or "://" in t or t.startswith("mailto:"):
            continue
        for cand in ((root / rel / t), (root / t)):
            try:
                r = cand.resolve().relative_to(base).as_posix()
            except ValueError:
                continue
            if (r.startswith(mock_dir + "/") and r.endswith(".html")) or (r.startswith(adr_dir + "/") and r.endswith(".md")):
                out.add(r)
                break
    return out


def change_components(root: Path, paths: dict, cid: str) -> list[tuple[str, str]]:
    """변경 승인 한 번에 묶이는 것: spec 의 결정 절(문제와 원하는 결과·요구사항·계약 질문, 절마다), 그 변경의 목업
    (표식 변경=<cid> 또는 spec 링크), spec 이 링크한 ADR, 계약 초안, 골든 테스트 초안. [(경로, 절)] — 절이 "" 면 파일 전체."""
    rel = f"{paths['changes']}/{cid}"
    spec = read(root / rel / "spec.md")
    comps = {(f"{rel}/spec.md", name) for name in SPEC_DECISION_SECTIONS} | {(f"{rel}/spec.md", CONTRACT_ASKED)}
    for t in spec_targets(root, paths, cid, spec):
        if (root / t).is_file():
            comps.add((t, ""))
    for f in mockup_files(root, paths):
        meta = mockup_meta(read(f)) or {}
        if meta.get("변경") == cid:
            comps.add((f.relative_to(root).as_posix(), ""))
    for name in ["contract_draft.py"] + sorted(x.name for x in (root / rel).glob("golden_*.py")):
        if (root / rel / name).exists():
            comps.add((f"{rel}/{name}", ""))
    return sorted(comps)


def is_handoff_draft(key: str) -> bool:
    """승인 뒤 사람이 옮겨 확정하는 초안 (계약 초안 → app/contracts, 골든 초안 → tests/golden).
    사라져도 되는 것은 승인 기록에 넘겨줌(handoff:) 줄이 있을 때뿐이다."""
    name = key.split("#", 1)[0].rsplit("/", 1)[-1]
    return name == "contract_draft.py" or (name.startswith("golden_") and name.endswith(".py"))


def golden_dest(name: str) -> str:
    """golden_<x>.py → test_<x>.py (golden_test_<x>.py 도 test_<x>.py)."""
    stem = name[len("golden_"):]
    return stem if stem.startswith("test_") else "test_" + stem


def record_parts(rec: dict) -> tuple[dict[str, str], dict[str, str]]:
    """승인 기록의 parts → ({부분: 해시}, {넘겨준 초안: 확정 위치})."""
    parts, handed = {}, {}
    for x in rec.get("parts", []):
        if "=" not in x:
            continue
        k, v = x.split("=", 1)
        if k.startswith(HANDOFF):
            handed[k[len(HANDOFF):]] = v
        else:
            parts[k] = v
    return parts, handed


def component_hashes(root: Path, comps: list[tuple[str, str]]) -> dict[str, str]:
    return {f"{f}#{part}" if part else f: (approval_hash(root / f, part or None) or "없음") for f, part in comps}


def combined_hash(hashes: dict[str, str]) -> str:
    return hashlib.sha256("\n".join(f"{k}={v}" for k, v in sorted(hashes.items())).encode("utf-8")).hexdigest()


@dataclass
class Task:
    change: str
    name: str
    module: str
    rqs: list[str]
    start: str
    due: str
    done: str
    state: str


@dataclass
class Requirement:
    rid: str
    text: str
    change: str
    approved: bool
    tasks: list[Task] = field(default_factory=list)
    tests: list[str] = field(default_factory=list)
    mockups: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)


@dataclass
class Change:
    cid: str
    title: str
    has: dict[str, bool]
    approved: bool
    tasks: list[Task]
    sequences: list[str]


@dataclass
class Issue:
    iid: str
    title: str
    kind: str
    state: str
    opened: str
    closed: str
    owner: str
    related: list[str]
    options: str
    path: str


@dataclass
class Mockup:
    path: str
    title: str
    rqs: list[str]
    state: str
    change: str
    approved: bool


@dataclass
class Model:
    root: Path
    paths: dict
    cfg: dict
    today: dt.date
    changes: list[Change] = field(default_factory=list)
    reqs: dict[str, Requirement] = field(default_factory=dict)
    issues: list[Issue] = field(default_factory=list)
    mockups: list[Mockup] = field(default_factory=list)
    adrs: list[tuple[str, str, str]] = field(default_factory=list)
    approvals: int = 0
    approval_status: dict = field(default_factory=dict)   # (file, part) → 일치 / 바뀜 / 대상 없음 / 사라짐 / 검사 안 됨
    owners: dict = field(default_factory=dict)            # 공유 파일 → 그 파일을 맡은 변경 승인
    checklist: list[dict] = field(default_factory=list)
    friction: list[tuple[str, str, str]] = field(default_factory=list)
    friction_unread: int = 0
    log_meta: dict = field(default_factory=dict)
    principle_friction: dict = field(default_factory=dict)
    inputs: dict[str, str] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _date(s: str) -> dt.date | None:
    try:
        d = dt.date.fromisoformat(s)
    except (TypeError, ValueError):
        return None
    return d if DATE_MIN <= d <= DATE_MAX else None


def check_date(value: str, label: str, where: str, errors: list[str], required: bool = True) -> dt.date | None:
    if not value or value == "-":
        if required:
            errors.append(f"{where}: {label} 날짜가 없습니다 (YYYY-MM-DD)")
        return None
    d = _date(value) if DATE.match(value) else None
    if d is None:
        errors.append(f"{where}: {label} '{value}'는 2000-01-01~2100-12-31 범위의 YYYY-MM-DD 가 아닙니다")
    return d


def parse_schedule(text: str, cid: str, where: str, errors: list[str]) -> list[Task] | None:
    body = section(text, "일정")
    if body is None:
        return None
    tasks: list[Task] = []
    tables = md_tables(body)
    if not tables:
        errors.append(f"{where}: '## 일정' 절에 표가 없습니다")
        return tasks
    header, *rows = tables[0]
    missing = [c for c in SCHEDULE_COLUMNS if c not in header]
    if missing:
        errors.append(f"{where}: '## 일정' 표에 칸이 없습니다: {', '.join(missing)}")
        return tasks
    idx = {c: header.index(c) for c in SCHEDULE_COLUMNS}
    for n, r in enumerate(rows, 1):
        if r and r[0] == "<작업 이름>":
            continue   # 양식의 자리표시 행
        if len(r) != len(header):
            errors.append(f"{where}: 일정 표 {n}번째 행의 칸 수가 {len(r)}개입니다 (머리글 {len(header)}개): | {' | '.join(r)} |")
            continue
        get = lambda c: r[idx[c]].strip()  # noqa: E731
        t = Task(cid, get("작업"), get("모듈"), RQ_ID.findall(get("요구사항")),
                 get("예정 시작"), get("예정 완료"), get("실제 완료"), get("상태"))
        label = f"일정 '{t.name or n}'"
        if not t.name or t.name.startswith("<"):
            errors.append(f"{where}: 일정 표 {n}번째 행에 작업 이름이 없거나 자리표시 그대로입니다")
        s = check_date(t.start, f"{label}의 예정 시작", where, errors)
        d = check_date(t.due, f"{label}의 예정 완료", where, errors)
        done = check_date(t.done, f"{label}의 실제 완료", where, errors, required=(t.state == "완료"))
        if s and d and s > d:
            errors.append(f"{where}: {label}의 예정 시작({t.start})이 예정 완료({t.due})보다 늦습니다")
        if s and done and done < s:
            errors.append(f"{where}: {label}의 실제 완료({t.done})가 예정 시작({t.start})보다 이릅니다")
        if t.state not in SCHEDULE_STATES:
            errors.append(f"{where}: {label}의 상태 '{t.state}'는 {'/'.join(sorted(SCHEDULE_STATES))} 중 하나여야 합니다")
        if done and t.state != "완료":
            errors.append(f"{where}: {label}에 실제 완료 날짜가 있는데 상태가 '{t.state}'입니다")
        tasks.append(t)
    return tasks


def test_rq_ids(path: Path) -> list[str]:
    """테스트 파일에서 '검증 연결'로 인정하는 RQ-ID: 모듈·클래스·함수 docstring 과 @pytest.mark.rq("RQ-…").
    skip·xfail 이 붙은 테스트(와 모듈 수준 pytestmark 의 skip)는 연결로 치지 않는다."""
    try:
        tree = ast.parse(read(path))
    except SyntaxError:
        return []

    def deco_names(node) -> list[str]:
        return [ast.unparse(d) for d in getattr(node, "decorator_list", [])]

    def skipped(names: list[str]) -> bool:
        return any(re.search(r"\b(skip|skipif|xfail)\b", n) for n in names)

    module_skip = False
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "pytestmark" for t in node.targets):
            module_skip = skipped([ast.unparse(node.value)])
    if module_skip:
        return []
    ids: set[str] = set()
    has_tests = False
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names = deco_names(node)
            if node.name.startswith(("test", "Test")):
                has_tests = True
            if skipped(names):
                continue
            ids.update(RQ_ID.findall(ast.get_docstring(node) or ""))
            for n in names:
                if re.search(r"mark\.rq\b", n):
                    ids.update(RQ_ID.findall(n))
    if has_tests:
        ids.update(RQ_ID.findall(ast.get_docstring(tree) or ""))
    return sorted(ids)


def collect(root: Path, today: dt.date | None = None) -> Model:
    cfg = load_config(root)
    paths = {**DEFAULT_PATHS, **cfg.get("paths", {})}
    m = Model(root, paths, cfg, today or dt.date.today())
    approvals = load_approvals(root, paths["approvals"], m.errors)

    m.approvals = len(approvals)
    approved_files: set[str] = set()
    changes_dir = paths["changes"].rstrip("/")

    def is_change_key(key: str) -> bool:
        return key.startswith(changes_dir + "/") and key.count("/") == changes_dir.count("/") + 1

    def live_change(key: str) -> bool:
        name = key.rsplit("/", 1)[-1]
        return is_change_key(key) and not name.startswith(("_", ".")) and (root / key / "spec.md").exists()

    # 단일 대상(결정 필요 이슈의 결정 절, 단독 승인한 ADR·파일)은 유형·상태와 무관하게 언제나 대조한다 (R2)
    for (key, part), rec in sorted(approvals.items()):
        if not part and is_change_key(key):
            continue
        f = root / key
        if not f.is_file():
            m.approval_status[(key, part)] = "사라짐"
            m.errors.append(f"{key}: 사람이 승인한 파일이 사라졌습니다. 되돌리세요 — 이슈는 닫고, ADR 은 새 ADR 로 대체합니다 (R2)")
            continue
        if rec.get("sha256") == approval_hash(f, part or None):
            m.approval_status[(key, part)] = "일치"
            continue
        m.approval_status[(key, part)] = "바뀜"
        what = "결정" if part == "결정" else "승인한 내용"
        m.errors.append(f"{key}: {what}이(가) 승인 뒤에 바뀌었습니다. 사람이 다시 승인하세요"
                        f"(python scripts/approve.py {key}) (R2)")

    def check_record(key: str, part: str, now: str | None, what: str) -> bool:
        """단일 대상의 승인이 지금 유효한가 (대조와 오류는 위에서 한 번만)."""
        return m.approval_status.get((key, part)) == "일치"

    # 같은 파일을 여러 변경이 묶었으면, 그 파일은 가장 나중의 승인이 맡는다 (앞선 승인은 넘겨줌).
    # 폴더가 남아 있는 변경의 승인만 넘겨받을 수 있다 — 치운 변경은 아무것도 맡지 않는다.
    owner: dict[str, tuple[str, str, str]] = {}
    for (key, part), rec in approvals.items():
        if part or not live_change(key):
            continue
        stamp = (str(rec.get("time") or str(rec.get("date", "")) + "T00:00:00"), "", key)   # 승인 시각 순 (옛 기록은 날짜)
        for k in record_parts(rec)[0]:
            f = k.split("#", 1)[0]
            if f not in owner or stamp > owner[f]:
                owner[f] = stamp
    m.owners = {f: st[2] for f, st in owner.items()}
    for (key, part), rec in approvals.items():
        if not part and is_change_key(key) and not live_change(key):
            name = key.rsplit("/", 1)[-1]
            archived = any(p.is_dir() and (p / name).is_dir() for p in (root / changes_dir).glob("_*")) \
                if (root / changes_dir).exists() else False
            if archived or (root / key).is_dir():
                m.approval_status[(key, part)] = "대상 없음" if archived else "검사 안 됨"
            else:
                m.approval_status[(key, part)] = "사라짐"
                m.errors.append(f"{key}: 사람이 승인한 변경 폴더가 사라졌습니다. 끝난 변경은 {changes_dir}/_archive/ 로 옮겨 보관합니다 (R2)")

    def check_change(key: str, now: dict[str, str]) -> bool:
        """변경 승인: 묶인 것마다 비교한다. 빠짐·추가·내용 바뀜을 나눠 알린다."""
        rec = approvals.get((key, ""))
        if not rec:
            return False
        before, handed = record_parts(rec)
        mine = lambda k: owner.get(k.split("#", 1)[0], ("", "", key))[2] == key  # noqa: E731
        problems = []
        for k, h in sorted(before.items()):
            if not mine(k):
                continue                                   # 더 나중의 변경 승인이 넘겨받음
            if k not in now:
                if k in handed and not (root / k).exists():
                    continue                               # 사람이 옮겨 확정함 (approve.py 가 기록)
                problems.append(f"빠짐 {k}")
            elif now[k] != h:
                problems.append(f"내용 바뀜 {k}")
        for k in sorted(now.keys() - before.keys()):
            f = k.split("#", 1)[0]
            if f in owner and owner[f][2] != key:
                continue
            problems.append(f"추가됨 {k}")
        if problems:
            m.approval_status[(key, "")] = "바뀜"
            m.errors.append(f"{key}: 변경 승인 뒤에 바뀌었습니다 — {', '.join(problems)}. "
                            "사람이 다시 승인하거나(python scripts/approve.py " + key + ") 새 변경으로 하세요 (R2)")
            return False
        m.approval_status[(key, "")] = "일치"
        return True

    def track(rel: str) -> None:
        h = approval_hash(root / rel, None)
        if h:
            m.inputs[rel] = h

    # 변경과 요구사항
    cdir = root / paths["changes"]
    dirs = sorted(p for p in cdir.iterdir() if p.is_dir() and not p.name.startswith(("_", "."))) if cdir.exists() else []
    seen: dict[str, str] = {}
    for d in dirs:
        spec, plan = read(d / "spec.md"), read(d / "plan.md")
        rel = d.relative_to(root).as_posix()
        for name, text in (("spec.md", spec), ("plan.md", plan)):
            if text:
                track(f"{rel}/{name}")
        approved = False
        if spec:
            comps = change_components(root, paths, d.name)
            approved = check_change(rel, component_hashes(root, comps))
            if approved:
                approved_files.update(f for f, part in comps if not part)
        if spec:
            body = section(spec, "요구사항") or ""
            for line in body.splitlines():
                mm = RQ_LINE.match(line)
                if not mm:
                    continue
                rid, txt = mm.groups()
                if rid in seen:
                    m.errors.append(f"{rel}/spec.md: {rid} 는 {seen[rid]} 에서 이미 쓴 요구사항 ID 입니다 (프로젝트 전체에서 유일해야 함)")
                    continue
                seen[rid] = f"{rel}/spec.md"
                m.reqs[rid] = Requirement(rid, txt, d.name, approved)
        tasks = parse_schedule(plan, d.name, f"{rel}/plan.md", m.errors) if plan else []
        if spec:
            for t in spec_targets(root, paths, d.name, spec):
                if not (root / t).is_file():
                    m.errors.append(f"{rel}/spec.md: 링크한 {'목업' if t.endswith('.html') else 'ADR'}이 없습니다: {t} (R4)")
        seqs = [b for b in MERMAID_BLOCK.findall(section(spec, "그림") or section(spec, "뷰") or "")
                if b.lstrip().startswith("sequenceDiagram")] if spec else []
        m.changes.append(Change(d.name, first_heading(spec, d.name).split(":", 1)[-1].strip(),
                                {"spec": bool(spec), "plan": bool(plan),
                                 "contract_draft": (d / "contract_draft.py").exists()},
                                approved, tasks or [], seqs))

    def link(rid: str, where: str) -> Requirement | None:
        r = m.reqs.get(rid)
        if r is None:
            m.errors.append(f"{where}: {rid} 는 어느 spec.md 의 '## 요구사항'에도 없는 ID 입니다")
        return r

    for c in m.changes:
        for t in c.tasks:
            for rid in t.rqs:
                r = link(rid, f"{paths['changes']}/{c.cid}/plan.md")
                if r:
                    r.tasks.append(t)
    # 승인 없이 진행: 어느 plan 에 적혔든, 승인되지 않은 요구사항의 작업이 진행·완료면 오류 (R2)
    # (승인 기록은 있는데 승인 뒤에 바뀐 경우는 변경 단위 R2 오류가 이미 있으므로 여기서 겹치지 않는다)
    for r in m.reqs.values():
        busy = [t for t in r.tasks if t.state in ("진행", "완료")]
        if not r.approved and busy and (f"{paths['changes']}/{r.change}", "") not in approvals:
            where = ", ".join(sorted({f"{paths['changes']}/{t.change}/plan.md" for t in busy}))
            m.errors.append(f"{r.rid} ({paths['changes']}/{r.change}): 사람이 승인하지 않은 요구사항인데 진행·완료 작업이 있습니다 "
                            f"({where}). 구현 전에 변경 승인(관문 1)을 받으세요: python scripts/approve.py {paths['changes']}/{r.change} (R2)")

    # 테스트: docstring 과 @pytest.mark.rq 만 연결로 인정 (그 밖의 'RQ-' 글자는 무시)
    tdir = root / paths["tests"]
    if tdir.exists():
        for f in sorted(tdir.rglob("*.py")):
            relf = f.relative_to(root).as_posix()
            for rid in test_rq_ids(f):
                r = link(rid, relf)
                if r:
                    r.tests.append(relf)
    for pattern in cfg.get("dashboard", {}).get("rq_test_globs", []):   # 웹 테스트 등 (.ts/.js): 글자 기준, 약한 연결
        for f in sorted(root.glob(pattern)):
            relf = f.relative_to(root).as_posix()
            for rid in sorted(set(RQ_ID.findall(read(f)))):
                r = link(rid, relf)
                if r:
                    r.tests.append(relf)

    # 이슈
    idir = root / paths["issues"]
    if idir.exists():
        for f in sorted(idir.glob("*.md")):
            if f.name.startswith(("_", ".")):
                continue
            text = read(f)
            relf = f.relative_to(root).as_posix()
            track(relf)
            meta = {}
            for line in text.splitlines()[:20]:
                mm = re.match(r"^\s*-\s*([^:：]+)[:：]\s*(.*)$", line)
                if mm:
                    meta[mm.group(1).strip()] = re.sub(r"\s+#.*$", "", mm.group(2)).strip()
            title = first_heading(text, f.stem)
            iid = title.split(":", 1)[0].strip() if title.startswith("ISS-") else f.stem
            kind, state = meta.get("유형", ""), meta.get("상태", "")
            if kind not in ISSUE_TYPES:
                m.errors.append(f"{relf}: 유형 '{kind}'는 {'/'.join(sorted(ISSUE_TYPES))} 중 하나여야 합니다")
            if state not in ISSUE_STATES:
                m.errors.append(f"{relf}: 상태 '{state}'는 {'/'.join(sorted(ISSUE_STATES))} 중 하나여야 합니다")
            opened = check_date(meta.get("열림", ""), "열림", relf, m.errors)
            closed = check_date(meta.get("닫힘", ""), "닫힘", relf, m.errors, required=(state == "닫힘"))
            if opened and closed and closed < opened:
                m.errors.append(f"{relf}: 닫힘({meta.get('닫힘')})이 열림({meta.get('열림')})보다 이릅니다")
            if kind == "결정 필요" and state == "닫힘":
                decision = (section(text, "결정") or "")
                if not re.sub(r"<!--.*?-->", "", decision, flags=re.S).strip():
                    m.errors.append(f"{relf}: 결정 필요 이슈가 '## 결정' 없이 닫혔습니다. 결정은 사람이 적습니다")
                elif not check_record(relf, "결정", approval_hash(f, "결정"), "결정"):
                    m.errors.append(f"{relf}: 결정 필요 이슈를 닫으려면 사람의 승인 기록이 있어야 합니다 (python scripts/approve.py {relf})")
            related = [x.strip() for x in re.split(r"[,\s]+", meta.get("관련", "")) if x.strip()]
            issue = Issue(iid, title.split(":", 1)[-1].strip(), kind, state, meta.get("열림", ""), meta.get("닫힘", ""),
                          meta.get("담당", ""), related, (section(text, "선택지") or "").strip(), relf)
            m.issues.append(issue)
            for rid in RQ_ID.findall(" ".join(related)):
                r = link(rid, relf)
                if r and state != "닫힘":
                    r.issues.append(iid)

    # 목업
    change_names = {c.cid for c in m.changes}
    if True:
        for f in mockup_files(root, paths):
            text = read(f)
            relf = f.relative_to(root).as_posix()
            track(relf)
            meta = mockup_meta(text)
            if meta is None:
                meta = {}
                m.errors.append(f"{relf}: 맨 위에 '<!-- hold-mockup: 요구사항=RQ-…; 변경=<변경 폴더 이름> -->' 표식이 없습니다 (R4)")
            elif not meta.get("변경"):
                m.errors.append(f"{relf}: 표식에 '변경=<변경 폴더 이름>' 이 없습니다. 어느 변경의 승인에 묶일지 알 수 없습니다 (R4)")
            elif meta["변경"] not in change_names:
                m.errors.append(f"{relf}: 표식의 변경='{meta['변경']}' 에 해당하는 changes/ 폴더가 없습니다 (폴더 이름만 적습니다) (R4)")
            ok = relf in approved_files or check_record(relf, "", approval_hash(f, None), "목업")
            tm = TITLE_TAG.search(text)
            mock = Mockup(relf, html.unescape(tm.group(1).strip()) if tm else f.stem,
                          RQ_ID.findall(meta.get("요구사항", "")), "승인" if ok else "미승인", meta.get("변경", ""), ok)
            m.mockups.append(mock)
            for rid in mock.rqs:
                r = link(rid, relf)
                if r:
                    r.mockups.append(relf)

    # ADR
    adir = root / paths["adr"]
    if adir.exists():
        for f in sorted(adir.glob("*.md")):
            relf = f.relative_to(root).as_posix()
            text = read(f)
            track(relf)
            if relf in approved_files:
                how = "승인 (변경 승인에 포함)"
            elif check_record(relf, "", approval_hash(f, None), "ADR"):
                how = "승인 (단독)"
            else:
                how = "미승인"
            m.adrs.append((relf, first_heading(text, f.stem), how))

    # 새 모듈은 작은 변경이 아니다: 코드의 모듈은 모두 모듈 지도(사람 소유)에 있어야 한다
    mm_text = read(root / paths["module_map"])
    mods = root / paths["modules"]
    if mm_text and mods.exists():
        names = {re.sub(r"[`*\s]", "", row[0]) for tb in md_tables(mm_text) for row in tb if row}   # 표의 첫 칸만 모듈 이름
        for d in sorted(x for x in mods.iterdir() if x.is_dir() and not x.name.startswith(("_", "."))):
            if d.name not in names:
                m.errors.append(f"{d.relative_to(root).as_posix()}: 모듈 지도({paths['module_map']})에 없는 모듈입니다. "
                                "새 모듈은 작은 변경이 아닙니다 — spec 과 ADR 로 사람의 승인을 받고, 사람이 모듈 지도에 추가합니다 (R4)")

    # 관문 2 를 건너뜀: 승인된 변경에 계약 초안이 남아 있는데 작업이 완료됨 (R2)
    for c in m.changes:
        if c.approved and c.has["contract_draft"] and any(t.state == "완료" for t in c.tasks):
            m.errors.append(f"{paths['changes']}/{c.cid}: 계약 초안(contract_draft.py)이 아직 확정되지 않았는데 완료한 작업이 있습니다. "
                            f"관문 2 를 먼저: 사람이 계약 질문에 답하고 python scripts/approve.py {paths['changes']}/{c.cid} "
                            f"--contract {paths['contracts']}/<파일>.py (R2)")

    # 끊긴 추적 (경고: 다음 단계에서 채워질 수 있음)
    for r in m.reqs.values():
        if not r.approved and r.tests and (f"{paths['changes']}/{r.change}", "") not in approvals:
            m.warnings.append(f"{r.rid}: 사람이 승인하지 않은 요구사항에 테스트가 연결되어 있습니다 ({', '.join(r.tests)})")
        if r.approved and not r.tasks and any(c.cid == r.change and c.has["plan"] for c in m.changes):
            m.warnings.append(f"{r.rid}: plan.md 일정 표에 이 요구사항을 맡은 작업이 없습니다")
        if r.tasks and all(t.state == "완료" for t in r.tasks) and not r.tests:
            m.warnings.append(f"{r.rid}: 작업은 모두 완료인데 이 ID 를 docstring 에 적은 테스트가 없습니다 (검증 누락)")
    build_checklist(m)
    return m


def rule_id(raw: str) -> str:
    raw = OLD_RULE_MAP.get(raw, raw)
    return {"R%d" % i: "R%d" % i for i in range(1, 9)}.get(raw, raw)


def build_checklist(m: Model, check_failures: list[str] | None = None) -> None:
    """방법론 점검표 (자동): 규칙마다 훅이 작동한 횟수(훅 실행 한 번에 규칙당 1), 지금의 위반·경고, 마찰 기록 수.
    사람이 채우는 칸은 없다. 근거 장치가 없는 칸은 0 이 아니라 "—" 로 보인다.
    프로젝트가 끝나면 이 표로 규칙마다 유지·수정·삭제를 판정한다 (8장)."""
    rules = list(RULES) + (list(WEB_RULES) if "web" in m.cfg else [])
    ids = {rid for rid, _ in rules}
    hooks = {rid: 0 for rid in ids}
    m.log_meta = {"entries": 0, "first": "", "last": ""}
    log = m.root / m.paths["hook_log"]
    if log.exists():
        for line in read(log).splitlines():
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            m.log_meta["entries"] += 1
            ts = str(rec.get("ts", ""))
            m.log_meta["first"] = m.log_meta["first"] or ts
            m.log_meta["last"] = ts or m.log_meta["last"]
            got = set(rec.get("rules", [])) | ({rec["rule"]} if isinstance(rec.get("rule"), str) else set())
            for rid in {WEB_RULE_MAP.get(x, rule_id(x)) for x in got}:
                if rid in hooks:
                    hooks[rid] += 1
    now = {rid: 0 for rid in ids}
    failures = check_failures if check_failures is not None else m.errors
    for e in failures:
        tag = re.findall(r"\((R\d)\)", e)
        rid = tag[-1] if tag else "R4"
        if rid in now:
            now[rid] += 1
    gaps = sum(1 for w in m.warnings if "검증 누락" in w)
    now["R6"] += gaps
    friction = {rid: 0 for rid in ids | set(PRINCIPLES)}
    m.friction_unread = 0
    m.friction = []                       # 두 번 불려도(collect, build) 같은 결과
    fr = m.root / m.paths["friction"]
    if fr.exists():
        body = re.sub(r"<!--.*?-->", "", read(fr), flags=re.S)
        for line in body.splitlines():
            if not re.match(r"^\s*[-*+]\s+\S", line):
                continue
            if "(예시 — 지우세요)" in line:
                continue
            mm = FRICTION_LINE.match(line)
            if not mm:
                m.friction_unread += 1
                continue
            found = sorted({rule_id(x) for x in RULE_REF.findall(mm.group(2))} & set(friction))
            text = re.sub(r"^(?:(?:R\d{1,2}|W[12]|H\d{1,2})\s*[,/]?\s*)+[·ㆍ|\-–—:]\s*", "", mm.group(2).strip())
            m.friction.append((mm.group(1), ", ".join(found) or "-", text))
            for rid in found:
                friction[rid] += 1
    decisions = [i for i in m.issues if i.kind == "결정 필요"]
    waits = []
    for i in decisions:
        o = _date(i.opened)
        c = _date(i.closed) if i.state == "닫힘" else m.today
        if o and c:
            waits.append((c - o).days)
    small = sum(1 for i in m.issues if i.kind in ("결함", "개선"))
    pending = sum(1 for c in m.changes if c.has["spec"] and not c.approved)
    notes = {
        "R2": f"승인 기록 {m.approvals}건 · 승인 대기 변경 {pending}건 · 결정 필요 {len(decisions)}건"
              + (f" (대기 평균 {sum(waits) / len(waits):.1f}일)" if waits else ""),
        "R6": f"검증 누락 {gaps}건",
        "R7": f"작은 변경(결함·개선 이슈) {small}건",
        "R8": f"마찰 기록 {len(m.friction)}줄" + (f" · 읽지 못한 줄 {m.friction_unread}" if m.friction_unread else ""),
    }
    dash = "—"
    m.checklist = [{"rule": rid, "text": text,
                    "hooks": hooks[rid] if rid in HOOK_SOURCES else dash,
                    "now": now[rid] if rid in NOW_SOURCES else dash,
                    "friction": friction[rid], "note": notes.get(rid, "")} for rid, text in rules]
    m.principle_friction = {h: friction[h] for h in PRINCIPLES}


def req_state(r: Requirement) -> tuple[str, str]:
    """(상태, css 클래스)"""
    if not r.approved:
        if any(t.state in ("진행", "완료") for t in r.tasks):
            return "미승인 진행", "s-bad"
        return "정의 중", "s-draft"
    if not r.tasks:
        return "확정", "s-ok"
    if not all(t.state == "완료" for t in r.tasks):
        return "구현 중", "s-run"
    if not r.tests:
        return "검증 누락", "s-bad"
    return "완료", "s-done"


def change_stage(c: Change) -> int:
    """산출물로 추정한 지금 걸린 곳 (STAGES 인덱스)."""
    if not c.approved:
        return 1                       # 사람의 승인(관문 1)을 기다림
    if c.has["contract_draft"]:
        return 2                       # 계약 확정(관문 2): 초안이 아직 옮겨지지 않음
    if c.tasks and all(t.state == "완료" for t in c.tasks):
        return 4                       # PR (관문 3)
    return 3                           # 구현


def progress(tasks: list[Task], today: dt.date) -> tuple[float, float]:
    """(계획 진척률, 실적 진척률) — 작업 수 기준."""
    if not tasks:
        return 0.0, 0.0
    planned = sum(1 for t in tasks if (_date(t.due) or dt.date.max) <= today)
    done = sum(1 for t in tasks if t.state == "완료")
    return planned / len(tasks), done / len(tasks)


def module_edges(root: Path, paths: dict) -> tuple[list[str], list[tuple[str, str, bool]]]:
    """app/modules/<m>/ 와 app/agent/ 의 import 를 읽어 (노드, (출발, 도착, 경계 위반?)) 를 만든다. 사실 뷰."""
    mods_dir = root / paths["modules"]
    pkg = paths["modules"].replace("/", ".")
    nodes: list[str] = []
    sources: dict[str, Path] = {}
    if mods_dir.exists():
        for d in sorted(p for p in mods_dir.iterdir() if p.is_dir() and not p.name.startswith(("_", "."))):
            nodes.append(d.name)
            sources[d.name] = d
    agent = root / paths["agent"]
    if agent.exists():
        nodes.insert(0, "agent")
        sources["agent"] = agent
    edges: dict[tuple[str, str], bool] = {}
    for name, d in sources.items():
        for f in d.rglob("*.py"):
            try:
                tree = ast.parse(read(f))
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                targets = []
                if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    targets = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
                elif isinstance(node, ast.Import):
                    targets = [a.name for a in node.names]
                for t in targets:
                    if not t.startswith(pkg + "."):
                        continue
                    parts = t[len(pkg) + 1:].split(".")
                    other = parts[0]
                    if other == name or other not in sources:
                        continue
                    # 모듈끼리는 import 하지 않는다 (4장 A1). agent 는 다른 모듈의 api 로만 부른다.
                    bad = name != "agent" or (len(parts) > 1 and parts[1] != "api")
                    key = (name, other)
                    edges[key] = edges.get(key, False) or bad
    return nodes, [(a, b, bad) for (a, b), bad in sorted(edges.items())]


# ── HTML ─────────────────────────────────────────────────────────────

E = html.escape


def mermaid(src: str, cls: str = "") -> str:
    return f'<div class="diagram {cls}"><pre class="mermaid">{E(src.strip())}</pre></div>'


def table_html(rows: list[list[str]], cls: str = "") -> str:
    if not rows:
        return '<p class="muted">없음</p>'
    head, *body = rows
    out = [f'<table class="{cls}"><thead><tr>' + "".join(f"<th>{E(h)}</th>" for h in head) + "</tr></thead><tbody>"]
    for r in body:
        out.append("<tr>" + "".join(f"<td>{E(c)}</td>" for c in r) + "</tr>")
    out.append("</tbody></table>")
    return "".join(out)


def bar(label: str, planned: float, actual: float) -> str:
    late = actual + 1e-9 < planned
    return (f'<div class="bar"><div class="bar-label">{E(label)}</div>'
            f'<div class="track"><div class="fill plan" data-w="{planned * 100:.0f}"></div>'
            f'<div class="fill act {"late" if late else ""}" data-w="{actual * 100:.0f}"></div></div>'
            f'<div class="bar-num">실적 {actual * 100:.0f}% / 계획 {planned * 100:.0f}%</div></div>')


def gantt(m: Model) -> str:
    rows = ["gantt", "    dateFormat YYYY-MM-DD", "    axisFormat %m-%d", "    tickInterval 1day",
            "    todayMarker stroke-width:2px,stroke:#c2410c"]
    n = 0
    for c in m.changes:
        valid = [t for t in c.tasks if _date(t.start) and _date(t.due)]
        if not valid:
            continue
        rows.append(f"    section {re.sub(r'[:#;]', ' ', c.cid)}")
        for t in valid:
            n += 1
            tags = []
            if t.state == "완료":
                tags.append("done")
            elif t.state == "진행":
                tags.append("active")
            if t.state != "완료" and (_date(t.due) or dt.date.max) < m.today:
                tags.append("crit")
            name = re.sub(r"[:#;]", " ", t.name)
            end = (_date(t.due) + dt.timedelta(days=1)).isoformat()  # gantt 의 끝 날짜는 포함하지 않으므로 하루 더함
            rows.append(f"    {name} :{', '.join(tags + [f't{n}'])}, {t.start}, {end}")
    return "\n".join(rows) if n else ""


def stage_track(c: Change) -> str:
    cur = change_stage(c)
    pills = []
    for i, s in enumerate(STAGES):
        cls = "done" if i < cur else ("now" if i == cur else "")
        if i == 2 and not c.has["contract_draft"]:
            cls = "skip"               # 계약이 바뀌지 않는 변경
        pills.append(f'<span class="pill {cls}">{E(s)}</span>')
    return f'<div class="track-row"><div class="cid">{E(c.cid)}<small>{E(c.title)}</small></div><div class="pills">{"".join(pills)}</div></div>'


def render(m: Model, mermaid_src: str, out_path: Path, snapshot: bool = False) -> str:
    root, p = m.root, m.paths
    name = m.cfg.get("hold", {}).get("name") or root.name

    def src(rel: str, label: str | None = None) -> str:
        """원본 파일 링크 (대시보드는 원본을 대신하지 않는다)."""
        href = urllib.parse.quote(os.path.relpath(root / rel, out_path.parent).replace(os.sep, "/"))
        return f'<a class="src" href="{E(href)}" title="원본">{E(label or rel)}</a>'
    ver = m.cfg.get("hold", {}).get("version", "?")
    profile = m.cfg.get("hold", {}).get("profile", "lite")

    # 결정 대기
    pending = [i for i in m.issues if i.kind == "결정 필요" and i.state != "닫힘"]
    waiting = [c for c in m.changes if c.has["spec"] and not c.approved]
    wait_items = "".join(
        f'<li><b>변경 승인 대기</b> {E(c.cid)} {E(c.title)} <span class="muted">· {src(p["changes"] + "/" + c.cid + "/spec.md", "spec")}'
        f' · <code>python scripts/approve.py {E(p["changes"])}/{E(c.cid)}</code></span></li>' for c in waiting)
    if pending or waiting:
        items = "".join(
            f'<li><b>{E(i.iid)}</b> {E(i.title)} <span class="muted">· 담당 {E(i.owner or "-")} · 열림 {E(i.opened or "-")}'
            f' · {src(i.path)}</span>{f"<pre>{E(i.options)}</pre>" if i.options else ""}</li>' for i in pending)
        decide = f'<section class="decide"><h2>사람의 결정 대기 ({len(pending) + len(waiting)})</h2><ul>{wait_items}{items}</ul></section>'
    else:
        decide = '<section class="decide none"><h2>사람의 결정 대기 없음</h2></section>'

    # 공정 현황
    all_tasks = [t for c in m.changes for t in c.tasks]
    pl, ac = progress(all_tasks, m.today)
    counts: dict[str, int] = {}
    for r in m.reqs.values():
        counts[req_state(r)[0]] = counts.get(req_state(r)[0], 0) + 1
    open_issues = [i for i in m.issues if i.state != "닫힘"]
    cards = (f'<div class="cards"><div class="card"><b>{len(m.changes)}</b>변경</div>'
             f'<div class="card"><b>{len(m.reqs)}</b>요구사항<small>{E(" · ".join(f"{k} {v}" for k, v in counts.items()))}</small></div>'
             f'<div class="card"><b>{ac * 100:.0f}%</b>실적 진척<small>계획 {pl * 100:.0f}%</small></div>'
             f'<div class="card {"warn" if open_issues else ""}"><b>{len(open_issues)}</b>열린 이슈</div></div>')
    bars = bar("전체", pl, ac) + "".join(bar(c.cid, *progress(c.tasks, m.today)) for c in m.changes if c.tasks)
    tracks = "".join(stage_track(c) for c in m.changes) or '<p class="muted">변경 없음</p>'
    approved_mocks = {mk.path for mk in m.mockups if mk.approved}
    rq_rows = []
    for r in m.reqs.values():
        st, cls = req_state(r)
        rq_rows.append(
            f'<tr><td><b>{E(r.rid)}</b></td><td>{E(r.text)}</td><td>{src(p["changes"] + "/" + r.change + "/spec.md", r.change)}</td>'
            f'<td>{"승인(기록)" if r.approved else "미승인"}</td>'
            f'<td>{E(", ".join(f"{t.name}({t.state})" for t in r.tasks) or "-")}</td>'
            f'<td>{E(", ".join(Path(x).name for x in r.tests) or "-")}</td>'
            f'<td>{E(", ".join(Path(x).name + ("" if x in approved_mocks else " (미승인)") for x in r.mockups) or "-")}</td>'
            f'<td>{E(", ".join(r.issues) or "-")}</td><td><span class="st {cls}">{st}</span></td></tr>')
    rq_table = ('<table><thead><tr><th>ID</th><th>요구사항</th><th>변경</th><th>spec</th><th>계획 작업</th>'
                '<th>테스트</th><th>목업</th><th>열린 이슈</th><th>상태</th></tr></thead><tbody>'
                + "".join(rq_rows) + "</tbody></table>") if rq_rows else '<p class="muted">spec.md 에 RQ-ID 가 없습니다</p>'
    g = gantt(m)
    task_rows = [["변경", "작업", "모듈", "요구사항", "예정 시작", "예정 완료", "실제 완료", "상태"]] + [
        [t.change, t.name, t.module, ", ".join(t.rqs), t.start, t.due, t.done, t.state] for t in all_tasks]
    issue_rows = [["ID", "제목", "유형", "상태", "담당", "열림", "닫힘", "관련"]] + [
        [i.iid, i.title, i.kind, i.state, i.owner, i.opened, i.closed, ", ".join(i.related)] for i in m.issues]
    problems = "".join(f"<li class='err'>{E(e)}</li>" for e in m.errors) + "".join(f"<li>{E(w)}</li>" for w in m.warnings)
    ck_rows = "".join(
        f'<tr><td><b>{E(c["rule"])}</b></td><td>{E(c["text"])}</td><td class="num">{c["hooks"]}</td>'
        f'<td class="num {"warn" if isinstance(c["now"], int) and c["now"] else ""}">{c["now"]}</td><td class="num">{c["friction"]}</td><td>{E(c["note"])}</td></tr>'
        for c in m.checklist)
    fr_items = "".join(f"<li>{E(d)} · <b>{E(r)}</b> · {E(t)}</li>" for d, r, t in m.friction[-10:])
    pf = " · ".join(f"{h} {n}" for h, n in m.principle_friction.items() if n)
    lm = m.log_meta or {}
    meta_line = (f'<p class="muted">훅 기록 {lm.get("entries", 0)}건'
                 + (f' ({E(lm.get("first", ""))} ~ {E(lm.get("last", ""))})' if lm.get("entries") else "")
                 + f' · 출처 {E(p["hook_log"])} (Git 밖, 이 작업 폴더의 기록만) · "—" 는 근거 장치가 없는 칸'
                 + (f' · 원칙별 마찰: {E(pf)}' if pf else "") + "</p>")
    checklist = ('<h2>방법론 점검표 <small>자동 — 훅 기록·검사 결과·마찰 기록에서. 프로젝트가 끝나면 이 표로 방법론을 개정합니다 (8장)</small></h2>'
                 '<table><thead><tr><th>규칙</th><th>내용</th><th>훅 작동</th><th>지금 위반·경고</th><th>마찰</th><th>관련 수치</th></tr></thead>'
                 f'<tbody>{ck_rows}</tbody></table>' + meta_line
                 + (f'<h3>최근 마찰 기록 <small>{E(p["friction"])}</small></h3><ul>{fr_items}</ul>' if fr_items else ""))
    tab1 = (cards + "<h2>변경 현황 <small>산출물로 추정 · 사람의 관문 셋</small></h2>" + tracks
            + "<h2>계획 대비 진행</h2>" + bars
            + "<h2>요구사항 추적표</h2>" + rq_table
            + "<h2>세부 공정표</h2>" + (mermaid(g, "gantt") if g else "") + table_html(task_rows if all_tasks else [])
            + "<h2>이슈 관리표</h2>" + table_html(issue_rows if m.issues else [])
            + checklist
            + (f"<h2>추적 점검</h2><ul class='problems'>{problems}</ul>" if problems else ""))

    # 아키텍처
    ctx = MERMAID_BLOCK.findall(read(root / p["context_view"]))
    nodes, edges = module_edges(root, p)
    dep = ""
    if nodes:
        lines = ["flowchart LR"] + [f'    {n}["{n}"]' for n in nodes]
        for i, (a, b, bad) in enumerate(edges):
            lines.append(f"    {a} -->{'|경계 위반|' if bad else ''} {b}")
        bad_idx = [str(i) for i, e in enumerate(edges) if e[2]]
        if bad_idx:
            lines.append(f"    linkStyle {','.join(bad_idx)} stroke:#dc2626,stroke-width:2px")
        dep = mermaid("\n".join(lines))
    contracts = MERMAID_BLOCK.findall(read(root / p["generated_views"] / "contracts.md"))
    flows = []
    for c in m.changes:
        for s in c.sequences:
            flows.append(f'<h3>{E(c.cid)} <button class="play">▶ 단계별 재생</button><button class="reset">전체 보기</button></h3>'
                         + mermaid(s, "seq"))
    mm_tables = md_tables(read(root / p["module_map"]))
    sh_tables = md_tables(read(root / p["stakeholders"]))
    adr_rows = [["ADR", "제목", "승인"]] + [[Path(rel).stem, title, how] for rel, title, how in m.adrs]
    tab2 = ("<h2>시스템 컨텍스트 <small>의도 뷰</small></h2>" + ("".join(mermaid(b) for b in ctx) or '<p class="muted">없음</p>')
            + "<h2>모듈 지도</h2>" + "".join(table_html(t) for t in mm_tables)
            + "<h2>모듈 의존 <small>사실 뷰 · import 에서 생성</small></h2>" + (dep or '<p class="muted">모듈 없음</p>')
            + "<h2>계약 클래스 <small>사실 뷰</small></h2>" + ("".join(mermaid(b) for b in contracts) or '<p class="muted">없음 — python scripts/gen_views.py</p>')
            + "<h2>핵심 흐름 <small>spec 시퀀스 뷰</small></h2>" + ("".join(flows) or '<p class="muted">없음</p>')
            + "<h2>이해관계자</h2>" + "".join(table_html(t) for t in sh_tables)
            + "<h2>결정 기록 (ADR)</h2>" + table_html(adr_rows if len(adr_rows) > 1 else []))

    # 목업
    mocks = []
    for mk in m.mockups:
        href = urllib.parse.quote(os.path.relpath(root / mk.path, out_path.parent).replace(os.sep, "/"))
        state = mk.state
        # 보존본은 그 시점의 목업을 내장한다 (뒤에 목업이 바뀌어도 보존본은 그대로)
        frame = (f'<iframe srcdoc="{E(read(root / mk.path))}" sandbox="allow-scripts"></iframe>' if snapshot
                 else f'<iframe src="{E(href)}" sandbox="allow-scripts" loading="lazy"></iframe>')
        mocks.append(f'<div class="mock"><h3>{E(mk.title)} <small>{E(mk.path)} · 상태 {E(state)} · '
                     f'{E(", ".join(mk.rqs) or "요구사항 없음")}</small> <a href="{E(href)}" target="_blank">새 창</a></h3>'
                     + frame + '</div>')
    tab3 = "".join(mocks) or f'<p class="muted">{E(p["mockups"])}/ 에 목업이 없습니다. UI 가 있는 변경은 spec 승인 전에 목업을 만들어 spec 에 링크합니다.</p>'

    gen = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    return TEMPLATE.format(
        name=E(str(name)), ver=E(str(ver)), profile=E(str(profile)), gen=E(gen), today=E(m.today.isoformat()),
        decide=decide, tab1=tab1, tab2=tab2, tab3=tab3, mermaid_src=E(mermaid_src),
        nerr=len(m.errors), snap=E(" · 보존본" if snapshot else ""),
        data=json.dumps({"errors": m.errors, "warnings": m.warnings, "inputs": m.inputs, "snapshot": snapshot},
                        ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026"))


TEMPLATE = """<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>HOLD 대시보드 — {name}</title>
<!-- 생성된 파일입니다. 손으로 고치지 마세요. 다시 만들기: python scripts/gen_dashboard.py -->
<style>
:root {{ --ink:#1f2937; --muted:#6b7280; --line:#e5e7eb; --bg:#fafaf9; --card:#fff; --acc:#0f766e; --warn:#b45309; --bad:#dc2626; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; font:14px/1.55 system-ui,-apple-system,"Segoe UI","Malgun Gothic",sans-serif; color:var(--ink); background:var(--bg); }}
header {{ padding:18px 28px 0; background:#fff; border-bottom:1px solid var(--line); }}
header h1 {{ margin:0; font-size:20px; }} header .meta {{ color:var(--muted); font-size:12px; margin:4px 0 12px; }}
nav button {{ border:0; background:none; padding:10px 16px; font-size:14px; cursor:pointer; color:var(--muted); border-bottom:3px solid transparent; }}
nav button.on {{ color:var(--ink); border-bottom-color:var(--acc); font-weight:600; }}
main {{ padding:20px 28px 60px; max-width:1280px; }}
h2 {{ font-size:16px; margin:28px 0 10px; }} h2 small, h3 small {{ color:var(--muted); font-weight:400; font-size:12px; }}
h3 {{ font-size:14px; margin:18px 0 6px; }}
.muted {{ color:var(--muted); }}
table {{ border-collapse:collapse; width:100%; background:var(--card); font-size:13px; }}
th,td {{ border:1px solid var(--line); padding:6px 8px; text-align:left; vertical-align:top; }}
th {{ background:#f3f4f6; font-weight:600; }}
.cards {{ display:flex; gap:12px; flex-wrap:wrap; }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:8px; padding:12px 16px; min-width:150px; }}
.card b {{ display:block; font-size:24px; }} .card small {{ display:block; color:var(--muted); }}
.card.warn b {{ color:var(--warn); }}
.decide {{ background:#fff7ed; border:1px solid #fdba74; border-radius:8px; padding:4px 16px 8px; margin-bottom:8px; }}
.decide.none {{ background:#f0fdf4; border-color:#86efac; }} .decide h2 {{ margin:10px 0; }}
.decide pre {{ white-space:pre-wrap; background:#fff; border:1px solid var(--line); padding:6px 8px; margin:6px 0; font-size:12px; }}
.bar {{ display:grid; grid-template-columns:200px 1fr 170px; gap:10px; align-items:center; margin:6px 0; }}
.track {{ position:relative; height:16px; background:#eef2f1; border-radius:8px; overflow:hidden; }}
.fill {{ position:absolute; left:0; top:0; height:100%; width:0; transition:width 1.2s cubic-bezier(.2,.8,.2,1); }}
.fill.plan {{ background:repeating-linear-gradient(45deg,#cbd5e1 0 6px,#e2e8f0 6px 12px); }}
.fill.act {{ background:var(--acc); height:60%; top:20%; border-radius:6px; }} .fill.act.late {{ background:var(--warn); }}
.bar-num {{ font-size:12px; color:var(--muted); }}
.track-row {{ display:grid; grid-template-columns:200px 1fr; gap:10px; align-items:center; margin:6px 0; }}
.cid small {{ display:block; color:var(--muted); font-size:11px; }}
.pills {{ display:flex; gap:4px; flex-wrap:wrap; }}
.pill {{ font-size:11px; padding:3px 8px; border-radius:10px; background:#f3f4f6; color:var(--muted); }}
.pill.done {{ background:#ccfbf1; color:#115e59; }}
.pill.skip {{ text-decoration:line-through; opacity:.5; }}
td.num {{ text-align:right; }} td.num.warn {{ color:var(--bad); font-weight:600; }}
.pill.now {{ background:var(--acc); color:#fff; animation:pulse 1.8s ease-in-out infinite; }}
@keyframes pulse {{ 0%,100% {{ box-shadow:0 0 0 0 rgba(15,118,110,.45); }} 50% {{ box-shadow:0 0 0 6px rgba(15,118,110,0); }} }}
.st {{ font-size:12px; padding:2px 8px; border-radius:10px; white-space:nowrap; }}
.s-draft {{ background:#f3f4f6; }} .s-ok {{ background:#e0f2fe; }} .s-run {{ background:#fef3c7; }}
.s-bad {{ background:#fee2e2; color:var(--bad); }} .s-done {{ background:#ccfbf1; color:#115e59; }}
.diagram {{ background:#fff; border:1px solid var(--line); border-radius:8px; padding:10px; margin:6px 0 12px; overflow:auto; }}
a.src {{ color:inherit; text-decoration:underline dotted; }}
.problems li {{ color:var(--warn); }} .problems li.err {{ color:var(--bad); }}
button.play, button.reset {{ font-size:12px; margin-left:8px; border:1px solid var(--line); background:#fff; border-radius:6px; padding:2px 8px; cursor:pointer; }}
.seq .step-hide {{ opacity:.12; transition:opacity .35s; }} .seq .step-now {{ font-weight:700; fill:var(--acc) !important; }}
.mock iframe {{ width:100%; height:520px; border:1px solid var(--line); border-radius:8px; background:#fff; }}
section.tab {{ display:block; }} section.tab.off {{ display:none; }}
</style></head>
<body>
<header><h1>HOLD 대시보드 — {name}</h1>
<div class="meta">HOLD v{ver} · 프로필 {profile} · 기준일 {today} · 생성 {gen} · 추적 오류 {nerr}건{snap} · 산출물에서 생성 (손으로 고치지 않음)</div>
<nav><button data-tab="t1" class="on">공정 현황</button><button data-tab="t2">아키텍처</button><button data-tab="t3">제품 목업</button></nav></header>
<main>
{decide}
<section class="tab" id="t1">{tab1}</section>
<section class="tab" id="t2">{tab2}</section>
<section class="tab" id="t3">{tab3}</section>
</main>
<script type="application/json" id="hold-data">{data}</script>
<script type="module">
const tabs = [...document.querySelectorAll('nav button')];
function show(id) {{
  tabs.forEach(b => b.classList.toggle('on', b.dataset.tab === id));
  document.querySelectorAll('section.tab').forEach(s => s.classList.toggle('off', s.id !== id));
}}
tabs.forEach(b => b.addEventListener('click', () => show(b.dataset.tab)));
requestAnimationFrame(() => document.querySelectorAll('.fill').forEach(f => f.style.width = f.dataset.w + '%'));
try {{
  const {{ default: mermaid }} = await import('{mermaid_src}');
  mermaid.initialize({{ startOnLoad: false, securityLevel: 'strict', theme: 'neutral' }});
  await mermaid.run({{ querySelector: 'pre.mermaid' }});
}} catch (e) {{
  document.querySelectorAll('pre.mermaid').forEach(p => p.title = '다이어그램을 그리지 못했습니다 (mermaid 를 불러오지 못함): ' + e);
}}
document.querySelectorAll('h3 > button.play').forEach(btn => {{
  const box = btn.parentElement.nextElementSibling;
  const reset = btn.nextElementSibling;
  let timer = null;
  const steps = () => {{
    const svg = box.querySelector('svg'); if (!svg) return [];
    const texts = [...svg.querySelectorAll('.messageText')];
    const lines = [...svg.querySelectorAll('[class*="messageLine"]')];
    return texts.map((t, i) => [t, lines[i]].filter(Boolean));
  }};
  const all = (cls, on) => steps().flat().forEach(el => el.classList.toggle(cls, on));
  btn.addEventListener('click', () => {{
    clearInterval(timer); const s = steps(); if (!s.length) return;
    all('step-hide', true); all('step-now', false);
    let i = 0;
    timer = setInterval(() => {{
      if (i > 0) s[i - 1].forEach(el => el.classList.remove('step-now'));
      if (i >= s.length) {{ clearInterval(timer); return; }}
      s[i].forEach(el => {{ el.classList.remove('step-hide'); el.classList.add('step-now'); }});
      i++;
    }}, 900);
  }});
  reset.addEventListener('click', () => {{ clearInterval(timer); all('step-hide', false); all('step-now', false); }});
}});
show('t1');
</script>
</body></html>
"""


def build(root: Path, out: Path | None = None, today: dt.date | None = None, mermaid_src: str | None = None,
          snapshot: bool = False) -> tuple[Path, Model]:
    m = collect(root, today)
    try:   # 점검표의 "지금 위반"은 산출물 검사 전체(check_views)로 센다
        check_views = load_kit("check_views")
        build_checklist(m, [f for f in check_views.run(root).failures])
    except Exception:  # noqa: BLE001 — check_views 가 없거나 실패하면 추적 검사 결과로
        pass
    out = out or (root / m.paths["dashboard"])
    src = mermaid_src or m.cfg.get("dashboard", {}).get("mermaid_src") or MERMAID_SRC
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(m, src, out, snapshot), encoding="utf-8")
    return out, m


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


def write_failure(root: Path, message: str) -> None:
    """생성이 실패하면 낡은 그림을 남기지 않고 실패 안내로 바꾼다."""
    try:
        rel = {**DEFAULT_PATHS, **load_config(root).get("paths", {})}["dashboard"]
    except ConfigError:
        rel = DEFAULT_PATHS["dashboard"]
    out = root / rel
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text('<!DOCTYPE html><html lang="ko"><meta charset="utf-8"><title>HOLD 대시보드 — 생성 실패</title>'
                   '<body style="font-family:system-ui;padding:32px"><h1>대시보드를 만들지 못했습니다</h1>'
                   f'<p>{html.escape(message)}</p><p>이전 그림은 현재 상태가 아니므로 지웠습니다. '
                   'python scripts/gen_dashboard.py 로 다시 만드세요.</p></body></html>', encoding="utf-8")


def validate(root: Path) -> tuple[list[str], list[str]]:
    """check_views.py 가 부르는 추적·승인 정합성 검사 (R2·R4). (오류, 경고)"""
    try:
        m = collect(root)
    except ConfigError as e:
        return [f"hold.toml: {e}"], []
    return m.errors, m.warnings


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="HOLD 비주얼 도구(대시보드) 생성")
    ap.add_argument("--root", type=Path, default=Path(os.environ.get("CLAUDE_PROJECT_DIR") or "."))
    ap.add_argument("--out", type=Path, help="출력 HTML (기본 hold.toml [paths].dashboard)")
    ap.add_argument("--today", help="기준일 YYYY-MM-DD (기본 오늘)")
    ap.add_argument("--mermaid-src", help="mermaid ESM 주소 또는 로컬 경로 (폐쇄망)")
    ap.add_argument("--check", action="store_true", help="추적 정합성만 검사")
    ap.add_argument("--snapshot", metavar="이름", help="docs/hold/snapshots/<날짜>-<이름>.html 로 보존본을 쓴다")
    args = ap.parse_args(argv)
    root = args.root.resolve()
    today = dt.date.fromisoformat(args.today) if args.today else None
    try:
        load_config(root)
    except ConfigError as e:
        print(f"FAIL {e}")
        return 1
    if args.check:
        m = collect(root, today)
        for w in m.warnings:
            print("WARN " + w, file=sys.stderr)
        for e in m.errors:
            print("FAIL " + e)
        if not m.errors:
            print(f"OK  추적 정합성 통과 (요구사항 {len(m.reqs)}개, 작업 {sum(len(c.tasks) for c in m.changes)}개, 이슈 {len(m.issues)}개)")
        return 1 if m.errors else 0
    out = args.out
    if args.snapshot:
        name = re.sub(r"[^\w.-]+", "-", args.snapshot).strip("-") or "snapshot"
        cfg = load_config(root)
        snap_dir = root / {**DEFAULT_PATHS, **cfg.get("paths", {})}["snapshots"]
        out = snap_dir / f"{(today or dt.date.today()).strftime('%Y%m%d')}-{name}.html"
    try:
        path, m = build(root, out, today, args.mermaid_src, snapshot=bool(args.snapshot))
    except Exception as e:  # noqa: BLE001
        msg = f"{type(e).__name__}: {e}"
        if not args.snapshot:
            write_failure(root, msg)
        print(f"FAIL 대시보드를 만들지 못했습니다: {msg}")
        return 1
    for w in m.warnings:
        print("WARN " + w, file=sys.stderr)
    for e in m.errors:
        print("FAIL " + e, file=sys.stderr)
    print(f"대시보드를 만들었습니다: {path}")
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

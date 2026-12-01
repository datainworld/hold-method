"""v0.2 2차 적대적 리뷰(method-adr/v0.2-adversarial-review-2.md)가 짚은 결함의 회귀 테스트.

각 테스트 이름의 ADV2 번호가 리뷰의 결함 ID 입니다.
"""
import json
import sys

import pytest

from conftest import approve, run_hook, run_script, write

STAKE = "| SH-U01 | 사용자 | 사용자 | a | b | c | agent | x |\n"
SPEC = """# Spec: 검색

변경: {cid} · 발안: SH-U01

## 문제와 원하는 결과
검색이 안 된다.

## 요구사항
- {rq}: 검색어로 후보를 찾는다.

## 영향
- 모듈: search {adr}

| 이해관계자 | 방향 | 내용 | 알려야 하나 |
|---|---|---|---|
| SH-U01 | 시스템 → 이해관계자 | 응답 | 아니오 |

## 계약 질문
- 없음

## 그림
```mermaid
sequenceDiagram
    A->>B: 요청
```
"""
PLAN = ("# Plan\n\n## 모듈별 작업 범위\n- search\n\n## 일정\n"
        "| 작업 | 모듈 | 요구사항 | 예정 시작 | 예정 완료 | 실제 완료 | 상태 |\n|---|---|---|---|---|---|---|\n"
        "| 검색 | search | {rq} | 2026-11-01 | 2026-11-02 | | {state} |\n")
MOCK = "<!-- hold-mockup: 요구사항=RQ-001; 변경={cid} -->\n<title>화면</title><p>{body}</p>"


def base(project, cid="20261101-s", rq="RQ-001", adr=""):
    write(project, "docs/architecture/stakeholders.md", STAKE)
    write(project, "docs/architecture/views/context.md", "```mermaid\nflowchart LR\n A-->B\n```\n")
    write(project, f"changes/{cid}/spec.md", SPEC.format(cid=cid, rq=rq, adr=adr))


def collect(project):
    sys.path.insert(0, str(project / "scripts"))
    try:
        import gen_dashboard  # noqa: E402
        return gen_dashboard.collect(project)
    finally:
        sys.path.pop(0)
        sys.modules.pop("gen_dashboard", None)


def edit_hook(project, rel):
    return run_hook(project, "post_edit.py", {"tool_name": "Edit", "tool_input": {"file_path": str(project / rel)}})


def replace(project, rel, old, new):
    p = project / rel
    p.write_text(p.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")


# ── ADV2-01: 승인 뒤 변경을 편집 직후 훅이 잡는다 ────────────────────────

@pytest.mark.parametrize("target", ["spec", "mockup", "adr"])
def test_ADV2_01_승인_뒤_편집은_훅이_바로_잡는다(project, target):
    write(project, "docs/adr/0001-search.md", "# ADR 0001: 검색 모듈\n\n결정: 둔다\n")
    write(project, "docs/mockups/m.html", MOCK.format(cid="20261101-s", body="A"))
    base(project, adr="(docs/adr/0001-search.md)")
    assert approve(project, "changes/20261101-s").returncode == 0
    rel = {"spec": "changes/20261101-s/spec.md", "mockup": "docs/mockups/m.html", "adr": "docs/adr/0001-search.md"}[target]
    assert edit_hook(project, rel).returncode == 0
    replace(project, rel, {"spec": "후보를 찾는다", "mockup": "<p>A", "adr": "둔다"}[target],
            {"spec": "후보를 모두 찾는다", "mockup": "<p>B", "adr": "두지 않는다"}[target])
    res = edit_hook(project, rel)
    assert res.returncode == 2 and "[R2]" in res.stderr and "승인 뒤에 바뀌었습니다" in res.stderr, res.stderr


# ── ADV2-02: 승인 없이 진행한 작업 ─────────────────────────────────────

def test_ADV2_02_승인_없이_진행하면_오류이고_승인_대기로_보인다(project):
    base(project)
    write(project, "changes/20261101-s/plan.md", PLAN.format(rq="RQ-001", state="진행"))
    m = collect(project)
    assert any("(R2)" in e and "20261101-s" in e for e in m.errors), m.errors
    res = run_script(project, "gen_dashboard.py", "--today", "2026-11-02")
    page = (project / ".hold/dashboard/index.html").read_text(encoding="utf-8")
    assert "변경 승인 대기" in page and "미승인 진행" in page
    assert res.returncode != 0 or "(R2)" in res.stdout + res.stderr


def test_ADV2_02_예정_작업만_있으면_승인_대기일_뿐_오류는_아니다(project):
    base(project)
    write(project, "changes/20261101-s/plan.md", PLAN.format(rq="RQ-001", state="예정"))
    assert not [e for e in collect(project).errors if "(R2)" in e]


# ── ADV2-03: 새 모듈은 모듈 지도에 있어야 한다 ─────────────────────────

def test_ADV2_03_모듈_지도에_없는_모듈은_오류(project):
    base(project)
    write(project, "app/modules/dining/__init__.py", "")
    assert any("app/modules/dining" in e and "모듈 지도" in e for e in collect(project).errors)
    write(project, "docs/architecture/module-map.md", "| 모듈 | 책임 |\n|---|---|\n| `dining` | 식당 추천 |\n")
    assert not [e for e in collect(project).errors if "모듈 지도" in e]


def test_ADV2_03_모듈_지도는_보호_경로다(project):
    res = run_hook(project, "protect_paths.py",
                   {"tool_name": "Edit", "tool_input": {"file_path": str(project / "docs/architecture/module-map.md")}})
    assert res.returncode == 2


# ── ADV2-04: 넘겨받기와 초안 이동 ──────────────────────────────────────

def test_ADV2_04_공유_ADR은_더_나중의_변경_승인이_넘겨받는다(project):
    write(project, "docs/adr/0001-search.md", "# ADR 0001\n\n결정: A\n")
    base(project, adr="(docs/adr/0001-search.md)")
    base(project, cid="20261105-t", rq="RQ-002", adr="(docs/adr/0001-search.md)")
    assert approve(project, "changes/20261101-s", "--date", "2026-11-01").returncode == 0
    replace(project, "docs/adr/0001-search.md", "결정: A", "결정: B")
    assert any("20261101-s" in e for e in collect(project).errors)
    assert approve(project, "changes/20261105-t", "--date", "2026-11-05").returncode == 0
    errs = [e for e in collect(project).errors if "(R2)" in e]
    assert errs == [], errs


def test_ADV2_04_계약_초안을_옮겨_확정해도_승인은_유지된다(project):
    base(project)
    write(project, "changes/20261101-s/contract_draft.py", "class Q:\n    pass\n")
    assert approve(project, "changes/20261101-s").returncode == 0
    res = approve(project, "changes/20261101-s", "--contract", "app/contracts/search.py")
    assert res.returncode == 0, res.stderr
    assert (project / "app/contracts/search.py").exists()
    assert not (project / "changes/20261101-s/contract_draft.py").exists()
    assert not [e for e in collect(project).errors if "(R2)" in e]


def test_ADV2_04_승인_전에는_계약을_확정하지_않는다(project):
    base(project)
    write(project, "changes/20261101-s/contract_draft.py", "class Q:\n    pass\n")
    res = approve(project, "changes/20261101-s", "--contract", "app/contracts/search.py")
    assert res.returncode == 1 and "관문 1" in res.stderr


# ── ADV2-05: 결정 절 전체가 승인에 묶인다 ──────────────────────────────

@pytest.mark.parametrize("old,new", [("검색이 안 된다.", "검색이 느리다."), ("## 계약 질문\n- 없음", "## 계약 질문\n- 가격 단위는?")])
def test_ADV2_05_문제나_계약_질문이_바뀌어도_승인이_깨진다(project, old, new):
    base(project)
    assert approve(project, "changes/20261101-s").returncode == 0
    replace(project, "changes/20261101-s/spec.md", old, new)
    assert any("spec.md#" in e and "(R2)" in e for e in collect(project).errors)


def test_ADV2_05_영향과_그림은_승인_뒤에_고쳐도_된다(project):
    base(project)
    assert approve(project, "changes/20261101-s").returncode == 0
    replace(project, "changes/20261101-s/spec.md", "A->>B: 요청", "A->>B: 검색 요청")
    assert not [e for e in collect(project).errors if "(R2)" in e]


# ── ADV2-06: 목업 ──────────────────────────────────────────────────────

def test_ADV2_06_하위_폴더의_목업도_승인에_묶인다(project):
    base(project)
    write(project, "docs/mockups/search/list.html", MOCK.format(cid="20261101-s", body="A"))
    res = approve(project, "changes/20261101-s")
    assert res.returncode == 0 and "docs/mockups/search/list.html" in res.stdout


def test_ADV2_06_표식이_없거나_변경_이름이_틀리면_오류(project):
    base(project)
    write(project, "docs/mockups/a.html", "<title>표식 없음</title>")
    write(project, "docs/mockups/b.html", MOCK.format(cid="changes/20261101-s", body="A"))
    errs = collect(project).errors
    assert any("docs/mockups/a.html" in e and "표식이 없습니다" in e for e in errs)
    assert any("docs/mockups/b.html" in e and "폴더가 없습니다" in e for e in errs)


def test_ADV2_06_밑줄로_시작하는_목업_템플릿은_무시한다(project):
    base(project)
    assert not [e for e in collect(project).errors if "_template" in e]


# ── ADV2-07: approve.py 대상 처리 ──────────────────────────────────────

def test_ADV2_07_spec_경로를_주면_변경_폴더로_승인한다(project):
    base(project)
    res = approve(project, "changes/20261101-s/spec.md")
    assert res.returncode == 0 and "승인 기록: changes/20261101-s " in res.stdout


@pytest.mark.parametrize("target", ["changes/_template", "hold.toml", "docs/mockups/m.html", "changes/20261101-s/plan.md/x"])
def test_ADV2_07_승인_대상이_아니면_거부한다(project, target):
    base(project)
    write(project, "docs/mockups/m.html", MOCK.format(cid="20261101-s", body="A"))
    assert approve(project, target).returncode == 1


def test_ADV2_07_검사를_통과하지_않은_변경은_승인하지_않는다(project):
    base(project)
    replace(project, "changes/20261101-s/spec.md", "sequenceDiagram", "flowchart LR")
    res = approve(project, "changes/20261101-s")
    assert res.returncode == 1 and "검사를 통과하지 않은" in res.stderr
    assert "[[approval]]" not in (project / "docs/hold/approvals.toml").read_text(encoding="utf-8")


def test_ADV2_07_결정_승인은_이슈를_닫는다(project):
    base(project)
    write(project, "docs/issues/ISS-001-a.md", "# ISS-001: 정렬\n\n- 유형: 결정 필요\n- 상태: 열림\n- 열림: 2026-11-01\n"
          "- 닫힘:\n- 관련: RQ-001\n\n## 결정\n가격순 (사람)\n")
    assert approve(project, "docs/issues/ISS-001-a.md", "--date", "2026-11-03").returncode == 0
    text = (project / "docs/issues/ISS-001-a.md").read_text(encoding="utf-8")
    assert "- 상태: 닫힘" in text and "- 닫힘: 2026-11-03" in text
    assert not [e for e in collect(project).errors if "ISS-001" in e]


def test_ADV2_07_결정이_비면_승인하지_않는다(project):
    write(project, "docs/issues/ISS-002-b.md", "# ISS-002: x\n\n- 유형: 결정 필요\n- 상태: 열림\n- 열림: 2026-11-01\n\n## 결정\n<!-- 사람이 -->\n")
    assert approve(project, "docs/issues/ISS-002-b.md").returncode == 1


def test_ADV2_07_변경_승인은_골든_초안을_설치한다(project):
    base(project)
    write(project, "changes/20261101-s/golden_search.py", '"""RQ-001"""\ndef test_g():\n    assert True\n')
    res = approve(project, "changes/20261101-s")
    assert res.returncode == 0 and (project / "tests/golden/test_search.py").exists(), res.stdout


def test_ADV2_07_승인자를_주지_않으면_git_사용자명(project, tmp_path):
    import os
    import subprocess
    base(project)
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    subprocess.run(["git", "config", "user.name", "사람 A"], cwd=project, check=True)
    env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
    res = subprocess.run([sys.executable, str(project / "scripts/approve.py"), "changes/20261101-s", "--root", str(project)],
                         capture_output=True, text=True, env=env)
    assert res.returncode == 0 and "사람 A" in res.stdout, res.stderr


# ── ADV2-08: 점검표 집계 ───────────────────────────────────────────────

def test_ADV2_08_로그_한_줄은_규칙당_한_번만_센다(project):
    base(project)
    write(project, ".hold/logs/hooks.jsonl",
          json.dumps({"ts": "2026-11-01", "hook": "post_edit", "rules": ["R4", "R4", "R2"]}) + "\n"
          + json.dumps({"ts": "2026-11-02", "hook": "protect", "rule": "R1"}) + "\nnot json\n")
    m = collect(project)
    row = {r["rule"]: r for r in m.checklist}
    assert row["R4"]["hooks"] == 1 and row["R2"]["hooks"] == 1 and row["R1"]["hooks"] == 1
    assert m.log_meta["entries"] == 2 and m.log_meta["first"] == "2026-11-01"


def test_ADV2_08_근거_장치가_없는_칸은_0이_아니라_대시(project):
    base(project)
    row = {r["rule"]: r for r in collect(project).checklist}
    assert row["R7"]["hooks"] == "—" and row["R8"]["now"] == "—"
    assert row["R1"]["hooks"] == 0


# ── ADV2-09: 마찰 기록 읽기 ────────────────────────────────────────────

def test_ADV2_09_구분자와_날짜_변형도_읽고_못_읽은_줄을_센다(project):
    base(project)
    write(project, "docs/hold/friction.md", "# 마찰 기록\n\n"
          "- 2026-11-01 · R4 · 그림 절이 쓸모없음\n"
          "- 2026.11.2 | R2, H1 · 승인 다시 받음\n"
          "* 2026/11/03 - R14 · 옛 번호\n"
          "- 어제 R4 불편\n")
    m = collect(project)
    assert len(m.friction) == 3 and m.friction_unread == 1
    row = {r["rule"]: r for r in m.checklist}
    assert row["R4"]["friction"] == 1 and row["R2"]["friction"] == 1
    assert m.principle_friction["H1"] == 1
    assert any("W1" in f[1] for f in m.friction) or row.get("W1") is None


# ── ADV2-10: 같은 절이 둘 ──────────────────────────────────────────────

def test_ADV2_10_같은_절이_둘이면_실패(project):
    base(project)
    replace(project, "changes/20261101-s/spec.md", "## 영향", "## 요구사항\n- RQ-009: 몰래 넣은 요구사항\n\n## 영향")
    res = run_script(project, "check_views.py")
    assert res.returncode == 1 and "'## 요구사항' 절이 둘 이상" in res.stdout


def test_ADV2_09_점검표를_두_번_만들어도_마찰_줄이_겹치지_않는다(project):
    base(project)
    write(project, "docs/hold/friction.md", "- 2026-11-01 · R4 · 그림 절이 쓸모없음\n")
    m = collect(project)
    sys.path.insert(0, str(project / "scripts"))
    try:
        import gen_dashboard  # noqa: E402
        gen_dashboard.build_checklist(m, [])
    finally:
        sys.path.pop(0)
        sys.modules.pop("gen_dashboard", None)
    assert m.friction == [("2026-11-01", "R4", "그림 절이 쓸모없음")]

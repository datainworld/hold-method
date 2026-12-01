"""R4·R5·R2: 요구사항 추적, 일정 표, 비주얼 도구 생성, 변경 승인 — 위반은 걸리고 정상은 통과하는지."""
import subprocess
import sys

from conftest import KIT, approve, run_hook, run_script, write

STAKE = "| SH-U01 | 사용자 | 사용자 | a | b | c | agent | x |\n"
SPEC = """# Spec: 검색

변경: 20261101-search · 발안: SH-U01

## 문제와 원하는 결과
검색이 안 된다.

## 요구사항
- RQ-001: 검색어로 후보를 찾는다.
- RQ-002: 실패하면 실패 메시지를 돌려준다.

## 영향
| 이해관계자 | 방향 | 내용 | 알려야 하나 |
|---|---|---|---|
| SH-U01 | 시스템 → 이해관계자 | 응답 | 아니오 |

## 그림
```mermaid
sequenceDiagram
    A->>B: 요청
    B-->>A: 응답
```
"""
PLAN = """# Plan: 검색

## 모듈별 작업 범위
### search
- 완료 조건: pytest

## 일정
| 작업 | 모듈 | 요구사항 | 예정 시작 | 예정 완료 | 실제 완료 | 상태 |
|---|---|---|---|---|---|---|
| 검색 | search | RQ-001 | 2026-11-01 | 2026-11-02 | 2026-11-02 | 완료 |
| 실패 처리 | search | {rq2} | 2026-11-03 | 2026-11-04 | | {state} |
"""


def setup(project, status="approved", rq2="RQ-002", state="진행"):
    write(project, "docs/architecture/stakeholders.md", STAKE)
    write(project, "docs/architecture/views/context.md", "```mermaid\nflowchart LR\n A-->B\n```\n")
    write(project, "changes/20261101-search/spec.md", SPEC)
    write(project, "changes/20261101-search/plan.md", PLAN.format(rq2="RQ-002", state="진행"))
    if status == "approved":
        res = approve(project, "changes/20261101-search")
        assert res.returncode == 0, res.stderr
    # 승인은 검사를 통과한 변경만 받는다. 계획(plan)은 승인 대상이 아니므로 승인 뒤에 고친다.
    write(project, "changes/20261101-search/plan.md", PLAN.format(rq2=rq2, state=state))


def test_정상_추적은_통과하고_대시보드가_생성된다(project):
    setup(project)
    write(project, "tests/test_search.py", '"""검증: RQ-001"""\ndef test_a():\n    assert True\n')
    assert run_script(project, "check_views.py").returncode == 0
    res = run_script(project, "gen_dashboard.py", "--today", "2026-11-03")
    assert res.returncode == 0, res.stderr
    html = (project / ".hold/dashboard/index.html").read_text(encoding="utf-8")
    for text in ("요구사항 추적표", "세부 공정표", "이슈 관리표", "RQ-001", "gantt", "제품 목업", "사람의 결정 대기 없음",
                 "방법론 점검표", "승인(기록)"):
        assert text in html, text


def test_spec_요구사항에_RQ_ID가_없으면_실패(project):
    setup(project)
    spec = project / "changes/20261101-search/spec.md"
    spec.write_text(spec.read_text(encoding="utf-8").replace("RQ-001: ", "").replace("RQ-002: ", ""), encoding="utf-8")
    res = run_script(project, "check_views.py")
    assert res.returncode == 1 and "RQ-ID" in res.stdout


def test_중복된_RQ_ID는_실패(project):
    setup(project)
    write(project, "changes/20261102-other/spec.md", SPEC)
    res = run_script(project, "check_views.py")
    assert res.returncode == 1 and "이미 쓴 요구사항 ID" in res.stdout


def test_정의되지_않은_RQ_참조는_실패(project):
    setup(project, rq2="RQ-009")
    res = run_script(project, "check_views.py")
    assert res.returncode == 1 and "RQ-009" in res.stdout


def test_테스트의_정의되지_않은_RQ_참조도_실패(project):
    setup(project)
    write(project, "tests/test_x.py", 'def test_x():\n    """RQ-777"""\n')
    res = run_script(project, "gen_dashboard.py", "--check")
    assert res.returncode == 1 and "RQ-777" in res.stdout


def test_plan에_일정_표가_없으면_실패(project):
    setup(project)
    plan = project / "changes/20261101-search/plan.md"
    plan.write_text(plan.read_text(encoding="utf-8").split("## 일정")[0], encoding="utf-8")
    res = run_script(project, "check_views.py")
    assert res.returncode == 1 and "'## 일정'" in res.stdout


def test_일정_상태값이_틀리면_실패(project):
    setup(project, state="거의 다 함")
    res = run_script(project, "check_views.py")
    assert res.returncode == 1 and "상태" in res.stdout


def test_이슈_유형이_틀리면_실패(project):
    setup(project)
    write(project, "docs/issues/ISS-001-x.md", "# ISS-001: x\n\n- 유형: 잡담\n- 상태: 열림\n- 관련: RQ-001\n")
    res = run_script(project, "gen_dashboard.py", "--check")
    assert res.returncode == 1 and "유형" in res.stdout


def test_결정_필요_이슈는_결정_대기에_오른다(project):
    setup(project)
    write(project, "docs/issues/ISS-001-x.md",
          "# ISS-001: 정렬 기준\n\n- 유형: 결정 필요\n- 상태: 열림\n- 관련: RQ-001\n\n## 선택지\n1. 가격순\n2. 거리순\n")
    run_script(project, "gen_dashboard.py")
    html = (project / ".hold/dashboard/index.html").read_text(encoding="utf-8")
    assert "사람의 결정 대기 (1)" in html and "거리순" in html


def test_완료됐는데_테스트가_없으면_검증_누락_경고(project):
    setup(project)
    res = run_script(project, "gen_dashboard.py", "--check")
    assert res.returncode == 0
    assert "검증 누락" in res.stderr


def test_모듈끼리_import하면_경계_위반으로_그린다(project):
    setup(project)
    write(project, "app/modules/a/api.py", "from app.modules.b._internal import x\n")
    write(project, "app/modules/b/api.py", "")
    write(project, "app/agent/graph.py", "from app.modules.a import api\n")
    run_script(project, "gen_dashboard.py")
    html = (project / ".hold/dashboard/index.html").read_text(encoding="utf-8")
    assert "a --&gt;|경계 위반| b" in html
    assert "agent --&gt; a" in html


def test_산출물을_고치면_대시보드가_다시_만들어진다(project):
    setup(project)
    run_hook(project, "post_edit.py", {"tool_name": "Edit", "tool_input": {"file_path": "changes/20261101-search/plan.md"}})
    assert (project / ".hold/dashboard/index.html").exists()


def test_보존본은_snapshots_에_쓴다(project):
    setup(project)
    res = run_script(project, "gen_dashboard.py", "--snapshot", "gate2", "--today", "2026-11-03")
    assert res.returncode == 0
    assert (project / "docs/hold/snapshots/20261103-gate2.html").exists()


def test_설치하면_대시보드_도구와_양식이_들어온다(project):
    for rel in ("scripts/gen_dashboard.py", "docs/issues/_template.md", "docs/mockups/_template.html",
                ".claude/skills/hold-report/SKILL.md"):
        assert (project / rel).exists(), rel
    assert ".hold/dashboard/" in (project / ".gitignore").read_text(encoding="utf-8")


def test_방법론_점검표는_훅_기록과_마찰_기록에서_자동으로_만든다(project):
    setup(project)
    run_hook(project, "protect_paths.py", {"tool_name": "Write", "tool_input": {"file_path": "hold.toml"}})   # R1 작동
    write(project, "docs/hold/friction.md", "# 마찰 기록\n\n- 2026-11-02 · R4, H8 · 그림 절이 과했다 · 아니오 · 10분\n")
    sys.path.insert(0, str(project / "scripts"))
    try:
        import gen_dashboard  # noqa: E402
        m = gen_dashboard.collect(project)
    finally:
        sys.path.pop(0)
        sys.modules.pop("gen_dashboard", None)
    rows = {c["rule"]: c for c in m.checklist}
    assert [c["rule"] for c in m.checklist] == ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8"]
    assert rows["R1"]["hooks"] == 1 and rows["R4"]["friction"] == 1
    assert "승인 기록 1건" in rows["R2"]["note"]


def test_변경_승인_한_번에_spec이_링크한_ADR이_묶인다(project):
    setup(project, status="draft")
    write(project, "docs/adr/0001-search.md", "# ADR 0001: 검색 모듈\n")
    spec = project / "changes/20261101-search/spec.md"
    spec.write_text(spec.read_text(encoding="utf-8").replace("검색이 안 된다.", "검색이 안 된다. ADR: docs/adr/0001-search.md"),
                    encoding="utf-8")
    res = approve(project, "changes/20261101-search")
    assert res.returncode == 0 and "docs/adr/0001-search.md" in res.stdout
    html_ok = run_script(project, "gen_dashboard.py")
    assert html_ok.returncode == 0
    assert "승인 (변경 승인에 포함)" in (project / ".hold/dashboard/index.html").read_text(encoding="utf-8")

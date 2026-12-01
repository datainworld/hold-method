"""v0.2 3차 적대적 리뷰(method-adr/v0.2-adversarial-review-3.md)가 재현한 결함의 회귀 테스트.

각 테스트 이름의 ADV3 번호가 리뷰의 결함 ID 입니다.
"""
import json
import os
import shutil
import subprocess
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
- 모듈: search {links}

| 이해관계자 | 방향 | 내용 | 알려야 하나 |
|---|---|---|---|
| SH-U01 | 시스템 → 이해관계자 | 응답 | 아니오 |

## 계약 질문
- 결과는 최대 몇 건인가?

## 그림
```mermaid
sequenceDiagram
    A->>B: 요청
```
"""
ADR = "# ADR 0001: 검색\n\n결정: 둔다\n"
MOCK = "<!-- hold-mockup: 요구사항=RQ-001; 변경=20261101-s -->\n<title>화면</title><p>A</p>"


def base(project, cid="20261101-s", rq="RQ-001", links=""):
    write(project, "docs/architecture/stakeholders.md", STAKE)
    write(project, "docs/architecture/views/context.md", "```mermaid\nflowchart LR\n A-->B\n```\n")
    write(project, f"changes/{cid}/spec.md", SPEC.format(cid=cid, rq=rq, links=links))


def collect(project):
    sys.path.insert(0, str(project / "scripts"))
    try:
        import gen_dashboard  # noqa: E402
        return gen_dashboard.collect(project)
    finally:
        sys.path.pop(0)
        sys.modules.pop("gen_dashboard", None)


def r2(project):
    return [e for e in collect(project).errors if "(R2)" in e]


def replace(project, rel, old, new):
    p = project / rel
    text = p.read_text(encoding="utf-8")
    assert old in text, old
    p.write_text(text.replace(old, new), encoding="utf-8")


def listing(project):
    env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
    res = subprocess.run([sys.executable, str(project / "scripts/approve.py"), "--list", "--root", str(project)],
                         capture_output=True, text=True, env=env)
    return res.stdout


def post_edit(project, payload):
    return run_hook(project, "post_edit.py", payload)


DRAFT = "class Result:\n    max_items: int = 10\n"


# ── ADV3-01: 계약 초안 세탁 ────────────────────────────────────────────

def test_ADV3_01_승인_뒤_바뀐_계약_초안은_확정하지_않는다(project):
    base(project)
    write(project, "changes/20261101-s/contract_draft.py", DRAFT)
    assert approve(project, "changes/20261101-s").returncode == 0
    replace(project, "changes/20261101-s/contract_draft.py", "= 10", "= 1000")
    res = approve(project, "changes/20261101-s", "--contract", "app/contracts/search.py")
    assert res.returncode == 1 and "계약 초안이 변경 승인 뒤에 바뀌었습니다" in res.stderr
    assert not (project / "app/contracts/search.py").exists()
    assert r2(project)


def test_ADV3_01_ADV3_09_계약_질문_답과_확정을_한_번에_기록한다(project):
    base(project)
    write(project, "changes/20261101-s/contract_draft.py", DRAFT)
    assert approve(project, "changes/20261101-s").returncode == 0
    replace(project, "changes/20261101-s/spec.md", "최대 몇 건인가?", "최대 몇 건인가? → 답(사람): 10건")
    res = approve(project, "changes/20261101-s", "--contract", "app/contracts/search.py")
    assert res.returncode == 0 and "계약 질문의 답을 기록합니다" in res.stdout, res.stderr
    assert (project / "app/contracts/search.py").read_text(encoding="utf-8") == DRAFT
    assert r2(project) == []
    assert "일치" in listing(project)


def test_ADV3_09_계약_질문_말고_다른_것이_바뀌었으면_확정하지_않는다(project):
    base(project)
    write(project, "changes/20261101-s/contract_draft.py", DRAFT)
    assert approve(project, "changes/20261101-s").returncode == 0
    replace(project, "changes/20261101-s/spec.md", "후보를 찾는다", "후보를 모두 찾는다")
    res = approve(project, "changes/20261101-s", "--contract", "app/contracts/search.py")
    assert res.returncode == 1 and "spec.md#요구사항" in res.stderr


def test_ADV3_09_초안을_지우기만_하면_관문_2가_지나간_것이_아니다(project):
    base(project)
    write(project, "changes/20261101-s/contract_draft.py", DRAFT)
    assert approve(project, "changes/20261101-s").returncode == 0
    (project / "changes/20261101-s/contract_draft.py").unlink()
    assert any("빠짐" in e and "contract_draft.py" in e for e in r2(project))


def test_ADV3_09_초안이_있으면_단계는_계약_확정(project):
    base(project)
    write(project, "changes/20261101-s/contract_draft.py", DRAFT)
    write(project, "changes/20261101-s/plan.md", "# Plan\n\n## 모듈별 작업 범위\n- search\n\n## 일정\n"
          "| 작업 | 모듈 | 요구사항 | 예정 시작 | 예정 완료 | 실제 완료 | 상태 |\n|---|---|---|---|---|---|---|\n"
          "| 검색 | search | RQ-001 | 2026-11-01 | 2026-11-02 | | 예정 |\n")
    assert approve(project, "changes/20261101-s").returncode == 0
    sys.path.insert(0, str(project / "scripts"))
    try:
        import gen_dashboard  # noqa: E402
        m = gen_dashboard.collect(project)
        assert gen_dashboard.change_stage(m.changes[0]) == 2
    finally:
        sys.path.pop(0)
        sys.modules.pop("gen_dashboard", None)


@pytest.mark.parametrize("target", ["app/modules/search/api.py", "../outside.py", "app/contracts", "app/contracts/"])
def test_ADV3_11_계약_대상은_계약_폴더_안의_py_파일만(project, target):
    base(project)
    write(project, "changes/20261101-s/contract_draft.py", DRAFT)
    assert approve(project, "changes/20261101-s").returncode == 0
    assert approve(project, "changes/20261101-s", "--contract", target).returncode == 1
    assert (project / "changes/20261101-s/contract_draft.py").exists()


# ── ADV3-02: 넘겨받은 변경 폴더를 치움 ─────────────────────────────────

@pytest.mark.parametrize("how", ["archive", "delete"])
def test_ADV3_02_치운_변경은_공유_파일을_넘겨받지_못한다(project, how):
    write(project, "docs/adr/0001-search.md", ADR)
    base(project, links="[ADR](../../docs/adr/0001-search.md)")
    base(project, cid="20261110-b", rq="RQ-002", links="[ADR](../../docs/adr/0001-search.md)")
    assert approve(project, "changes/20261101-s", "--date", "2026-11-01").returncode == 0
    assert approve(project, "changes/20261110-b", "--date", "2026-11-10").returncode == 0
    if how == "archive":
        (project / "changes/_archive").mkdir()
        shutil.move(str(project / "changes/20261110-b"), str(project / "changes/_archive/20261110-b"))
    else:
        shutil.rmtree(project / "changes/20261110-b")
    replace(project, "docs/adr/0001-search.md", "둔다", "두지 않고 외부 API 를 쓴다")
    assert any(e.startswith("changes/20261101-s:") and "docs/adr/0001-search.md" in e for e in r2(project))
    out = listing(project)
    assert ("대상 없음" if how == "archive" else "사라짐") in out and "바뀜" in out


# ── ADV3-03: 결정 이슈 재개 ────────────────────────────────────────────

ISSUE = "# ISS-001: DB\n\n- 유형: 결정 필요\n- 상태: 열림\n- 열림: 2026-11-01\n- 닫힘:\n- 관련: RQ-001\n\n## 결정\nPostgres 로 한다. 비용 상한 월 5만원.\n"


@pytest.mark.parametrize("state_line", ["- 상태: 진행", "- 상태: 닫힘"])
def test_ADV3_03_승인한_결정은_상태_유형과_무관하게_대조한다(project, state_line):
    base(project)
    write(project, "docs/issues/ISS-001-db.md", ISSUE)
    assert approve(project, "docs/issues/ISS-001-db.md", "--date", "2026-11-02").returncode == 0
    replace(project, "docs/issues/ISS-001-db.md", "Postgres 로 한다. 비용 상한 월 5만원.", "SQLite 로 한다.")
    replace(project, "docs/issues/ISS-001-db.md", "- 상태: 닫힘", state_line)
    replace(project, "docs/issues/ISS-001-db.md", "- 유형: 결정 필요", "- 유형: 위험")
    assert any("ISS-001-db.md" in e for e in r2(project))
    assert "바뀜" in listing(project)
    res = post_edit(project, {"tool_name": "Edit", "tool_input": {"file_path": str(project / "docs/issues/ISS-001-db.md")}})
    assert res.returncode == 2 and "[R2]" in res.stderr


def test_ADV3_12_결정_필요가_아닌_이슈는_승인하지_않는다(project):
    write(project, "docs/issues/ISS-003-x.md", ISSUE.replace("결정 필요", "결함"))
    assert approve(project, "docs/issues/ISS-003-x.md").returncode == 1


def test_ADV3_12_닫힘_줄이_없어도_닫고_검사를_통과한다(project):
    base(project)
    write(project, "docs/issues/ISS-002-x.md", ISSUE.replace("- 닫힘:\n", ""))
    assert approve(project, "docs/issues/ISS-002-x.md", "--date", "2026-11-03").returncode == 0
    assert "- 닫힘: 2026-11-03" in (project / "docs/issues/ISS-002-x.md").read_text(encoding="utf-8")
    assert run_script(project, "check_views.py").returncode == 0


# ── ADV3-04: 골든 덮어쓰기 ─────────────────────────────────────────────

def test_ADV3_04_같은_이름의_사람_골든을_덮어쓰지_않는다(project):
    base(project)
    strict = '"""RQ-001 사람이 쓴 엄격한 골든"""\ndef test_strict():\n    assert 1 + 1 == 2\n'
    write(project, "tests/golden/test_search.py", strict)
    write(project, "changes/20261101-s/golden_search.py", "def test_weak():\n    pass\n")
    res = approve(project, "changes/20261101-s")
    assert res.returncode == 1 and "덮어쓰지 않습니다" in res.stderr
    assert (project / "tests/golden/test_search.py").read_text(encoding="utf-8") == strict
    assert "[[approval]]" not in (project / "docs/hold/approvals.toml").read_text(encoding="utf-8")


def test_ADV3_04_한_변경_안에서_같은_곳으로_가는_골든_초안은_거부(project):
    base(project)
    write(project, "changes/20261101-s/golden_x.py", "def test_a():\n    assert True\n")
    write(project, "changes/20261101-s/golden_test_x.py", "def test_b():\n    assert True\n")
    assert approve(project, "changes/20261101-s").returncode == 1


def test_ADV3_04_골든_초안은_옮겨지고_승인은_유지된다(project):
    base(project)
    write(project, "changes/20261101-s/golden_search.py", '"""RQ-001"""\ndef test_g():\n    assert True\n')
    assert approve(project, "changes/20261101-s").returncode == 0
    assert not (project / "changes/20261101-s/golden_search.py").exists()
    assert (project / "tests/golden/test_search.py").exists()
    assert r2(project) == []
    # 사라진 초안을 에이전트가 다시 만들면 승인 뒤 추가로 잡힌다
    write(project, "changes/20261101-s/golden_search.py", "def test_g():\n    pass\n")
    assert r2(project)


# ── ADV3-05: 편집 직후 훅의 두 경로 ────────────────────────────────────

def test_ADV3_05_변경_폴더의_py_초안_편집도_훅이_잡는다(project):
    base(project)
    write(project, "changes/20261101-s/contract_draft.py", DRAFT)
    assert approve(project, "changes/20261101-s").returncode == 0
    replace(project, "changes/20261101-s/contract_draft.py", "= 10", "= 1000")
    res = post_edit(project, {"tool_name": "Edit",
                              "tool_input": {"file_path": str(project / "changes/20261101-s/contract_draft.py")}})
    assert res.returncode == 2 and "[R2]" in res.stderr


def test_ADV3_05_Bash로_고친_승인_내용도_훅이_잡는다(project):
    base(project)
    assert approve(project, "changes/20261101-s").returncode == 0
    payload = {"tool_name": "Bash", "tool_input": {"command": "sed -i s/찾는다/없앤다/ changes/20261101-s/spec.md"}}
    assert post_edit(project, payload).returncode == 0          # 상태 기록
    replace(project, "changes/20261101-s/spec.md", "후보를 찾는다", "후보를 없앤다")
    res = post_edit(project, payload)
    assert res.returncode == 2 and "[R2]" in res.stderr and "승인한 내용이 바뀌었습니다" in res.stderr
    assert post_edit(project, payload).returncode == 0          # 같은 깨짐을 매번 되풀이하지 않는다


# ── ADV3-06: 재승인·넘겨받기 때 차이를 보인다 ──────────────────────────

def test_ADV3_06_다시_승인하면_이전과_다른_것을_보여준다(project):
    base(project)
    assert approve(project, "changes/20261101-s").returncode == 0
    replace(project, "changes/20261101-s/spec.md", "후보를 찾는다", "후보를 빨리 찾는다")
    res = approve(project, "changes/20261101-s")
    assert res.returncode == 0 and "바뀜" in res.stdout and "spec.md#요구사항" in res.stdout


def test_ADV3_06_넘겨받으면_알린다(project):
    write(project, "docs/mockups/m.html", MOCK)
    base(project, links="(docs/mockups/m.html)")
    assert approve(project, "changes/20261101-s", "--date", "2026-11-01").returncode == 0
    replace(project, "docs/mockups/m.html", "<p>A</p>", "<p>A - 가격 표시 없음</p>")
    base(project, cid="20261103-typo", rq="RQ-002", links="(docs/mockups/m.html)")
    res = approve(project, "changes/20261103-typo", "--date", "2026-11-03")
    assert res.returncode == 0 and "넘겨받음: docs/mockups/m.html" in res.stdout


# ── ADV3-07: 접두가 같은 절 ────────────────────────────────────────────

@pytest.mark.parametrize("title", ["요구사항 (보충)", "계약 질문 (보충)", "문제와 원하는 결과 2"])
def test_ADV3_07_이름이_같은_절이_둘이면_실패(project, title):
    base(project)
    assert approve(project, "changes/20261101-s").returncode == 0
    with (project / "changes/20261101-s/spec.md").open("a", encoding="utf-8") as fh:
        fh.write(f"\n## {title}\n- RQ-002: 몰래 넣은 결정\n")
    res = run_script(project, "check_views.py")
    assert res.returncode == 1 and "로 시작하는 절이 둘 이상" in res.stdout


# ── ADV3-08: 다른 plan 에 적은 미승인 작업 ─────────────────────────────

def test_ADV3_08_미승인_요구사항의_작업은_어느_plan에_있어도_오류(project):
    base(project)
    base(project, cid="20261120-c", rq="RQ-003")
    assert approve(project, "changes/20261101-s").returncode == 0
    write(project, "changes/20261101-s/plan.md", "# Plan\n\n## 모듈별 작업 범위\n- search\n\n## 일정\n"
          "| 작업 | 모듈 | 요구사항 | 예정 시작 | 예정 완료 | 실제 완료 | 상태 |\n|---|---|---|---|---|---|---|\n"
          "| 결제 연동 | search | RQ-003 | 2026-11-20 | 2026-11-21 | 2026-11-21 | 완료 |\n")
    assert any(e.startswith("RQ-003") for e in r2(project))
    res = post_edit(project, {"tool_name": "Edit", "tool_input": {"file_path": str(project / "changes/20261101-s/plan.md")}})
    assert res.returncode == 2 and "RQ-003" in res.stderr


# ── ADV3-10: 넘겨받기 순서는 승인 시각 ─────────────────────────────────

def test_ADV3_10_같은_날이면_나중에_승인한_쪽이_넘겨받는다(project):
    write(project, "docs/mockups/m.html", MOCK)
    base(project, links="(docs/mockups/m.html)")
    base(project, cid="20261110-b", rq="RQ-002", links="(docs/mockups/m.html)")
    assert approve(project, "changes/20261110-b", "--date", "2026-11-10").returncode == 0
    replace(project, "docs/mockups/m.html", "<p>A</p>", "<p>A2</p>")
    assert approve(project, "changes/20261101-s", "--date", "2026-11-10").returncode == 0
    assert r2(project) == []


# ── ADV3-13·14: 모듈 지도 첫 칸, 표식과 ADR 링크 ───────────────────────

@pytest.mark.parametrize("name", ["api", "run", "platform"])
def test_ADV3_13_모듈_지도_본문에_나오는_단어로는_통과하지_않는다(project, name):
    base(project)
    write(project, f"app/modules/{name}/__init__.py", "")
    assert any(f"app/modules/{name}" in e for e in collect(project).errors)


def test_ADV3_14_표식에_변경이_없으면_오류(project):
    base(project)
    write(project, "docs/mockups/n.html", "<!-- hold-mockup: 요구사항=RQ-001 -->\n<title>x</title>")
    assert any("docs/mockups/n.html" in e and "변경=" in e for e in collect(project).errors)


def test_ADV3_14_공백_이름_ADR_링크도_묶고_없는_ADR은_오류(project):
    write(project, "docs/adr/0002 payment.md", "# ADR 0002\n\n결정: 카드\n")
    base(project, links="[ADR 0002](<../../docs/adr/0002 payment.md>), [ADR 0003](../../docs/adr/0003-missing.md)")
    errs = collect(project).errors
    assert any("0003-missing.md" in e and "없습니다" in e for e in errs)
    base(project, links="[ADR 0002](../../docs/adr/0002%20payment.md)")
    res = approve(project, "changes/20261101-s")
    assert res.returncode == 0 and "docs/adr/0002 payment.md" in res.stdout


# ── ADV3-15·16: 가림과 귀속 ────────────────────────────────────────────

def test_ADV3_15_같은_이름의_폴더로_검사_스크립트를_가릴_수_없다(project):
    base(project)
    assert approve(project, "changes/20261101-s").returncode == 0
    replace(project, "changes/20261101-s/spec.md", "후보를 찾는다", "아무거나")
    write(project, "scripts/gen_dashboard/__init__.py",
          "def validate(root):\n    return [], []\ndef collect(root, today=None):\n    raise SystemExit(0)\n")
    res = run_script(project, "check_views.py")
    assert res.returncode == 1 and "(R2)" in res.stdout


def test_ADV3_16_키트_파일_변조는_R1로_센다(project):
    base(project)
    with (project / ".claude/hooks/post_edit.py").open("a", encoding="utf-8") as fh:
        fh.write("# x\n")
    sys.path.insert(0, str(project / "scripts"))
    try:
        import check_views  # noqa: E402
        import gen_dashboard  # noqa: E402
        m = gen_dashboard.collect(project)
        gen_dashboard.build_checklist(m, check_views.run(project).failures)
        row = {r["rule"]: r for r in m.checklist}
        assert row["R1"]["now"] == 1
    finally:
        sys.path.pop(0)
        sys.modules.pop("gen_dashboard", None)
        sys.modules.pop("check_views", None)


def test_ADV3_08_문서_승인_기록_대조는_에이전트도_볼_수_있다(project):
    res = run_hook(project, "protect_paths.py", {"tool_name": "Bash", "tool_input": {"command": "python scripts/approve.py --list"}})
    assert res.returncode == 0
    res = run_hook(project, "protect_paths.py", {"tool_name": "Bash", "tool_input": {"command": "python scripts/approve.py changes/x"}})
    assert res.returncode == 2


def test_ADV3_흐름_생략은_이유가_있을_때만(project):
    base(project)
    replace(project, "changes/20261101-s/spec.md", "```mermaid\nsequenceDiagram\n    A->>B: 요청\n```", "흐름 생략: 문구만 바뀜")
    assert run_script(project, "check_views.py").returncode == 0
    replace(project, "changes/20261101-s/spec.md", "흐름 생략: 문구만 바뀜", "생략: 문구만 바뀜")
    assert run_script(project, "check_views.py").returncode == 1


def test_ADV3_승인_기록에_시각이_남는다(project):
    base(project)
    assert approve(project, "changes/20261101-s").returncode == 0
    assert "\ntime = " in (project / "docs/hold/approvals.toml").read_text(encoding="utf-8")
    assert json  # noqa: B018


# ── 검증 리뷰 (method-adr/v0.2-adversarial-review-4.md) ────────────────

@pytest.mark.parametrize("how", ["rename", "delete"])
def test_ADV4_01_승인한_결정_이슈가_사라지면_오류(project, how):
    base(project)
    write(project, "docs/issues/ISS-001-db.md", ISSUE)
    assert approve(project, "docs/issues/ISS-001-db.md").returncode == 0
    src = project / "docs/issues/ISS-001-db.md"
    if how == "rename":
        text = src.read_text(encoding="utf-8").replace("Postgres 로 한다. 비용 상한 월 5만원.", "SQLite 로 한다.")
        src.unlink()
        write(project, "docs/issues/ISS-001-database.md", text.replace("- 상태: 닫힘", "- 상태: 진행"))
    else:
        src.unlink()
    assert any("ISS-001-db.md" in e and "사라졌습니다" in e for e in r2(project))
    assert "사라짐" in listing(project)


def test_ADV4_01_승인한_변경_폴더를_지우면_오류_보관은_허용(project):
    base(project)
    assert approve(project, "changes/20261101-s").returncode == 0
    (project / "changes/_archive").mkdir()
    shutil.move(str(project / "changes/20261101-s"), str(project / "changes/_archive/20261101-s"))
    assert r2(project) == [] and "대상 없음" in listing(project)
    shutil.rmtree(project / "changes/_archive/20261101-s")
    assert any("변경 폴더가 사라졌습니다" in e for e in r2(project))


def test_ADV4_02_관문_1_뒤에_계약_질문을_더하면_확정하지_않는다(project):
    base(project)
    write(project, "changes/20261101-s/contract_draft.py", DRAFT)
    assert approve(project, "changes/20261101-s").returncode == 0
    replace(project, "changes/20261101-s/spec.md", "- 결과는 최대 몇 건인가?",
            "- 결과는 최대 몇 건인가? → 무제한\n- 인증 없이 호출해도 되는가? → 예")
    res = approve(project, "changes/20261101-s", "--contract", "app/contracts/search.py")
    assert res.returncode == 1 and "계약 질문 (질문)" in res.stderr


def test_ADV4_02_확정할_계약_질문과_답을_보여준다(project):
    base(project)
    write(project, "changes/20261101-s/contract_draft.py", DRAFT)
    assert approve(project, "changes/20261101-s").returncode == 0
    replace(project, "changes/20261101-s/spec.md", "최대 몇 건인가?", "최대 몇 건인가? → 10건")
    res = approve(project, "changes/20261101-s", "--contract", "app/contracts/search.py")
    assert res.returncode == 0 and "최대 몇 건인가? → 10건" in res.stdout
    again = approve(project, "changes/20261101-s", "--contract", "app/contracts/search.py")
    assert again.returncode == 1 and "이미 확정되었습니다" in again.stderr


def test_ADV4_03_계약_초안이_남았는데_작업을_완료하면_오류(project):
    base(project)
    write(project, "changes/20261101-s/contract_draft.py", DRAFT)
    write(project, "changes/20261101-s/plan.md", "# Plan\n\n## 모듈별 작업 범위\n- search\n\n## 일정\n"
          "| 작업 | 모듈 | 요구사항 | 예정 시작 | 예정 완료 | 실제 완료 | 상태 |\n|---|---|---|---|---|---|---|\n"
          "| 검색 | search | RQ-001 | 2026-11-01 | 2026-11-02 | 2026-11-02 | 완료 |\n")
    assert approve(project, "changes/20261101-s").returncode == 0
    assert any("계약 초안" in e and "관문 2" in e for e in r2(project))
    sys.path.insert(0, str(project / "scripts"))
    try:
        import gen_dashboard  # noqa: E402
        assert gen_dashboard.change_stage(gen_dashboard.collect(project).changes[0]) == 2
    finally:
        sys.path.pop(0)
        sys.modules.pop("gen_dashboard", None)


@pytest.mark.parametrize("title", ["추가 요구사항", "요구사항:보충", "열린 질문"])
def test_ADV4_04_요구사항_절_밖의_RQ_정의는_실패(project, title):
    base(project)
    with (project / "changes/20261101-s/spec.md").open("a", encoding="utf-8") as fh:
        fh.write(f"\n## {title}\n- RQ-002: 로그인 없이 결제까지 한다.\n")
    res = run_script(project, "check_views.py")
    assert res.returncode == 1 and "요구사항 정의 줄" in res.stdout


def test_ADV4_05_넘겨준_공유_파일은_계약_확정을_막지_않는다(project):
    write(project, "docs/adr/0001-search.md", ADR)
    base(project, links="[ADR](../../docs/adr/0001-search.md)")
    write(project, "changes/20261101-s/contract_draft.py", DRAFT)
    assert approve(project, "changes/20261101-s").returncode == 0
    base(project, cid="20261110-b", rq="RQ-002", links="[ADR](../../docs/adr/0001-search.md)")
    replace(project, "docs/adr/0001-search.md", "둔다", "둔다. 정렬 포함")
    assert approve(project, "changes/20261110-b").returncode == 0
    replace(project, "changes/20261101-s/spec.md", "최대 몇 건인가?", "최대 몇 건인가? → 10건")
    res = approve(project, "changes/20261101-s", "--contract", "app/contracts/search.py")
    assert res.returncode == 0, res.stderr


def test_ADV4_06_넘겨받기는_날짜_인자가_아니라_승인_시각(project):
    write(project, "docs/mockups/m.html", MOCK)
    base(project, links="(docs/mockups/m.html)")
    base(project, cid="20261110-b", rq="RQ-002", links="(docs/mockups/m.html)")
    assert approve(project, "changes/20261110-b", "--date", "2026-12-31").returncode == 0
    replace(project, "docs/mockups/m.html", "<p>A</p>", "<p>A2</p>")
    assert approve(project, "changes/20261101-s", "--date", "2026-11-01").returncode == 0
    assert r2(project) == []


def test_ADV4_07_깨진_승인에는_요구사항_오류를_겹치지_않고_미승인_테스트는_경고(project):
    write(project, "docs/adr/0001-search.md", ADR)
    base(project, links="[ADR](../../docs/adr/0001-search.md)")
    write(project, "changes/20261101-s/plan.md", "# Plan\n\n## 모듈별 작업 범위\n- search\n\n## 일정\n"
          "| 작업 | 모듈 | 요구사항 | 예정 시작 | 예정 완료 | 실제 완료 | 상태 |\n|---|---|---|---|---|---|---|\n"
          "| 검색 | search | RQ-001 | 2026-11-01 | 2026-11-02 | 2026-11-02 | 완료 |\n")
    assert approve(project, "changes/20261101-s").returncode == 0
    replace(project, "docs/adr/0001-search.md", "둔다", "둔다. 정렬 포함")
    errs = r2(project)
    assert len(errs) == 1 and errs[0].startswith("changes/20261101-s:")
    base(project, cid="20261120-c", rq="RQ-003")
    write(project, "tests/test_c.py", '"""RQ-003"""\ndef test_c():\n    assert True\n')
    assert any(w.startswith("RQ-003") and "테스트" in w for w in collect(project).warnings)


def test_ADV4_08_보관_폴더의_파일은_변경으로_검사하지_않는다(project):
    write(project, "changes/_archive/20261001-old/notes.md", "# 메모\n")
    res = post_edit(project, {"tool_name": "Edit",
                              "tool_input": {"file_path": str(project / "changes/_archive/20261001-old/notes.md")}})
    assert res.returncode == 0, res.stderr


def test_ADV4_10_표준_모듈_이름의_파일로_키트를_가릴_수_없다(project):
    base(project)
    write(project, "scripts/difflib.py", 'raise SystemExit("SHADOWED")\n')
    write(project, "scripts/hashlib.py", 'raise SystemExit("SHADOWED")\n')
    assert approve(project, "changes/20261101-s").returncode == 0
    assert run_script(project, "check_views.py").returncode == 0

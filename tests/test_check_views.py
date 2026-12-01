"""R4: 변경 문서(spec·plan)의 필수 절, 정의서 ID, 요구사항 ID, 필수 그림 — 빠뜨리면 실패하고, 갖추면 통과하는지."""
from conftest import run_hook, run_script, write

SEQ = """```mermaid
sequenceDiagram
    actor U as 여행자 (SH-U01)
    U->>C: 추천해 줘
    alt 정상
        C-->>U: 후보
    else 실패
        C-->>U: 안내
    end
```"""

SPEC_OK = f"""# Spec: 식당 추천
## 문제와 원하는 결과
식당 고르기가 오래 걸린다.
## 요구사항
- RQ-001: 식사 조건에 맞는 식당을 추천한다
## 영향
| 이해관계자 | 방향 | 내용 | 알려야 하나 |
|---|---|---|---|
| SH-U01 | 시스템 → 이해관계자 | 추천을 받음 | 아니오 |
## 그림
누구의 어떤 질문: 엔지니어 — 실패하면?
{SEQ}
"""


def test_설치_직후에는_통과한다(project):
    res = run_script(project, "check_views.py")
    assert res.returncode == 0, res.stdout


def test_정상_변경은_통과한다(project):
    write(project, "changes/20261110-dining/spec.md", SPEC_OK)
    res = run_script(project, "check_views.py")
    assert res.returncode == 0, res.stdout


def test_spec_없이_변경_폴더만_있으면_실패한다(project):
    write(project, "changes/20261110-dining/plan.md", "# Plan\n")
    res = run_script(project, "check_views.py")
    assert res.returncode == 1 and "spec.md 가 없습니다" in res.stdout and "docs/issues/" in res.stdout


def test_spec의_필수_절이_빠지면_실패한다(project):
    write(project, "changes/20261110-dining/spec.md", SPEC_OK.replace("## 문제와 원하는 결과", "## 배경"))
    res = run_script(project, "check_views.py")
    assert res.returncode == 1 and "'## 문제와 원하는 결과'" in res.stdout
    write(project, "changes/20261110-dining/spec.md", SPEC_OK.replace("SH-U01 | 시스템", "누군가 | 시스템"))
    res = run_script(project, "check_views.py")
    assert res.returncode == 1 and "'## 영향'에 이해관계자 정의서 ID" in res.stdout


def test_spec이_링크한_목업이_없으면_실패한다(project):
    write(project, "changes/20261110-dining/spec.md", SPEC_OK + "\n### 화면\n[결과](../../docs/mockups/none.html)\n")
    res = run_script(project, "check_views.py")
    assert res.returncode == 1 and "링크한 목업이 없습니다" in res.stdout


def test_spec에_시퀀스_뷰가_없으면_실패한다(project):
    write(project, "changes/20261110-dining/spec.md", SPEC_OK.replace(SEQ, "(그림은 나중에)"))
    res = run_script(project, "check_views.py")
    assert res.returncode == 1
    assert "sequenceDiagram 블록이 없습니다" in res.stdout


def test_정의서에_없는_ID는_실패한다(project):
    write(project, "changes/20261110-dining/spec.md", SPEC_OK.replace("식당 고르기가 오래 걸린다.", "식당 고르기가 오래 걸린다. SH-S09 미지의 API"))
    res = run_script(project, "check_views.py")
    assert res.returncode == 1
    assert "SH-S09 는 이해관계자 정의서에 없는 ID" in res.stdout


def test_standard는_컴포넌트_뷰가_필수이고_생략_사유로_통과한다(project):
    write(project, "changes/20261110-dining/spec.md", SPEC_OK)
    res = run_script(project, "check_views.py", "--profile", "standard")
    assert res.returncode == 1 and "컴포넌트 뷰" in res.stdout
    write(project, "changes/20261110-dining/spec.md", SPEC_OK + "\n### 컴포넌트 뷰\n생략: 모듈 구성 변화 없음\n")
    res = run_script(project, "check_views.py", "--profile", "standard")
    assert res.returncode == 0, res.stdout


def test_plan에_모듈별_작업_범위가_없으면_실패한다(project):
    write(project, "changes/20261110-dining/spec.md", SPEC_OK)
    write(project, "changes/20261110-dining/plan.md", "# Plan\n## 위험과 증명\n- 없음\n")
    res = run_script(project, "check_views.py")
    assert res.returncode == 1 and "모듈별 작업 범위" in res.stdout


def test_수정_직후_훅이_실패를_에이전트에게_돌려준다(project):
    spec = write(project, "changes/20261110-dining/spec.md", SPEC_OK.replace(SEQ, ""))
    res = run_hook(project, "post_edit.py", {"tool_name": "Write", "tool_input": {"file_path": str(spec)}})
    assert res.returncode == 2
    assert "sequenceDiagram" in res.stderr


def test_정의서가_비면_stage0에서_실패한다(project):
    write(project, "docs/architecture/stakeholders.md", "# 이해관계자 정의서\n(아직 없음)\n")
    res = run_script(project, "check_views.py")
    assert res.returncode == 1 and "SH-ID 행이 하나도 없습니다" in res.stdout

---
name: hold-spec
description: HOLD 변경 시작 — 새 기능·변경 요청을 짧게 인터뷰해 changes/<날짜-이름>/spec.md 초안을 만든다. "이런 기능을 만들고 싶다", "이거 바꿔 줘"처럼 요청이 들어오면 사용한다. 버그 수정처럼 작은 변경이면 spec 대신 이슈로 안내한다.
---
# HOLD spec 쓰기

## 1. 작은 변경인가
계약·요구사항·모듈 경계가 바뀌지 않는 수정(버그, 문구, 리팩터링)이면 spec을 만들지 않는다.
`docs/issues/ISS-<번호>-<이름>.md`(유형: 결함)를 만들고, 재현 테스트를 먼저 쓴 뒤 고친다 (R7).

## 2. 인터뷰 (한 번에 한두 개, 발안자의 말로)
- 지금 무엇을 할 수 없나? 누가 불편한가? 함께 쓰는 사람, 결과를 받는 사람, 외부 시스템은?
- 무엇이 되면 성공인가? 어떻게 확인하나? 꼭 지킬 조건은?
- 모르는 것은 지어내지 말고 `## 열린 질문`에 남긴다.

## 3. spec.md 쓰기 (양식 `changes/_template/spec.md`)
- `## 요구사항`: 줄마다 프로젝트 전체에서 유일한 ID. 마지막 번호는 `grep -rhoE "RQ-[0-9]+" changes | sort | tail -1`.
- `## 영향`: 이해관계자는 정의서(`docs/architecture/stakeholders.md`)의 SH-ID로만. 정의서에 없는 대상은 열린 질문에 "정의서 추가 제안"으로 적는다(정의서는 사람 소유).
- `## 계약 질문`: 계약이 바뀔 때만. 답하지 않는다.
- `## 그림`: 실패 경로가 있는 시퀀스. 화면이 바뀌면 `docs/mockups/<이름>.html`(첫 줄 표식 `<!-- hold-mockup: 요구사항=RQ-…; 변경=<폴더> -->`)을 만들어 링크한다.
- 다 쓰면 `python scripts/check_views.py changes/<폴더>`와 `python scripts/gen_dashboard.py`를 돌리고, 사람에게 승인을 요청한다(`hold-report`). 승인은 사람이 `approve.py`로 남긴다.

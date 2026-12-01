---
name: hold-views
description: HOLD 필수 뷰(C4·UML 다이어그램)와 비주얼 도구(대시보드·목업)를 만든다. spec.md·plan.md·이슈를 쓰거나, 시스템 컨텍스트 뷰를 만들거나, 다이어그램·목업을 고치거나, 대시보드를 갱신할 때 사용한다.
---
# HOLD 필수 뷰

## 세 가지 규칙
1. **뷰는 이해관계자의 관심사에 답한다.** 모든 다이어그램 바로 위에 `누구의 어떤 질문: <독자> — <질문>`을 한 줄 적는다.
2. **그림은 텍스트로 쓴다.** 마크다운 안의 ```mermaid 블록. 이미지 파일은 만들지 않는다.
3. **의도 뷰는 그리고, 사실 뷰는 생성한다.** 이미 있는 구조(계약 관계, 모듈 의존)는 손으로 그리지 말고 `python scripts/gen_views.py`로 만든다. `docs/architecture/views/generated/`는 손대지 않는다.

## 단계별 필수 뷰 (Lite)
| 산출물 | 뷰 | Mermaid | 필수 |
|---|---|---|---|
| `views/context.md` | 시스템 컨텍스트 (C4 L1) | `flowchart LR` + subgraph(사람, 연관 시스템) | 예 |
| `spec.md` `## 그림` | 핵심 흐름 | `sequenceDiagram` + `alt` 실패 분기 | **예** |
| `spec.md` `## 그림` | 업무 흐름 before/after | `flowchart` | 흐름이 바뀔 때 |
| `spec.md` | 컴포넌트 변경분 (C4 L2·L3) | `flowchart` 또는 `C4Component` | Standard 이상 |
| `spec.md` | 상태 전이 | `stateDiagram-v2` | 상태가 있을 때 |
| 계약 확정 | 계약 클래스 | 생성 (`gen_views.py`) | 예 |
| 사고 이슈 | 사고 재구성 | `sequenceDiagram` (cid 로그 기준) | 예 |

필수가 아닌 뷰를 넣지 않을 때는 그 자리에 `생략: 이유`를 한 줄 적는다.

## 시퀀스 뷰 작성법
- 참여자 이름에 정의서 ID를 붙인다: `actor U as 여행자 (SH-U01)`, `participant M as 지도 API (SH-S02)`
- **실패 경로를 반드시 `alt … else` 로 그린다.** 연관 시스템이 응답하지 않을 때 사용자가 무엇을 보는지가 이 그림의 핵심이다.
- 각 흐름을 고정하는 통합 테스트 이름을 `Note over`로 적는다.

## 컨텍스트 뷰 작성법
- 정의서의 행 하나 = 상자 하나. 정의서를 고치면 그림도 함께 고친다.
- 가운데 시스템, 왼쪽 사람(subgraph 사람), 오른쪽 연관 시스템(subgraph 연관 시스템).
- 선에는 무엇을 주고받는지 짧게 적는다.

## 비주얼 도구 3종 (대시보드)
단계별 뷰는 변경 하나를 설명한다. 비주얼 도구는 **프로젝트 전체**를 한 화면에 보여 준다. `python scripts/gen_dashboard.py`가 산출물에서 만들고, 손으로 고치지 않는다.

| 도구 | 원본 (여기를 고치면 그림이 바뀐다) |
|---|---|
| 공정 현황 | spec의 `## 요구사항` RQ-ID, plan의 `## 일정` 표, `docs/issues/ISS-*.md`, 테스트 docstring의 RQ-ID, 승인 기록, 훅 로그·마찰 기록(방법론 점검표) |
| 아키텍처 | 컨텍스트 뷰, 모듈 지도, `app/modules` import(사실), 계약 클래스 뷰(사실), spec 시퀀스 뷰, 정의서, ADR |
| 제품 목업 | `docs/mockups/*.html` (첫 줄 표식 `<!-- hold-mockup: 요구사항=RQ-…; 변경=… -->`) |

- 테스트가 어떤 요구사항을 검증하는지 docstring에 RQ-ID를 적는다. 그래야 추적표가 "완료"가 된다.
- 목업은 외부 스크립트·폰트 없는 한 파일 HTML로 만든다. 승인은 변경 승인(`approve.py changes/<폴더>`) 때 함께 된다.

## 다 그리면
`python scripts/check_views.py`와 `python scripts/gen_dashboard.py`를 돌리고 출력을 보고한다. mermaid-cli(`mmdc`)가 있으면 렌더링까지 검사한다.

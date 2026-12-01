# Spec: 식당 추천

변경: 20261108-dining · 발안: SH-U01 여행자 A · 프로필: lite

## 문제와 원하는 결과
여행 중 점심·저녁 식당을 고를 때, 동행자 B(SH-U02)의 식사 조건(채식)을 매번 메뉴판에서 확인하느라 시간이 걸린다.
도시와 끼니를 말하면 식사 조건을 지키는 식당 후보 3~5곳을 영업시간과 함께 받으면 성공이다.

## 요구사항
- RQ-001: 도시, 인원, 식사 조건을 받아 식당 후보를 돌려준다.
- RQ-002: 식사 조건이 제외한 재료(육수 포함)가 확인된 식당은 결과에 없다.
- RQ-003: 재료를 확인할 수 없는 식당은 "확인 필요"로 표시해 결과에 남긴다.
- RQ-004: 장소 API가 실패하면 예외 대신 실패 메시지를 돌려주고, 코디네이터는 나머지 일정으로 답을 완성한다.

## 영향
- 모듈: dining (새 모듈 — places와 바뀌는 이유가 다름, ADR: [docs/adr/0001-dining-module.md](../../docs/adr/0001-dining-module.md)), agent (도구 `suggest_dining` 추가)
- 계약: 바뀜 — 계약 확정(관문 2)에서 app/contracts/travel.py 로 확정함

| 이해관계자 | 방향 | 내용 | 알려야 하나 |
|---|---|---|---|
| SH-U02 | 이해관계자 → 시스템 | 식사 조건(채식, 육수 포함)이 필터 규칙이 됨 | 예 — 육수 규칙 확인 |
| SH-S02 | 시스템 → 이해관계자 | 식당 검색 호출이 끼니당 1~2회 늘어남 (분당 60회 제한 이내) | 아니오 |
| SH-U01 | 시스템 → 이해관계자 | 추천 응답이 약 1초 늘어남 | 아니오 |

## 계약 질문
- [x] 가격은 1인 기준인가 총액인가? → 1인 기준 가격대(1~4)
- [x] 육수 재료도 제외 대상인가? → 예
- [x] 재료 정보가 없으면? → 결과에 남기되 `needs_check = True`
- [x] 실패는 예외로 알리나? → 아니오. 빈 목록 + `notes`

## 그림

### 핵심 흐름 (실패 경로 포함)
누구의 어떤 질문: 엔지니어·동행자 B — 장소 API가 실패하거나 재료를 모르면 무엇을 보게 되나?

```mermaid
sequenceDiagram
    actor U as 여행자 A (SH-U01)
    participant C as agent 코디네이터
    participant D as dining.api
    participant M as 가상 장소 API (SH-S02)
    U->>C: "내일 점심 식당 추천해 줘"
    C->>D: recommend(DiningRequest)
    D->>M: 식당 검색 (가장자리 재시도)
    alt 정상
        M-->>D: 후보 목록 (재료 정보 일부)
        D-->>C: DiningShortlist (제외 재료 필터, 모르면 needs_check)
    else 연관 시스템 장애
        M-->>D: 오류
        D-->>C: 빈 목록 + notes "검색 실패"
    end
    C-->>U: 추천 또는 "식당 검색은 실패, 일정은 완성"
    Note over C,D: test_broth_is_excluded · test_unknown_ingredients_need_check
```

### 화면
추천 결과 화면: [docs/mockups/dining-result.html](../../docs/mockups/dining-result.html) — "확인 필요" 표시(RQ-003)와 검색 실패 안내(RQ-004)

## 열린 질문
- 육수처럼 보이지 않는 재료에 고기·생선이 든 경우도 제외하는가? → **답: 제외한다** (여행자 A, 동행자 B 확인)
- 장소 API에 재료 정보가 없으면? → **답: "확인 필요"로 표시하고 결과에 남긴다**

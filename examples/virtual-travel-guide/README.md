# 가상 예제: 여행 가이드 앱 (HOLD Lite)

HOLD v0.2를 적용한 프로젝트의 모습을 보여 주는 **가상 예제**입니다. 등장하는 사람, 식사 조건, 외부 서비스는 모두 지어낸 것입니다.

이 예제에는 프로젝트 고유의 산출물만 들어 있습니다. 키트 파일(훅, 스크립트, 스킬)은 설치해서 씁니다.

```bash
python ../../kit/scripts/hold_init.py --target .    # 이미 있는 파일은 건너뜀
python scripts/check_views.py
python scripts/gen_views.py --check
python scripts/gen_dashboard.py --today 2026-11-11   # 비주얼 도구: .hold/dashboard/index.html
```

## 보여 주는 것

| 단계 | 산출물 |
| --- | --- |
| 착수 | [이해관계자 정의서](docs/architecture/stakeholders.md), [컨텍스트 뷰](docs/architecture/views/context.md), [모듈 지도](docs/architecture/module-map.md) |
| spec (관문 1: 승인) | [spec.md](changes/20261108-dining/spec.md) — 요구사항 RQ-001~004, 영향 표, 실패 분기가 있는 시퀀스, 열린 질문 "육수도 제외인가?". 승인은 [승인 기록](docs/hold/approvals.toml) 한 건(spec·목업·ADR 묶음) |
| 계약 (관문 2) | [app/contracts/travel.py](app/contracts/travel.py) — 사람의 답("육수도 제외")이 계약이 됨, [계약 클래스 뷰](docs/architecture/views/generated/contracts.md) |
| 구현 | [plan.md](changes/20261108-dining/plan.md) — 일정 표, [dining/api.py](app/modules/dining/api.py) |
| 검증 | [골든 테스트](tests/golden/test_dining_golden.py) — docstring 의 RQ-002·RQ-003 |
| 작은 변경·결정 | [결정 필요 이슈](docs/issues/ISS-001-meal-check-rate.md), [위험 이슈](docs/issues/ISS-002-places-quota.md) |
| 비주얼 도구 | `python scripts/gen_dashboard.py` — 요구사항 추적표, 세부 공정표, 결정 대기, 방법론 점검표, [추천 결과 목업](docs/mockups/dining-result.html) |
| 마찰 기록 | [docs/hold/friction.md](docs/hold/friction.md) |

# HOLD — 사람이 쥐는 AI-Native 개발방법론

**HOLD (Human-Owned Loop Development)** 는 AI가 개발 루프를 돌리되, 사람이 소유한 선은 에이전트가 넘지 못하게 하는 개발방법론입니다.

> AI가 루프를 돌리고, 모든 산출물에는 주인이 있으며, 사람이 소유한 선은 에이전트가 넘지 못한다.

- 판: **v0.2** (2026-12, 설계 검토판 — 실증 전이므로 모든 원칙의 근거 등급은 "가설"). 판과 근거 등급은 따로 오릅니다 ([8장](method/08-revision.md)). 판마다 태그(`v0.1`, `v0.2`, …)
- 확장: 웹 프런트엔드 ([9장](method/09-web.md), [extensions/web](extensions/web/README.md)) — 코어를 고치지 않고 선택해 설치
- 기본 프로필: Lite
- 기술 맥락: Python 3.11+, LangChain·LangGraph, PostgreSQL, Claude Code (원칙과 프로세스는 도구 중립)

## 설치 — 프롬프트 한 줄

프로젝트 폴더에서 코딩 에이전트(Claude Code 등)를 열고 붙여 넣습니다.

```text
https://github.com/datainworld/hold-method/blob/main/INSTALL.md 를 읽고 그 절차대로 이 프로젝트에 HOLD 방법론을 적용해줘.
```

에이전트가 최신 판을 받아 설치하고 보호 훅을 시험합니다. 그다음 누구를 위한 시스템인지 몇 가지를 묻고, 착수 문서 초안을 써서 확인을 받습니다. 끝나면 Claude Code를 다시 시작합니다. 절차 전체와 판 올리기는 [INSTALL.md](INSTALL.md)에 있습니다. 준비물은 Git, Python 3.11 이상, 코딩 에이전트입니다.

직접 설치하려면 명령 두 줄입니다(`v0.2`는 최신 판 태그로).

```bash
git clone --depth 1 --branch v0.2 https://github.com/datainworld/hold-method.git ../hold-method
python ../hold-method/kit/scripts/hold_init.py --target .
```

## 왜 만들었나

바이브코딩이 유행하면서 "딸깍만으로 앱 개발"이라는 마케팅 용어가 난무하고 있습니다. 딸깍은 **기술부채, 의도부채, 인지부채**를 남기고, 이 부채들이 쌓여 소프트웨어 위기를 부릅니다. 세 부채의 공통 원인은 소유의 실종입니다. HOLD는 모든 산출물에 주인을 정하고, 사람이 소유한 선을 기계로 지킵니다.

그렇다고 사람이 모든 것을 쥐려 하면 사람이 **병목**이 됩니다. HOLD에서 사람은 **요구사항·아키텍처·산출물 품질** 세 영역의 결정만 쥐고, 나머지는 **비주얼 도구**(공정 현황, 아키텍처, 제품 목업 대시보드)로 이해합니다.

## 저장소 구성

| 폴더·파일 | 내용 | 라이선스 |
| --- | --- | --- |
| `method/` | 방법론 본문 0~9장과 부록 (사람용 원본) | CC BY 4.0 |
| `kit/` | `hold-kit`: 템플릿, 훅, 스크립트, 스킬 (에이전트용) | Apache-2.0 |
| `examples/` | 가상 예제 (실제 실증 기록은 두지 않음) | Apache-2.0 (코드), CC BY 4.0 (문서) |
| `extensions/` | 기술 영역별 확장 키트 (웹: [9장](method/09-web.md)), 판별 코어 매니페스트 | Apache-2.0 (코드), CC BY 4.0 (문서) |
| `method-adr/` | 방법론 자체의 결정 기록 | CC BY 4.0 |
| `friction/` | 실증 중 마찰 기록 양식과 공개용 요약 | CC BY 4.0 |
| `tests/` | 키트 자체의 테스트 | Apache-2.0 |
| `extensions/` | 실험 확장 (코어 밖, 코어 무수정을 매니페스트로 검사) | Apache-2.0 (코드), CC BY 4.0 (문서) |
| `CHANGELOG.md` | 판별 변경 내역 | CC BY 4.0 |

## 읽는 순서

0. **[`method/HOLD.md`](method/HOLD.md) — 한 장 요약. 여기부터 읽으세요.**
1. [`method/00-charter.md`](method/00-charter.md) — 헌장: 목적, 문제 인식(세 부채, 두 가지 실패), 범위
2. [`method/01-principles.md`](method/01-principles.md) — 원칙 H1~H10 (H1 사람의 역할 세 영역)
3. [`method/02-process.md`](method/02-process.md) — 착수, 작은 변경, 관문 셋
4. [`method/03-stakeholders-views.md`](method/03-stakeholders-views.md) 3.6절 — 비주얼 도구 세 종
5. [`method/06-profiles.md`](method/06-profiles.md) — 내 프로젝트에 맞는 프로필 고르기
6. [`method/05-kit.md`](method/05-kit.md) — 키트 설치와 통제 대응표
7. (웹 UI가 있으면) [`method/09-web.md`](method/09-web.md) — 웹 프런트엔드 바인딩

## 설치한 뒤 쓰는 명령

```bash
python scripts/check_views.py              # 정의서·spec·plan의 필수 절과 뷰 검사
python scripts/gen_views.py --check        # 계약에서 생성한 사실 뷰가 최신인지 검사
python scripts/gen_dashboard.py            # 비주얼 도구 → .hold/dashboard/index.html 을 브라우저로 연다
python scripts/approve.py changes/<폴더>    # 변경 승인 (관문 1). 사람이 별도 터미널에서 실행
```

변경 하나의 흐름과 사람이 멈추는 관문 셋은 [HOLD 한 장](method/HOLD.md)에 있습니다.

## 개정 방식

- **판(`v0.N`)은 설계 검토로 냅니다**: 방법론 ADR, 적대적 리뷰, 키트 테스트, 사람의 승인. 판마다 태그를 남깁니다.
- **근거 등급은 실증으로만 오릅니다.** 판이 올랐다고 효과가 검증된 것이 아닙니다.
- **동결은 프로젝트 단위입니다.** 실증 프로젝트는 `hold.toml`의 `version`과 키트 잠금(`docs/hold/kit.lock.json`)으로 판을 고정하고, 실증 중의 불편은 마찰 기록에 남깁니다.
- 작업을 막는 결함만 `v0.N.x` 패치로 고칩니다.

자세한 규칙은 [`method/08-revision.md`](method/08-revision.md)에 있습니다.

## 라이선스

- 문서(`method/`, `method-adr/`, `friction/`, 각 폴더의 `.md` 문서): [CC BY 4.0](LICENSE-docs)
- 코드(`kit/`, `examples/`의 코드, `tests/`): [Apache-2.0](LICENSE)

## 기반

- Anthropic, [The AI-Native SDLC playbook](https://claude.com/blog/the-ai-native-sdlc-playbook) (2026-08-21) — 흐름
- AI-friendly 모듈러 아키텍처 7원칙 (DeepData 내부 가이드, 5판) — 구조. 공개본에서는 [4장](method/04-architecture.md)으로 흡수
- ISO/IEC/IEEE 42010 (아키텍처 기술의 이해관계자·관심사·관점), C4 모델, UML — 이해관계자와 관점

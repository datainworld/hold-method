# CHANGELOG

판 번호 규칙: `v0.N`은 설계 검토(ADR, 적대적 리뷰, 키트 테스트, 사람의 승인)를 거친 개정판, `v0.N.x`는 작업을 막는 결함만 고친 패치입니다. 근거 등급은 판과 따로 실증으로만 오릅니다(v0.2부터, [ADR 0003](method-adr/0003-edition-evidence-split.md)). 자세한 규칙은 [method/08-revision.md](method/08-revision.md). `extensions/`의 확장은 코어 판과 따로 `<이름>-0.N`으로 적습니다.

## v0.2 — 2026-12 (설계 검토판)

**실증 전 규칙: 24개 전부** (코어 R01~R13·R19~R24, 웹 R14~R18). 그중 v0.1 이후 새로 생긴 규칙은 11개(R14~R24)입니다. 모든 근거 등급은 가설입니다. 실증 전 규칙은 "실증 회고에서 유지 판정을 받지 않은 모든 규칙"입니다(ADR 0003).

적대적 리뷰: 첫 초안에 "조건부 병합 보류"(높음 7건)가 나왔습니다. 높음 7건은 모두 해소했고, 중간·낮음도 대부분 고쳤습니다. 원문 요지와 처리는 [method-adr/v0.2-adversarial-review.md](method-adr/v0.2-adversarial-review.md)에, 재현 사례 78개는 `tests/test_review_v02.py`에 있습니다.

### 판 규칙 ([ADR 0003](method-adr/0003-edition-evidence-split.md))
- 판과 근거 등급을 분리: 판은 설계 검토로(치명·높음 리뷰 지적은 해소 필수), 근거 등급은 실증으로만
- 실증 전 규칙 수의 문턱은 Neo 결정 대기 (ADR 0003 선택지 A·B·C)
- 동결을 저장소 단위에서 프로젝트 단위로: `hold.toml [hold].version` + `docs/hold/kit.lock.json`(키트 파일 해시)을 `check_views.py`가 대조
- `hold_init.py`: `--force` 제거, 판이 다르면 설치 거부, `--upgrade`는 키트 소유 파일만 교체(사람 소유 파일 보존)
- 판을 낼 때 CHANGELOG에 실증 전 규칙 수를 적는다
- 1차 실증 대상을 "AI 여행 가이드 앱"에서 Kea(개인 AI 에이전트 앱)로 갱신
- 확장 규약을 8장 "확장" 절로 편입

### 사람의 역할과 비주얼 도구 ([ADR 0004](method-adr/0004-human-roles-visual-tools.md))
- 0장: 두 가지 실패(끌려다님, 병목)
- H1 개정: 사람은 요구사항·아키텍처·산출물 품질 세 영역에서 정의하고 확정한다. 구현 세부는 그림으로 이해한다
- H8 개정: 단계별 뷰 + 비주얼 도구 세 종(공정 현황, 아키텍처, 제품 목업). 원칙 수는 10개 그대로
- 3.6절 비주얼 도구, 2장 게이트 보고 형식과 "결정 필요" 이슈
- 키트: `gen_dashboard.py`(HTML 대시보드, 추적 검사, 보존본), `hold-report` 스킬, 이슈·목업 양식, spec 양식의 RQ-ID와 `### 화면`, plan 양식의 `## 일정` 표
  - 대시보드 구성: 요구사항 추적표, 세부 공정표(간트), 이슈 관리표, 결정 대기, 모듈 의존 사실 뷰, 시퀀스 단계별 재생
- 규칙: R19(RQ-ID 추적, 부분), R20(일정 표, 강제), R21(대시보드는 생성, 부분), R22(그림 기준 보고, 안내만), R23(UI 변경 시 목업, 안내만), R24(승인 기록, 강제 — 리뷰 반영)
- 승인 기록: `docs/hold/approvals.toml`(보호)과 `scripts/approve.py`(사람만 실행). spec 요구사항·결정 필요 이슈·목업·ADR의 확정을 내용 해시로 남기고, 승인 뒤 변경은 검사 실패
- 측정: 결정 대기 시간, 검증 누락
- 가상 예제에 RQ-ID, 일정 표, 이슈 2건, 목업 1건 추가

### 웹 바인딩 편입과 코어 훅 보강 ([ADR 0005](method-adr/0005-web-binding-merge-core-hook.md))
- 웹 확장 web-0.1 병합(PR #1, 기본 설치 승인, `--with-guard` 미승인)
- 9장 웹 프런트엔드 바인딩: 본문만 편입, 키트는 `extensions/web/`에 유지
- `protect_paths.py`: 정규식 휴리스틱 → `shlex` 기반 해석. 다음 우회를 막음:
  - git 출력 옵션
  - 글롭, 중괄호
  - 대소문자·NTFS 변형
  - 중첩 셸, 명령 치환
  - 인라인 코드
  - PowerShell
- 리뷰 반영:
  - 작업 폴더(`cwd`·`cd`) 추적, 상위 폴더 판정, 히어독, 복합문, 옵션 값 대상(`curl -o`, `tar -C`, `dd of=`)
  - 설정 오류에도 막음(fail-closed)
  - 미커밋 보호 변경이 있을 때 작업 트리 되돌리기 차단
  - Bash 실행 뒤 결과 검사(보호 파일이 바뀌면 바로 보고)
  - 훅 경로 `$CLAUDE_PROJECT_DIR`
  - 오탐 줄이기(복사는 대상만, 경로 경계 비교)
- 기본 보호 목록에 검사 스크립트, pre-commit 설정, 승인 기록, 키트 잠금, 보존본 추가
- pre-commit·CI: 계약·골든 테스트가 커밋된 적 있으면 "0개"는 실패. 서버 쪽 검사 양식(`docs/hold/templates/ci-hold-check.yml`)
- 웹 레거시 검사에서 `mockups/`, `snapshots/` 제외

### 고친 것
- 규칙 번호 오기: 마찰 양식 R12 → R13, plan 양식 R10 → R11, 2장 재현 테스트 R11 → R12

### 수치
- 코어 테스트 37 → 157개(리뷰 재현 사례 78개 포함), 확장 테스트 165개
- 코어 매니페스트 `extensions/core-v0.2.sha256` (v0.1 매니페스트는 기록으로 남김)

### 다음 판 과제
- 에이전트 그래프·ER 사실 뷰
- 모듈 의존을 커밋되는 사실 뷰로 올리기
- 인터페이스 정의서 자동 생성
- OS 샌드박스
- 웹 키트의 코어 편입 여부와 `--with-guard` 4차 재검토

## 확장 web-0.1 — 2026-11-12 (코어 v0.1 무수정, v0.2에서 9장으로 편입)

웹 프런트엔드 확장. Google Chrome의 Modern Web Guidance 1.0.0을 고정 버전으로 들이고, 정책·버전·허용 목록을 사람이 소유하게 합니다. 문서 [extensions/web/README.md](extensions/web/README.md), 결정 기록 [method-adr/0002](method-adr/0002-web-extension-mwg.md).

- 초판은 코어 파일을 고쳤다가 적대적 리뷰(16건, 병합 보류)를 받고 코어 무수정으로 다시 설계했습니다. 재설계판도 2차 리뷰(13건, 병합 보류)를 받아 검증된 사본 + 래퍼 방식으로 보강했고, 3차 리뷰(7건, 조건부 보류)를 반영했습니다. 리뷰 원문과 처리 결과는 ADR 0002에 있습니다.
- 확장 규약(제안): 코어 무수정, 별도 훅 등록, 발행 전 적대적 리뷰, 실증과 측정 분리. 코어 동결 매니페스트(`extensions/core-v0.1.sha256`)로 무수정을 검사합니다.
- 장치: `web_guard.py`(실행 전후 훅), `mwg.py`(MWG 실행 래퍼), `sync.py`(무결성 검증 고정 설치, 검증된 사본·`.mwgrc` 생성), `web_check.py`(설치·고정·사용 환경·참조 가이드 검사, 측정 집계), `web_scan.py`(레거시 검사), `install.py`(새 프로젝트·실증 중 프로젝트 공통).
- v0.2 편입 준비물(방법론 9장 초안, 변경 계획, 체크리스트): [extensions/web/v0.2-merge/](extensions/web/v0.2-merge/README.md). 코어는 고치지 않았습니다.
- **두 단계**: 기본 설치는 훅 없이 방법론 통합만(고정 버전·정책·사용 환경·참조 가이드·커밋 시점 검사), 실행 시점 훅은 `--with-guard`로 켜는 선택([HARDENING.md](extensions/web/HARDENING.md)).
- 확장 규칙 R14~R18: 강제 0, 부분 4, 안내만 1. 위협 모델은 "실수하는 협조적 에이전트"이고, 의도적 우회를 막는 마지막 방어선은 서버 쪽 CI이고, 로컬 pre-commit은 조기 경보입니다.
- 공개: 일부 우회(git `--output`, 글롭, 대소문자)는 코어 v0.1의 `protect_paths.py`에도 있습니다. 코어는 동결이라 고치지 않았고 v0.1.x 또는 v0.2 안건입니다.
- 테스트 165개(매개변수 포함). 코어 테스트 37개와 코어 파일은 그대로입니다.

## v0.1 — 2026-11 (초판, 2026-11-09 동결, 태그 `v0.1`)

### 처음 정한 것

- 이름 HOLD (Human-Owned Loop Development), 부제 "사람이 쥐는 AI-Native 개발방법론"
- 원칙 H1~H10 (모두 근거 등급 "가설")
- 8단계 프로세스: Stage 0 착수 ~ Stage 6 운영, Design과 Build 사이의 Stage 2.5 계약 게이트
- 프로필 3종: Lite(완전 정의), Standard·Regulated(추가 항목만 정의)
- 통제 대응표: Lite 규칙 13개 중 8개 강제, 2개 부분 강제, 3개 안내만
- 최소 키트: 템플릿 13종, 훅 2개(`protect_paths.py`, `post_edit.py`), 스크립트 3개(`check_views.py`, `gen_views.py`, `hold_init.py`), 스킬 3개(`hold-intent`, `hold-architecture`, `hold-views`)
- 키트 테스트 37개 (위반 탐지와 정상 통과를 함께 확인), 가상 예제 1개
- 라이선스: 문서 CC BY 4.0, 코드 Apache-2.0

### 기반에서 가져온 것과 더한 것

- AI-Native SDLC playbook: 산출물 체인, 단계별 지표, 훅 기반 게이트
- 모듈러 아키텍처 7원칙: 모듈 경계, 계약 우선, 데이터 소유, 검증 5층 (4장으로 흡수, 예제는 가상 예제로 재작성)
- 새로 더한 것: 이해관계자 정의서(사람 + 연관 시스템), 단계별 필수 뷰(의도 뷰·사실 뷰), 테일러링 프로필, 방법론 자체의 개정 루프

결정 기록: [method-adr/0001](method-adr/0001-name-structure-license.md)

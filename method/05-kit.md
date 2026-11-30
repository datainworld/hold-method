# 5장. 실천 키트 (hold-kit)

키트는 방법론을 "읽고 따르는" 문서가 아니라 "설치하면 강제되는" 파일 묶음으로 만든 것입니다(H7). 원칙과 프로세스는 도구 중립이고, 키트는 Claude Code와 Python 프로젝트에 묶인 바인딩 층입니다.

## 5.1 설치

```bash
python kit/scripts/hold_init.py --target ../my-project --profile lite     # 새 설치 (사람이 실행)
python kit/scripts/hold_init.py --target ../my-project --upgrade          # 판 올리기 (8장 절차)
```

- 이미 있는 파일은 덮어쓰지 않습니다. 사람이 고친 CLAUDE.md, 정의서, 승인 기록은 재설치·업그레이드해도 남습니다.
- 프로젝트가 고정한 판(`hold.toml`의 `version`)과 키트 판이 다르면 아무것도 쓰지 않고 멈춥니다. `--upgrade`는 사람이 판을 먼저 고친 뒤에만 키트 소유 파일(훅, 스크립트, 스킬, 양식)을 교체합니다.
- 설치할 때마다 `docs/hold/kit.lock.json`에 판과 키트 파일 해시를 남기고, `check_views.py`가 이것과 대조합니다.
- `.claude/settings.json`이 이미 있으면 `.claude/settings.hold.json`으로 따로 쓰고, 합치는 방법을 안내합니다.
- `.gitignore`에 `.env`, `.venv/`, `.hold/logs/` 등을 더합니다.
- 선택: `pip install pre-commit && pre-commit install`로 커밋 전 검사를 켭니다.

설치 후 프로젝트에 생기는 것:

| 위치 | 원본 | 역할 |
| --- | --- | --- |
| `hold.toml` | `templates/hold.toml` | 프로필, 경로, 보호 경로 목록 (사람 소유) |
| `CLAUDE.md` | `templates/CLAUDE.md` | 에이전트용 전역 규칙 |
| `.claude/settings.json` | `settings/settings.json` | 훅 등록, `.env` 읽기 차단 |
| `.claude/hooks/protect_paths.py` | `hooks/` | 보호 경로 차단 (PreToolUse) |
| `.claude/hooks/post_edit.py` | `hooks/` | 수정 직후 검사 (PostToolUse) |
| `.claude/skills/hold-intent/` 등 4개 | `skills/` | 안내 층 (`hold-report` 포함) |
| `scripts/check_views.py` | `scripts/` | 산출물·필수 뷰 검사 |
| `scripts/gen_views.py` | `scripts/` | 사실 뷰(계약 클래스) 생성·드리프트 검사 |
| `scripts/gen_dashboard.py` | `scripts/` | 비주얼 도구(대시보드) 생성, 요구사항 추적·승인 기록 검사 |
| `scripts/approve.py` | `scripts/` | 사람의 승인 기록 (사람만 실행) |
| `docs/hold/approvals.toml` | `templates/approvals.toml` | 승인 기록 (사람 소유, 보호 경로) |
| `docs/hold/kit.lock.json` | (설치 때 생성) | 고정한 판과 키트 파일 해시 (보호 경로) |
| `docs/hold/templates/ci-hold-check.yml` | `templates/ci/` | 서버 쪽 검사 양식 (GitHub Actions) |
| `docs/architecture/stakeholders.md` | `templates/` | 이해관계자 정의서 (사람 소유) |
| `docs/architecture/views/context.md` | `templates/` | 시스템 컨텍스트 뷰 |
| `docs/architecture/module-map.md` | `templates/` | 모듈 지도 |
| `changes/_template/{intent,spec,plan}.md` | `templates/change/` | 변경 단위 양식 |
| `docs/hold/templates/module-CLAUDE.md` | `templates/` | 모듈별 CLAUDE.md 양식 |
| `docs/hold/friction/_template.md` | `templates/` | 마찰 기록 양식 |
| `docs/issues/_template.md` | `templates/issue.md` | 이슈 양식 (결함·위험·결정 필요·사고) |
| `docs/mockups/_template.html` | `templates/mockup/` | 제품 목업 양식 |
| `docs/hold/measurement.csv` | `templates/` | 측정 시트 |
| `.importlinter` | `templates/importlinter.example` | 모듈 경계 규칙 견본 (모듈 이름을 고쳐 씀) |
| `.pre-commit-config.yaml` | `templates/` | 커밋 전 검사 |

## 5.2 훅이 하는 일

훅은 `python "$CLAUDE_PROJECT_DIR/.claude/hooks/…"`로 등록해, 작업 폴더가 바뀌어도 찾습니다.

**`protect_paths.py` (PreToolUse, 수정 시도 순간)**
- 파일 도구(Edit, Write, MultiEdit, NotebookEdit)의 대상이 `hold.toml`의 `[protect].paths`에 들면 종료 코드 2로 막고, "멈추고 이유와 선택지를 보고하라"는 메시지를 에이전트에게 돌려줍니다.
- Bash는 명령을 `shlex`로 해석해 검사합니다(v0.2).
  - **작업 폴더:** 훅 입력의 `cwd`와 명령 안의 `cd`·`git -C`를 따라갑니다.
  - **지우기·옮기기:** `rm`, `mv`, `git checkout -- …`, `find -delete`는 보호 경로의 상위 폴더를 가리켜도 막습니다.
  - **복사:** 대상만 봅니다.
  - **그 밖의 쓰기:** 쓰기 리다이렉션, `sed -i`, `tee`, `dd of=`, `curl -o`, `tar -C`, PowerShell 쓰기 명령, git 읽기 명령의 출력 옵션도 막습니다.
  - **코드:** 인터프리터 코드(`python -c`, 히어독, `node -e`)에 보호 경로가 보이면 막습니다.
  - **해석 범위:** 글롭·중괄호·대소문자·NTFS 변형, 복합문, 래퍼(`sudo -u`, `uv run`), 중첩 셸, 명령 치환을 따라갑니다.
  - **허용:** `pytest tests/contracts 2>&1`, `git show HEAD:hold.toml`, 보호 경로에서 읽어 복사하기처럼 읽기만 하는 명령은 통과합니다.
- 보호 경로에 커밋하지 않은 사람의 변경이 있으면 작업 트리를 되돌리는 git 명령(`reset --hard`, `stash`, `clean -f`, `checkout .`)을 막습니다.
- 사람만 실행하는 스크립트(`hold_init.py`, `approve.py`)는 막습니다.
- 설정(`hold.toml`)을 읽지 못하면 기본 보호 목록으로 판정합니다. 훅이 실패하거나 입력이 깨지면 막습니다(fail-closed).
- Bash 실행 전에 보호 경로의 스냅샷을 남깁니다. 실행 뒤 `post_edit.py`가 비교합니다(결과 검사).
- 차단은 `.hold/logs/hooks.jsonl`에 남아 측정 시트의 "보호 경로 차단" 칸이 됩니다.

**`post_edit.py` (PostToolUse, 수정 직후 · Bash 실행 직후)**
- Bash 실행 뒤: 보호 경로가 실행 전 스냅샷과 다르면 바뀐 파일 목록과 함께 "멈추고 보고하라"를 돌려줍니다. 정적 해석이 놓친 쓰기(변수로 조립한 경로, 스크립트 파일, `ruff format .` 같은 폴더 전체 포맷)를 결과로 잡습니다. 막는 것이 아니라 바로 알리는 것입니다.
- `changes/**/*.md`, 정의서, 컨텍스트 뷰를 고치면 `check_views.py`를 그 변경에 대해 돌립니다.
- `*.py`를 고치면 `lint-imports`(`.importlinter`가 있을 때)와 `pyright <파일>`(설치되어 있을 때)를 돌립니다.
- `docs/issues/*.md`, `docs/mockups/*.html`을 고치면 그 파일의 추적 정합성(유형·상태 값, RQ 참조)을 검사합니다.
- 실패하면 결과를 에이전트에게 돌려줘(종료 코드 2), 에이전트가 바로 고치게 합니다. 검사 도구가 없으면 건너뜁니다.
- 산출물(md·html)을 고친 뒤에는 대시보드를 다시 만듭니다. 생성이 실패해도 작업을 막지 않습니다.

## 5.3 스크립트

**`check_views.py`** — 프로필에 따라 검사합니다. v0.2에서 다음이 더해졌습니다.
- 요구사항 ID(spec `## 요구사항`의 `RQ-###`)와 plan의 `## 일정` 표가 필수입니다.
- 승인 기록(R24)을 대조합니다.
- 설치된 키트가 고정한 판과 같은지(`kit.lock.json`) 검사합니다.
- Stage 0: 정의서에 SH-ID 행이 있고, 컨텍스트 뷰에 Mermaid 블록이 있다.
- intent.md: `## 이해관계자` 절에 정의서 ID가 있다.
- spec.md: `## 이해관계자 영향` 절(ID 포함)과 `## 뷰` 절이 있고, `## 뷰`에 `sequenceDiagram`이 있다. Standard 이상은 컴포넌트 뷰도 필수이며, 변화가 없으면 `생략: 이유`로 통과합니다.
- plan.md: `## 모듈별 작업 범위` 절이 있다.
- 산출물에 적힌 SH-ID가 모두 정의서에 있다.
- `mmdc`(mermaid-cli)가 설치되어 있으면 모든 Mermaid 블록의 렌더링까지 검사합니다. 없으면 경고만 냅니다.

**`gen_views.py`** — `app/contracts/`의 Pydantic 모델과 Enum을 읽어 Mermaid classDiagram을 `docs/architecture/views/generated/contracts.md`에 씁니다. `--check`는 커밋된 뷰가 코드와 같은지 확인하고, 다르면 실패합니다. 계약 게이트에서 사람이 승인하는 자료가 이 그림입니다.

**`gen_dashboard.py`** — 비주얼 도구 세 종을 HTML 한 파일로 만듭니다(3.6절). `--check`는 추적·승인 정합성을 검사합니다.
- RQ-ID 중복, 정의되지 않은 참조
- 일정 표의 칸 수·날짜 범위·순서·상태
- 이슈의 유형·상태·날짜
- 문서 상태 어휘
- 승인 기록과 내용 해시

`--snapshot <이름>`은 목업을 내장한 보존본을 `docs/hold/snapshots/`에 씁니다. `check_views.py`가 같은 검사를 함께 돌립니다. 생성이 실패하면 낡은 그림 대신 실패 안내를 남깁니다.

**`approve.py`** — 사람의 확정을 `docs/hold/approvals.toml`에 내용 해시로 남깁니다(R24). 대상은 spec의 요구사항 절, 결정 필요 이슈의 결정 절, 목업, ADR입니다. 에이전트 세션(`CLAUDECODE`)에서는 거부하고, 보호 훅도 실행을 막습니다. `--list`는 기록과 현재 내용을 대조합니다.

**`hold_init.py`** — 5.1의 설치 스크립트입니다.

## 5.4 스킬 (안내 층)

| 스킬 | 언제 | 하는 일 |
| --- | --- | --- |
| `hold-intent` | 새 아이디어·요청 | 인터뷰로 intent.md 초안. 함께 쓰는 사람과 외부 시스템까지 묻고, 모르는 것은 열린 질문으로 |
| `hold-architecture` | spec 작성, 모듈·계약 설계 | 모듈 분할 네 질문, 계약 4층, "정하지 말고 질문으로", 데이터 소유, 분리 판단 |
| `hold-views` | 다이어그램·목업 작성 | 단계별 필수 뷰, "누구의 어떤 질문" 한 줄, 시퀀스의 실패 분기, 비주얼 도구의 원본, 목업 표식 |
| `hold-report` | 단계 마감, 사람의 결정이 필요할 때 | 대시보드 다시 만들기, 보고 다섯 줄 형식, "결정 필요" 이슈와 선택지, 그림으로 설명하기 |

## 5.5 통제 대응표 (Lite)

필수 규칙마다 그것을 지키게 하는 장치를 지정했습니다. v0.2의 코어 규칙 19개 중 **9개는 기계가 강제**하고, 5개는 부분 강제, 5개는 아직 안내에 머뭅니다. "커밋" 시점의 강제는 pre-commit 또는 서버 쪽 CI(양식 `docs/hold/templates/ci-hold-check.yml`)를 설치했을 때의 강도입니다. 파일 도구로 고친 산출물은 수정 직후 훅이 검사하지만, Bash로 쓴 산출물은 커밋 때 검사합니다. 안내만인 규칙은 실증에서 가장 먼저 깨질 후보이므로 마찰 기록에서 특히 지켜봅니다. 웹 UI가 있으면 9장의 R14~R18이 더해집니다. 마지막 칸은 그 규칙이 생긴 판입니다. 모든 규칙의 근거 등급은 아직 가설입니다.

| R | 규칙 | 원칙 | 안내 | 통제 장치 | 시점 | 강도 | 판 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R01 | 보호 경로는 사람만 수정 | H1 | CLAUDE.md | `protect_paths.py` (파일 도구는 정확, Bash는 정적 해석), Bash 실행 뒤 결과 검사(`post_edit.py`) | 수정 시도 순간, 실행 직후 | 부분 (Bash의 놓친 쓰기는 막지 못하고 바로 보고) | v0.1 |
| R02 | 모듈은 공개 창구로만, 모듈끼리 독립 | H6 | `hold-architecture` | `post_edit.py` → `lint-imports`, pre-commit | 수정 직후, 커밋 | 강제 (도구 설치 시) | v0.1 |
| R03 | 계약의 형태·범위를 지킨다 | H5 | 모듈 CLAUDE.md | `post_edit.py` → `pyright`, Pydantic 검증 | 수정 직후, 실행 중 | 강제 (도구 설치 시) | v0.1 |
| R04 | 계약의 의미를 지킨다 | H5 | 계약 질문 목록 | 계약 테스트 (보호), pre-commit·CI (커밋된 적 있으면 0개는 실패) | 커밋 | 강제 (pre-commit·CI 설치 시) | v0.1 |
| R05 | 산출물은 이해관계자를 정의서 ID로 적는다 | H3 | 양식, `hold-intent` | `check_views.py` (훅, pre-commit) | 수정 직후, 커밋 | 강제 | v0.1 |
| R06 | spec에 영향 표와 필수 뷰가 있다 | H3·H8 | `hold-views` | `check_views.py` (훅, pre-commit) | 수정 직후, 커밋 | 강제 | v0.1 |
| R07 | 비밀 파일은 읽지 않는다 | — | — | `permissions.deny` | 읽기 시도 순간 | 강제 | v0.1 |
| R08 | 사실 뷰가 코드와 같다 | H8 | `hold-views` | `gen_views.py --check` (pre-commit·CI) | 커밋 | 강제 (pre-commit·CI 설치 시) | v0.1 |
| R09 | 완료 보고에 도구 출력을 붙인다 | H9 | CLAUDE.md 검증 절 | 검사 명령의 종료 코드 (출력 첨부 여부는 미검사) | 완료 보고 시 | 부분 | v0.1 |
| R10 | 계약 질문은 사람이 답한다 | H1·H5 | `hold-architecture` | 보호 경로가 간접 강제 | 계약 게이트 | 부분 | v0.1 |
| R11 | 구현이 계획에서 벗어나면 plan.md를 같은 커밋에서 고친다 | H4 | CLAUDE.md | — | — | 안내만 | v0.1 |
| R12 | 고치기 전에 재현 테스트를 먼저 쓴다 | H9 | CLAUDE.md | — | — | 안내만 | v0.1 |
| R13 | 마찰은 그날 기록한다 | H10 | 마찰 양식 | — | — | 안내만 | v0.1 |
| R19 | 요구사항은 spec에서 유일한 RQ-ID로 정의하고, plan·테스트·목업·이슈는 그 ID로 참조한다 | H4·H8 | spec 양식, `hold-architecture` | `check_views.py` + `gen_dashboard.py --check` (훅, pre-commit) | 수정 직후, 커밋 | 부분 (ID 정합은 강제, 연결 누락은 경고) | v0.2 |
| R20 | plan에 일정 표가 있고 날짜·상태 값이 형식을 지킨다 | H4·H8 | plan 양식 | `check_views.py` (훅, pre-commit·CI) | 수정 직후, 커밋 | 강제 | v0.2 |
| R21 | 비주얼 도구는 산출물에서 생성하고 손으로 고치지 않는다 | H8 | `hold-views` | `gen_dashboard.py`, `post_edit.py`가 산출물 수정·Bash 실행 때마다 다시 생성, 실패하면 실패 안내로 교체 | 수정 직후 | 부분 (손으로 고쳐도 다음 생성이 덮어씀) | v0.2 |
| R22 | 단계 마감 보고와 결정 요청은 비주얼 도구를 기준으로 하고, 결정 요청은 "결정 필요" 이슈로 남긴다 | H1·H8·H9 | `hold-report`, CLAUDE.md | — (결정 대기 목록은 생성) | 단계 마감, 결정 시 | 안내만 | v0.2 |
| R23 | UI가 바뀌는 변경은 spec 승인 전에 제품 목업을 만든다 | H1·H8 | spec 양식 `### 화면`, `hold-report` | — | Design | 안내만 | v0.2 |
| R24 | 사람의 확정(요구사항 승인, 결정 필요 이슈 닫기, 목업·ADR 승인)은 보호 경로의 승인 기록에 내용 해시로 남긴다 | H1 | CLAUDE.md, `hold-report` | `approve.py`(사람만), `approvals.toml`(보호), `check_views.py`·`gen_dashboard.py --check`가 대조 (훅, pre-commit·CI) | 수정 직후, 커밋 | 강제 (기록 파일의 보호 강도는 R01을 따름) | v0.2 (리뷰) |

## 5.6 키트의 검증

키트 자체는 `tests/`의 테스트로 검증합니다(v0.2: 157개, 그중 78개는 v0.2 적대적 리뷰의 재현 사례, `tests/test_review_v02.py`). 일부러 넣은 위반이 걸리는지와 정상 작업이 통과하는지를 둘 다 확인합니다.

```bash
cd tests && python -m pytest -q
```

- 보호 경로 8종 수정 시도 → 차단, 절대 경로·Windows 경로 → 차단
- 셸로 보호 경로 수정 5종 → 차단, 읽기 전용 셸 4종 → 허용
- 이해관계자 절 누락, 시퀀스 뷰 누락, 정의서에 없는 ID, 모듈별 작업 범위 누락, 빈 정의서 → 실패
- Standard의 컴포넌트 뷰 누락 → 실패, `생략: 이유` → 통과
- 계약을 바꾸고 사실 뷰를 다시 만들지 않으면 → 실패
- 재설치 시 사람이 고친 파일은 보존
- 보호 경로 우회 15종(git `--output`, 글롭, 중괄호, 대소문자·NTFS 변형, 중첩 셸, 명령 치환, 인라인 코드 등) → 차단, 정상 작업 8종 → 허용 (v0.2)
- RQ-ID 누락·중복·정의되지 않은 참조, 일정 표 누락·잘못된 상태, 잘못된 이슈 유형 → 실패, 결정 필요 이슈 → 결정 대기에 표시, 모듈 경계 위반 → 의존 그림에 표시 (v0.2)
- 가상 예제(`examples/`)가 산출물 검사, 사실 뷰 검사, 추적 검사, 골든 테스트를 모두 통과하고 대시보드가 생성됨

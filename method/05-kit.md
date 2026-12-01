# 5장. 실천 키트 (hold-kit)

키트는 방법론을 "읽고 따르는" 문서가 아니라 "설치하면 강제되는" 파일 묶음으로 만든 것입니다(H7). 원칙과 프로세스는 도구 중립이고, 키트는 Claude Code와 Python 프로젝트에 묶인 바인딩 층입니다.

## 5.1 설치

가장 쉬운 길은 코딩 에이전트에게 프롬프트 한 줄로 맡기는 것입니다. 절차는 저장소 맨 위의 [INSTALL.md](../INSTALL.md)에 있습니다. 에이전트가 최신 판 태그를 받아 아래 스크립트를 실행하고, 보호 훅을 시험하고, 사람과 함께 착수 문서 초안을 씁니다. 직접 설치할 때는 아래 명령을 씁니다.

```bash
python kit/scripts/hold_init.py --target ../my-project --profile lite     # 새 설치 (사람이 실행)
python kit/scripts/hold_init.py --target ../my-project --upgrade          # 판 올리기 (8장 절차)
```

- 이미 있는 파일은 덮어쓰지 않습니다. 사람이 고친 CLAUDE.md, 정의서, 승인 기록은 재설치·업그레이드해도 남습니다.
- 프로젝트가 고정한 판(`hold.toml`의 `version`)과 키트 판이 다르면 아무것도 쓰지 않고 멈춥니다. `--upgrade`는 사람이 판을 먼저 고친 뒤에만 키트 소유 파일(훅, 스크립트, 스킬, 양식)을 교체합니다.
- 설치할 때마다 `docs/hold/kit.lock.json`에 판과 키트 파일 해시를 남기고, `check_views.py`가 이것과 대조합니다.
- `.claude/settings.json`이 이미 있으면 HOLD의 훅과 거부 목록만 합칩니다. 원래 항목은 그대로 두고, 예전에 넣은 HOLD 훅은 바꿔 끼웁니다. JSON을 읽지 못하면 `.claude/settings.hold.json`으로 따로 쓰고 직접 합치라고 알립니다.
- 첫 설치 때 `CLAUDE.md`가 이미 있으면 HOLD 규칙을 `CLAUDE.hold.md`로 쓰고, 기존 `CLAUDE.md` 끝에 가져오기 한 줄(`@CLAUDE.hold.md`)만 더합니다.
- `AGENTS.md`가 없으면 `CLAUDE.md`를 가리키는 `AGENTS.md`를 씁니다. Claude Code가 아닌 코딩 에이전트를 위한 것입니다. 그런 에이전트에서는 훅이 돌지 않으므로 pre-commit과 CI가 지킵니다.
- 훅과 pre-commit의 파이썬 명령은 이 컴퓨터에서 찾을 수 있는 이름(Windows는 `python`, 그 밖에는 `python3`가 있으면 `python3`)으로 씁니다.
- 설치 끝에 보호 훅을 실제로 불러 보호 경로 편집을 막는지 시험합니다("보호 훅 시험: 통과"). 실패하면 종료 코드 1입니다.
- 처음 설치는 사람이 시킨 코딩 에이전트가 실행해도 됩니다. 설치된 프로젝트에서는 보호 훅이 에이전트의 실행을 막으므로, 판 올리기는 사람이 합니다.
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
| `.claude/skills/hold-spec/` 등 4개 | `skills/` | 안내 층 (`hold-spec`, `hold-architecture`, `hold-views`, `hold-report`) |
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
| `changes/_template/{spec,plan}.md` | `templates/change/` | 변경 단위 양식 (변경 하나에 문서 둘) |
| `docs/hold/templates/module-CLAUDE.md` | `templates/` | 모듈별 CLAUDE.md 양식 |
| `docs/hold/friction.md` | `templates/friction.md` | 마찰 기록 — 사람이 손으로 쓰는 유일한 기록, 한 줄씩 |
| `docs/issues/_template.md` | `templates/issue.md` | 이슈 양식 (결함·위험·결정 필요·사고) |
| `docs/mockups/_template.html` | `templates/mockup/` | 제품 목업 양식 |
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
- 사람만 실행하는 스크립트(`hold_init.py`, `approve.py`)는 막습니다. 승인 기록 대조(`approve.py --list`)는 읽기라 허용합니다.
- 설정(`hold.toml`)을 읽지 못하면 기본 보호 목록으로 판정합니다. 훅이 실패하거나 입력이 깨지면 막습니다(fail-closed).
- Bash 실행 전에 보호 경로의 스냅샷을 남깁니다. 실행 뒤 `post_edit.py`가 비교합니다(결과 검사).
- 차단은 규칙 ID와 함께 `.hold/logs/hooks.jsonl`에 남아 방법론 점검표의 "훅 작동" 칸이 됩니다(7장).

**`post_edit.py` (PostToolUse, 수정 직후 · Bash 실행 직후)**
- Bash 실행 뒤: 보호 경로가 실행 전 스냅샷과 다르면 바뀐 파일 목록과 함께 "멈추고 보고하라"를 돌려줍니다. 정적 해석이 놓친 쓰기(변수로 조립한 경로, 스크립트 파일, `ruff format .` 같은 폴더 전체 포맷)를 결과로 잡습니다. 새로 생긴 승인 깨짐(R2, `sed`로 spec·목업·ADR을 고친 경우 등)도 알립니다. 막는 것이 아니라 바로 알리는 것입니다.
- `changes/<폴더>/` 아래 모든 파일(spec·plan·계약 초안·골든 초안), 정의서, 컨텍스트 뷰를 고치면 `check_views.py`를 그 변경에 대해 돌립니다.
- `*.py`를 고치면 `lint-imports`(`.importlinter`가 있을 때)와 `pyright <파일>`(설치되어 있을 때)를 돌립니다.
- `docs/issues/*.md`, `docs/mockups/**/*.html`, `docs/adr/*.md`를 고치면 그 파일의 추적 정합성(유형·상태 값, RQ 참조)과 그 파일을 묶은 승인이 깨졌는지를 검사합니다.
- 실패하면 결과를 에이전트에게 돌려줘(종료 코드 2), 에이전트가 바로 고치게 합니다. 검사 도구가 없으면 건너뜁니다.
- 산출물(md·html)을 고친 뒤에는 대시보드를 다시 만듭니다. 생성이 실패해도 작업을 막지 않습니다.

## 5.3 스크립트

**`check_views.py`** — 산출물 검사(R4). 프로필에 따라 검사합니다.
- 착수: 정의서에 SH-ID 행이 있고, 컨텍스트 뷰에 Mermaid 블록이 있다.
- spec.md: `## 문제와 원하는 결과`, `## 요구사항`(RQ-ID), `## 영향`(정의서 SH-ID), `## 그림`(`sequenceDiagram` 또는 흐름이 바뀌지 않으면 `흐름 생략: 이유`, Standard 이상은 컴포넌트 뷰 또는 `생략: 이유`)이 있고, 링크한 목업·ADR 파일이 있다. 같은 이름으로 시작하는 절(`## 요구사항 (보충)` 등)이 둘이면 실패한다. spec 없이 변경 폴더만 있으면 "작은 변경이면 이슈로"라고 알린다.
- plan.md: `## 모듈별 작업 범위`와 `## 일정` 표가 있다.
- 산출물에 적힌 SH-ID가 모두 정의서에 있다.
- `gen_dashboard.py`의 추적·승인 검사를 함께 돌리고, 설치된 키트가 고정한 판과 같은지(`kit.lock.json`) 확인한다.
- `mmdc`(mermaid-cli)가 설치되어 있으면 모든 Mermaid 블록의 렌더링까지 검사합니다. 없으면 경고만 냅니다.

**`gen_views.py`** — `app/contracts/`의 Pydantic 모델과 Enum을 읽어 Mermaid classDiagram을 `docs/architecture/views/generated/contracts.md`에 씁니다. `--check`는 커밋된 뷰가 코드와 같은지 확인하고, 다르면 실패합니다. 계약 게이트에서 사람이 승인하는 자료가 이 그림입니다.

**`gen_dashboard.py`** — 비주얼 도구 세 종을 HTML 한 파일로 만듭니다(3.6절). `--check`는 추적·승인 정합성을 검사합니다.
- RQ-ID 중복, 정의되지 않은 참조
- 일정 표의 칸 수·날짜 범위·순서·상태
- 이슈의 유형·상태·날짜, 결정 필요 이슈를 닫을 때의 결정 기록
- 승인 기록과 지금 내용의 해시 (문서의 "승인" 글자는 보지 않음)

공정 현황 탭의 **방법론 점검표**는 규칙(R1~R8)마다 훅이 작동한 횟수(`.hold/logs/hooks.jsonl`), 지금의 위반·경고, 마찰 기록 수, 관련 수치(승인 건수, 결정 대기 일수, 검증 누락)를 자동으로 셉니다.

`--snapshot <이름>`은 목업을 내장한 보존본을 `docs/hold/snapshots/`에 씁니다. `check_views.py`가 같은 검사를 함께 돌립니다. 생성이 실패하면 낡은 그림 대신 실패 안내를 남깁니다.

**`approve.py`** — 사람의 확정을 `docs/hold/approvals.toml`에 내용 해시로 남깁니다(R2). 승인은 두 가지뿐입니다. **변경 승인**(`approve.py changes/<폴더>`, spec 경로를 줘도 됨)은 spec의 결정 절(문제와 원하는 결과·요구사항·계약 질문), 그 변경의 목업, spec이 링크한 ADR, 계약 초안, 골든 테스트 초안을 한 번에 묶습니다. 검사(`check_views`)를 통과하지 않은 변경은 승인하지 않습니다. 골든 초안은 승인과 함께 `tests/golden/`으로 옮기고(같은 이름의 다른 골든이 있으면 거부), 옮긴 사실을 승인 기록에 넘겨줌(`handoff:`)으로 남깁니다. 다시 승인하면 이전 승인과 다른 것을, 다른 변경이 승인한 공유 파일을 넘겨받으면 그 사실을 출력합니다. 관문 2는 `--contract app/contracts/<파일>.py`입니다. 초안이 관문 1에서 승인한 그대로인지 대조하고, spec의 계약 질문 답을 기록하고, 초안을 옮기고 뷰를 다시 만듭니다. 그 밖의 것이 승인 뒤에 바뀌었거나 대상이 계약 폴더 밖이면 거부하고, 기존 계약을 바꿀 때는 차이를 보여 줍니다. **결정 승인**(`approve.py docs/issues/ISS-….md`)은 유형이 결정 필요인 이슈의 결정 절을 기록하고 이슈를 닫습니다(닫힘 날짜 포함). 변경과 무관한 ADR은 파일 하나로도 승인할 수 있습니다. 그 밖의 파일은 받지 않습니다. 기록마다 승인 시각이 남습니다. 승인자는 `--by`가 없으면 `git config user.name`이고, 승인 기록을 사람이 커밋하므로 커밋 작성자도 남습니다. 에이전트 세션(`CLAUDECODE`)에서는 거부하고, 보호 훅도 실행을 막습니다. `--list`는 기록마다 지금 내용을 다시 계산해 일치·바뀜·사라짐·대상 없음(보관한 변경)·넘겨줌을 보여 줍니다. 승인한 이슈·ADR·변경 폴더가 사라지면 검사가 실패합니다(끝난 변경은 `changes/_archive/`로 옮겨 보관).

**`hold_init.py`** — 5.1의 설치 스크립트입니다.

## 5.4 스킬 (안내 층)

| 스킬 | 언제 | 하는 일 |
| --- | --- | --- |
| `hold-spec` | 새 기능·변경 요청 | 작은 변경이면 이슈로 안내, 아니면 인터뷰로 spec.md 초안. 함께 쓰는 사람과 외부 시스템까지 묻고, 모르는 것은 열린 질문으로 |
| `hold-architecture` | spec 작성, 모듈·계약 설계 | 모듈 분할 네 질문, 계약 4층, "정하지 말고 질문으로", 데이터 소유, 분리 판단 |
| `hold-views` | 다이어그램·목업 작성 | 단계별 필수 뷰, "누구의 어떤 질문" 한 줄, 시퀀스의 실패 분기, 비주얼 도구의 원본, 목업 표식 |
| `hold-report` | 승인 요청, 관문 3 보고, 사람의 결정이 필요할 때 | 대시보드 다시 만들기, 보고 다섯 줄 형식, "결정 필요" 이슈와 선택지, 그림으로 설명하기 |

## 5.5 통제 대응표 (Lite)

규칙은 **8개**입니다(웹 UI가 있으면 9장의 W1·W2가 더해집니다). 사람이 외울 것은 이 여덟 줄이고, 형식에 관한 세부는 검사기가 맡습니다(R4). 강도는 **강제 3, 부분 2, 안내만 3**입니다. "커밋" 시점의 강제는 pre-commit 또는 서버 쪽 CI(양식 `docs/hold/templates/ci-hold-check.yml`)를 설치했을 때의 강도입니다. 안내만인 규칙은 실증에서 가장 먼저 깨질 후보이므로 방법론 점검표에서 특히 지켜봅니다. 모든 규칙의 근거 등급은 아직 가설입니다.

| R | 규칙 | 원칙 | 통제 장치 | 시점 | 강도 |
| --- | --- | --- | --- | --- | --- |
| R1 | 사람 소유 파일(보호 경로·비밀)은 고치지 않는다 | H1 | `protect_paths.py`(파일 도구는 정확, Bash는 정적 해석), Bash 실행 뒤 결과 검사, `.env` 읽기 차단 | 시도 순간, 실행 직후 | 부분 (Bash에서 놓친 쓰기는 막지 못하고 바로 보고) |
| R2 | 사람이 고를 일은 고르지 않는다. 요구사항·계약 질문·아키텍처 선택·결정 필요 이슈는 사람이 답하고, 확정은 승인 기록으로 남는다 | H1·H5 | `approve.py`(사람만), `approvals.toml`(보호), 결정 절·목업·ADR·초안·결정의 승인 뒤 변경 검사(편집 직후 훅, Bash 뒤 포함), 승인 없이 진행한 작업 검사, 계약·골든·모듈 지도는 보호 경로 | 관문 1·2, 결정 시 | 부분 (확정 기록은 강제. 승인 뒤 변경은 즉시 알림과 검사 실패, 커밋 차단은 pre-commit·CI를 켰을 때. "고르지 않기"는 안내) |
| R3 | 모듈은 공개 창구로만 엮고, 계약을 깨지 않는다 | H3·H5·H6 | `lint-imports`, `pyright`, 계약·골든 테스트(커밋된 적 있으면 0개는 실패) | 수정 직후, 커밋 | 강제 (도구·pre-commit·CI 설치 시) |
| R4 | 산출물은 검사기를 통과한다 | H3·H4·H8 | `check_views.py` + `gen_dashboard.py --check` (훅, pre-commit·CI) | 수정 직후, 커밋 | 강제 |
| R5 | 그림과 대시보드는 생성하고 손으로 고치지 않는다 | H8 | `gen_views.py --check`, 산출물이 바뀔 때마다 대시보드 재생성 | 수정 직후, 커밋 | 강제 (사실 뷰 드리프트는 실패) |
| R6 | 진행과 완료는 사실대로 보인다: 일정 표를 고치고, 보고는 도구 출력과 대시보드로 | H8·H9 | `hold-report`, 대시보드의 검증 누락 경고 | 작업 마감, 관문 3 | 안내만 (누락은 대시보드에 보임) |
| R7 | 버그는 재현 테스트부터 쓴다 | H9 | 이슈 양식, CLAUDE.md | 작은 변경 | 안내만 |
| R8 | 불편은 그날 한 줄로 남긴다 | H10 | `docs/hold/friction.md`, 방법론 점검표 | 언제든 | 안내만 |

### v0.2 초안의 규칙 번호와의 대응

v0.2 초안(PR #2 첫 커밋들)은 규칙 24개(R01~R24)였습니다. 단순화([ADR 0006](../method-adr/0006-simplicity.md))에서 다음처럼 묶었습니다. 웹 키트의 메시지에는 옛 번호(R14~R18)가 남아 있습니다.

| 새 규칙 | 묶은 옛 규칙 |
| --- | --- |
| R1 | R01 보호 경로, R07 비밀 파일 |
| R2 | R10 계약 질문, R18 웹 대체 전략, R22 결정 요청, R24 승인 기록 |
| R3 | R02 모듈 경계, R03 계약 형태, R04 계약 의미 |
| R4 | R05 정의서 ID, R06 영향 표·필수 뷰, R19 RQ-ID, R20 일정 표, R23 목업 |
| R5 | R08 사실 뷰, R21 대시보드 생성 |
| R6 | R09 완료 증거, R11 plan 갱신, R22 그림 기준 보고 |
| R7 | R12 재현 테스트 |
| R8 | R13 마찰 기록 |
| W1 (9장) | R14 지원 기준·정책, R17 가이드 고정 사본 |
| W2 (9장) | R15 레거시 검사, R16 가이드 참조 |

## 5.6 키트의 검증

키트 자체는 `tests/`의 테스트로 검증합니다(v0.2: 245개, 그중 150여 개는 v0.2 적대적 리뷰 1~3차와 검증 리뷰의 재현 사례, `tests/test_review_v02*.py`). 일부러 넣은 위반이 걸리는지와 정상 작업이 통과하는지를 둘 다 확인합니다.

```bash
cd tests && python -m pytest -q
```

- 보호 경로 8종 수정 시도 → 차단, 절대 경로·Windows 경로 → 차단
- 셸로 보호 경로 수정 5종 → 차단, 읽기 전용 셸 4종 → 허용
- spec 필수 절 누락, 시퀀스 그림 누락, 정의서에 없는 ID, 링크한 목업 없음, 모듈별 작업 범위 누락, 빈 정의서 → 실패
- Standard의 컴포넌트 뷰 누락 → 실패, `생략: 이유` → 통과
- 계약을 바꾸고 사실 뷰를 다시 만들지 않으면 → 실패
- 재설치 시 사람이 고친 파일은 보존
- 보호 경로 우회 15종(git `--output`, 글롭, 중괄호, 대소문자·NTFS 변형, 중첩 셸, 명령 치환, 인라인 코드 등) → 차단, 정상 작업 8종 → 허용 (v0.2)
- RQ-ID 누락·중복·정의되지 않은 참조, 일정 표 누락·잘못된 상태, 잘못된 이슈 유형 → 실패, 결정 필요 이슈 → 결정 대기에 표시, 모듈 경계 위반 → 의존 그림에 표시, 변경 승인 한 번에 목업·ADR이 묶이고 승인 뒤 변경은 실패, 방법론 점검표가 훅 기록·마찰에서 자동 생성 (v0.2)
- 가상 예제(`examples/`)가 산출물 검사, 사실 뷰 검사, 추적 검사, 골든 테스트를 모두 통과하고 대시보드가 생성됨

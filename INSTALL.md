# HOLD 설치 — 프롬프트 한 줄로

## 사람이 할 일

프로젝트 폴더에서 코딩 에이전트(Claude Code 등)를 열고, 아래 한 줄을 붙여 넣습니다.

```text
https://github.com/datainworld/hold-method/blob/main/INSTALL.md 를 읽고 그 절차대로 이 프로젝트에 HOLD 방법론을 적용해줘.
```

에이전트가 설치하고 시험한 뒤, 몇 가지를 묻습니다. 누구를 위한 시스템인지, 무엇과 주고받는지, 큰 기능 덩어리가 무엇인지입니다. 그 답으로 착수 문서 초안을 쓰고, 확인을 받아 커밋합니다. 끝나면 Claude Code를 다시 시작합니다. 그때부터 보호 훅이 사람 소유 파일을 지킵니다.

준비물: Git, Python 3.11 이상, 코딩 에이전트. Windows는 Git for Windows가 필요합니다(Claude Code도 이것을 씁니다).

---

## 에이전트에게: 설치 절차

이 문서를 읽은 코딩 에이전트는 아래 순서를 그대로 따릅니다. 사람에게 묻는 것은 **[묻기]** 표시가 있는 곳뿐입니다. 명령의 `python`은 이 컴퓨터에서 동작하는 이름(`python3`일 수 있음)으로 바꿔 씁니다.

지킬 것:
- 설치하는 것은 **판(태그)** 입니다. `main`의 판이 아닌 내용을 설치하지 않습니다.
- 받은 저장소는 **프로젝트 밖** 임시 폴더에 둡니다. 프로젝트 안에 넣지 않습니다.
- 사람 소유 파일(이해관계자 정의서, 모듈 지도)은 **초안만** 쓰고 사람이 확정합니다.
- 승인(`scripts/approve.py`)은 실행하지 않습니다. 사람이 합니다.

### 1. 준비 확인

1. `git --version`, `python --version`(또는 `python3 --version`)으로 Git과 Python 3.11 이상을 확인합니다. 없으면 멈추고, 무엇을 설치해야 하는지 사람에게 알립니다.
2. 지금 폴더에 `hold.toml`이 있으면 이미 설치된 프로젝트입니다. 이 절차를 멈추고 **판 올리기**(아래)로 갑니다.
3. **[묻기]** 지금 폴더의 경로를 보여 주고, 여기에 적용할지 확인합니다. 다음도 함께 묻습니다(해당할 때만).
   - Git 저장소가 아니면 `git init`을 할지 묻습니다. 승인 기록과 판 고정에 Git이 필요합니다.
   - 커밋하지 않은 변경이 있으면 그대로 진행할지 묻습니다.

### 2. 판 받기

```bash
git ls-remote --tags --refs https://github.com/datainworld/hold-method.git "v*"
```

나온 태그 가운데 **가장 높은 판**을 고릅니다(`v0.2.1` > `v0.2` > `v0.1`, 숫자로 비교). 그 판을 프로젝트 밖 임시 폴더에 받습니다.

```bash
git clone --depth 1 --branch <판> https://github.com/datainworld/hold-method.git <임시폴더>/hold-method
```

### 3. 설치

```bash
python <임시폴더>/hold-method/kit/scripts/hold_init.py --target .
```

- 프로필은 기본 `lite`입니다. 사람이 규제나 감사 대응이 필요하다고 이미 말했을 때만 `--profile standard` 또는 `regulated`를 씁니다([6장](method/06-profiles.md)).
- 출력에서 **"보호 훅 시험: 통과"** 를 확인합니다. 실패면 멈추고, 출력을 그대로 사람에게 보여 줍니다.
- 기존 `CLAUDE.md`나 `.claude/settings.json`이 있었으면, 설치 스크립트가 원래 내용을 지키며 합쳤다는 줄이 출력됩니다. 그 줄을 사람에게 전합니다.
- 프로젝트에 웹 프런트엔드가 있으면, 웹 확장([9장](method/09-web.md), [extensions/web](extensions/web/README.md))이 있다고 알리기만 합니다. 설치는 사람이 원할 때 따로 합니다.

### 4. 착수 (사람과 함께, 이 세션에서)

Claude Code는 다시 시작한 뒤에 새 훅을 확실히 적용합니다. 사람 소유 파일의 초안은 그 전에, 지금 사람과 함께 씁니다. 방법론 2장의 착수 표가 근거입니다.

1. 기존 코드가 있으면 먼저 읽습니다(폴더 구조, 진입점, 외부 연동). 그다음 **[묻기]** 를 한 번에 짧게 합니다. 코드에서 알아낸 것은 질문 대신 "이렇게 봤는데 맞나요?"로 확인받습니다.
   - 이 시스템을 쓰거나 영향을 받는 사람·조직은 누구인가
   - 주고받는 외부 시스템(API, DB, 다른 서비스)은 무엇인가
   - 지금 생각하는 큰 기능 덩어리는 무엇인가
2. 답을 바탕으로 초안을 씁니다. 양식은 설치된 파일 그대로 따르고, Claude Code면 `hold-architecture` 스킬을 씁니다.
   - `docs/architecture/stakeholders.md`: 사람과 연관 시스템, SH-ID
   - `docs/architecture/views/context.md`: 시스템 경계 그림(mermaid)
   - `docs/architecture/module-map.md`: 모듈 후보. 기존 코드가 있으면 실제 모듈 기준
   - `.importlinter`: 모듈 이름을 맞춥니다
3. **[묻기]** 세 문서의 요점을 몇 줄로 보여 주고 확인받습니다. 고칠 것을 반영합니다. 모듈 지도는 사람이 확정하는 문서이므로, 확신이 없는 모듈은 "후보"로 표시합니다.
4. `python scripts/check_views.py`가 통과할 때까지 고칩니다.
5. `python scripts/gen_dashboard.py`를 실행하고, 대시보드(`.hold/dashboard/index.html`)의 경로를 알려 줍니다.
6. **[묻기]** 커밋해도 되는지 묻고, 허락하면 `HOLD v<판> 설치와 착수`로 커밋합니다.

### 5. 마무리 안내 (사람에게 그대로 전한다)

- **Claude Code를 다시 시작하세요.** 그때부터 보호 훅이 계약·채점 기준·정의서·승인 기록·검사 장치를 에이전트로부터 지킵니다. 훅 설정을 확인하라는 안내가 나오면 확인해 주세요.
- 이제 변경을 하나씩 진행합니다. 만들고 싶은 것을 말하면 에이전트가 `changes/<날짜-이름>/spec.md`를 씁니다. 사람은 [HOLD 한 장](method/HOLD.md)의 **관문 셋**에서만 멈춥니다.
- 승인은 사람이 **별도 터미널**에서 실행합니다: `python scripts/approve.py changes/<폴더>`. 에이전트 세션 안에서는 실행되지 않게 막혀 있습니다.
- 방법론 때문에 불편했던 점은 그날 `docs/hold/friction.md`에 한 줄로 적습니다. 판을 고치는 근거가 됩니다.

### 판 올리기 (이미 설치된 프로젝트)

설치된 프로젝트에서는 보호 훅이 에이전트의 `hold_init.py` 실행을 막습니다. 판을 올리는 것은 사람의 결정입니다.

1. 에이전트는 2절대로 새 판을 프로젝트 밖에 받고, `hold.toml`의 `[hold].version`과 새 판을 비교해 알려 줍니다.
2. 사람이 별도 터미널에서 실행합니다.
   - 같은 판의 패치(예: v0.2 → v0.2.1): `python <임시폴더>/hold-method/kit/scripts/hold_init.py --target . --upgrade`
   - 새 판(예: v0.2 → v0.3): `hold.toml`의 version을 고치고 이유를 이슈로 남긴 뒤 같은 명령을 실행합니다([8장](method/08-revision.md)).
3. 키트 파일(훅, 스크립트, 스킬, 양식)만 바뀌고 사람 소유 파일은 그대로입니다. `check_views.py`가 통과하면 커밋하고 Claude Code를 다시 시작합니다.

### 다른 코딩 에이전트 (Codex, Cursor, Gemini CLI 등)

같은 절차로 설치할 수 있습니다. 설치 스크립트가 `AGENTS.md`를 써서, 그 에이전트가 `CLAUDE.md`의 규칙을 따르게 합니다. 다만 보호 훅과 스킬은 Claude Code에서만 돕니다. 그 대신 다음 두 가지를 켜 두면 사람 소유 파일과 검사를 커밋과 병합 단계에서 지킬 수 있습니다.

- 커밋 전 검사: `pip install pre-commit && pre-commit install`
- CI: `docs/hold/templates/ci-hold-check.yml`을 `.github/workflows/`로 복사

### 문제가 생기면

| 증상 | 할 일 |
| --- | --- |
| 보호 훅 시험 실패 | 출력과 `python --version`을 사람에게 보여 주고 멈춥니다. 훅이 돌지 않는 채로 진행하지 않습니다 |
| `python`을 찾을 수 없음 | `python3`로 다시 실행합니다. 설치 스크립트는 훅에 이 컴퓨터에서 찾은 이름을 씁니다 |
| 착수 문서를 고치려는데 막힘 | Claude Code를 이미 다시 시작한 경우입니다. 정의서·모듈 지도는 사람이 직접 고칩니다. 에이전트는 바꿀 내용을 제안만 합니다 |

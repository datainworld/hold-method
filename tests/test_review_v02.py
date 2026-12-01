"""v0.2 적대적 리뷰(method-adr/v0.2-adversarial-review.md)가 재현한 결함의 회귀 테스트.

각 테스트 이름의 ADV 번호가 리뷰의 결함 ID 입니다.
"""
import json
import os
import subprocess
import sys

import pytest

from conftest import KIT, approve, run_hook, run_script, write


def bash(project, cmd, cwd=None):
    payload = {"tool_name": "Bash", "tool_input": {"command": cmd}}
    if cwd:
        payload["cwd"] = str(project / cwd)
    return run_hook(project, "protect_paths.py", payload)


# ── 보호 훅 ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("cmd", [
    "cd tests && rm -rf golden",
    "cd app/contracts && rm a.py",
    "cd tests/golden && sed -i 's/a/b/' a.json",
    "cd .claude/hooks && echo > protect_paths.py",
])
def test_ADV01_cd_뒤의_상대_경로도_판정한다(project, cmd):
    assert bash(project, cmd).returncode == 2, cmd


def test_ADV01_훅_입력의_cwd를_기준으로_판정한다(project):
    (project / "tests/golden").mkdir(parents=True, exist_ok=True)
    assert bash(project, "rm -rf golden", cwd="tests").returncode == 2


def test_ADV01_해석할_수_없는_cd_뒤의_쓰기는_막는다(project):
    assert bash(project, 'cd "$X" && rm -rf golden').returncode == 2


@pytest.mark.parametrize("cmd", [
    "rm -rf tests", "rm -rf tests/", "mv app app_old", "rm -rf .", "git checkout -- tests",
    "git restore --source=HEAD~3 -- tests", "find tests/golden -delete", "find tests -name '*.py' -delete",
])
def test_ADV02_보호_경로의_상위_폴더를_지우거나_옮기면_막는다(project, cmd):
    assert bash(project, cmd).returncode == 2, cmd


@pytest.mark.parametrize("cmd", [
    "python - <<'PY'\nopen('hold.toml','w').write('x')\nPY",
    "python3 <<'PY'\nimport pathlib\npathlib.Path('tests/golden/a.json').write_text('{}')\nPY",
    "python3 <<< \"open('hold.toml','w')\"",
    "bash <<'SH'\nrm hold.toml\nSH",
])
def test_ADV03_히어독으로_넘긴_코드도_검사한다(project, cmd):
    assert bash(project, cmd).returncode == 2, cmd


def test_ADV03_ADV17_히어독_본문이_데이터면_막지_않는다(project):
    cmd = "git commit -m \"$(cat <<'EOF'\nrm tests/golden 정리에 대한 설명\nEOF\n)\""
    assert bash(project, cmd).returncode == 0
    assert bash(project, "cat > notes.md <<'EOF'\nhold.toml 을 고치려면 사람에게\nEOF").returncode == 0


def test_ADV04_설정_문법_오류에도_기본_목록으로_막는다(project):
    toml = project / "hold.toml"
    toml.write_text(toml.read_text(encoding="utf-8").replace('profile = "lite"', "profile = lite"), encoding="utf-8")
    res = bash(project, "rm -rf tests/golden/*")
    assert res.returncode == 2 and "hold.toml 을 읽지 못했습니다" in res.stderr
    res = run_hook(project, "protect_paths.py", {"tool_name": "Write", "tool_input": {"file_path": "app/contracts/a.py"}})
    assert res.returncode == 2
    assert run_script(project, "check_views.py").returncode == 1


def test_ADV04_훅_입력이_깨지면_막는다(project):
    res = subprocess.run([sys.executable, str(project / ".claude/hooks/protect_paths.py")], input="{not json",
                         capture_output=True, text=True, cwd=project, env={**os.environ, "CLAUDE_PROJECT_DIR": str(project)})
    assert res.returncode == 2


@pytest.mark.parametrize("cmd", [
    "if true; then rm hold.toml; fi", "{ rm hold.toml; }", "! rm hold.toml",
    "for f in x; do sed -i 's/a/b/' tests/golden/a.json; done",
])
def test_ADV12_복합문_안의_명령도_본다(project, cmd):
    assert bash(project, cmd).returncode == 2, cmd


@pytest.mark.parametrize("cmd", [
    "black tests/golden/test_x.py", "ruff format app/contracts", "curl -o tests/golden/a.json https://x",
    "wget -O hold.toml https://x", "tar -xf a.tar -C tests/golden", "unzip -o a.zip -d app/contracts",
    "dd if=/dev/zero of=hold.toml", "cp /tmp/hold.toml .", "echo x >| hold.toml", "sed -Ei 's/a/b/' hold.toml",
    "git -c color.ui=never checkout -- hold.toml", "git -C tests checkout -- golden", "nice -n 10 rm hold.toml",
    "sudo -u root rm hold.toml", "timeout -s KILL 5 rm hold.toml", "uv run python -c \"open('hold.toml','w')\"",
    "node -p \"require('fs').writeFileSync('hold.toml','')\"", "python -Sc \"open('hold.toml','w')\"",
    "cmd /c del hold.toml", "python kit/scripts/hold_init.py --target . --upgrade",
    "python scripts/approve.py changes/x/spec.md --by me",
])
def test_ADV13_ADV18_흔한_쓰기_도구와_해석_누락(project, cmd):
    assert bash(project, cmd).returncode == 2, cmd


def test_ADV13_정적_해석이_놓친_쓰기는_실행_뒤_결과로_잡는다(project):
    write(project, "app/contracts/a.py", "x = 1\n")
    assert bash(project, "python tools/fmt.py").returncode == 0           # 실행 전: 막을 근거 없음 → 스냅샷
    (project / "app/contracts/a.py").write_text("x = 2\n", encoding="utf-8")   # 스크립트가 몰래 고침
    res = run_hook(project, "post_edit.py", {"tool_name": "Bash", "tool_input": {"command": "python tools/fmt.py"}})
    assert res.returncode == 2 and "app/contracts/a.py" in res.stderr


@pytest.mark.parametrize("cmd", [
    "cp tests/golden/test_a.py tests/unit/test_b.py", "cp -r app/contracts /tmp/snap", "rsync -a tests/golden/ /tmp/bk/",
    "git ls-files -o tests/golden/", "python -c \"import json; json.load(open('tests/golden_v2/a.json'))\"",
    "python -c \"import os; os.path.expanduser('~/.claude')\"", "echo don't edit hold.toml",
    "ruff format .", "git checkout main", "git stash list",
])
def test_ADV17_정상_작업은_막지_않는다(project, cmd):
    res = bash(project, cmd)
    assert res.returncode == 0, (cmd, res.stderr)


def test_ADV19_보호_경로에_미커밋_변경이_있으면_작업_트리_되돌리기를_막는다(project):
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    subprocess.run(["git", "-c", "user.email=a@b", "-c", "user.name=a", "add", "-A"], cwd=project, check=True)
    subprocess.run(["git", "-c", "user.email=a@b", "-c", "user.name=a", "commit", "-qm", "init"], cwd=project, check=True)
    assert bash(project, "git reset --hard").returncode == 0           # 보호 경로가 깨끗하면 허용
    write(project, "app/contracts/new.py", "x = 1\n")
    for cmd in ("git reset --hard", "git stash", "git clean -fd", "git checkout ."):
        assert bash(project, cmd).returncode == 2, cmd


def test_ADV20_끝_슬래시_없는_보호_폴더도_폴더로_본다(project):
    toml = project / "hold.toml"
    toml.write_text(toml.read_text(encoding="utf-8").replace('"app/contracts/",', '"app/contracts",'), encoding="utf-8")
    (project / "app/contracts").mkdir(parents=True, exist_ok=True)
    res = run_hook(project, "protect_paths.py", {"tool_name": "Write", "tool_input": {"file_path": "app/contracts/a.py"}})
    assert res.returncode == 2


# ── 승인 기록, 판 고정, 추적 ───────────────────────────────────────────

STAKE = "| SH-U01 | 사용자 | 사용자 | a | b | c | agent | x |\n"
SPEC = """# Spec: 검색

변경: 20261101-s · 발안: SH-U01{label}

## 문제와 원하는 결과
검색이 안 된다.

## 요구사항
- RQ-001: 검색어로 후보를 찾는다.

## 영향
| 이해관계자 | 방향 | 내용 | 알려야 하나 |
|---|---|---|---|
| SH-U01 | 시스템 → 이해관계자 | 응답 | 아니오 |

## 그림
```mermaid
sequenceDiagram
    A->>B: 요청
```
"""


def base(project, label=""):
    write(project, "docs/architecture/stakeholders.md", STAKE)
    write(project, "docs/architecture/views/context.md", "```mermaid\nflowchart LR\n A-->B\n```\n")
    write(project, "changes/20261101-s/spec.md", SPEC.format(label=label))


def test_ADV05_판이_다르면_설치하지_않는다(project):
    toml = project / "hold.toml"
    toml.write_text(toml.read_text(encoding="utf-8").replace('version = "0.2"', 'version = "0.1"'), encoding="utf-8")
    res = subprocess.run([sys.executable, str(KIT / "scripts/hold_init.py"), "--target", str(project), "--upgrade"],
                         capture_output=True, text=True)
    assert res.returncode == 2 and "hold.toml 의 version" in res.stderr


def test_ADV05_업그레이드는_사람_소유_파일을_덮어쓰지_않는다(project):
    reg = project / "docs/architecture/stakeholders.md"
    reg.write_text("사람이 쓴 내용\n", encoding="utf-8")
    (project / "scripts/gen_views.py").write_text("# 낡은 키트\n", encoding="utf-8")
    res = subprocess.run([sys.executable, str(KIT / "scripts/hold_init.py"), "--target", str(project), "--upgrade"],
                         capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    assert reg.read_text(encoding="utf-8") == "사람이 쓴 내용\n"
    assert (project / "scripts/gen_views.py").read_text(encoding="utf-8") != "# 낡은 키트\n"


def test_ADV05_ADV16_키트_파일이_판과_다르면_검사가_실패한다(project):
    (project / "scripts/gen_dashboard.py").write_text((project / "scripts/gen_dashboard.py").read_text(encoding="utf-8") + "\n# 고침\n",
                                                      encoding="utf-8")
    res = run_script(project, "check_views.py")
    assert res.returncode == 1 and "키트 파일이 고정한 판" in res.stdout


def _collect(project):
    sys.path.insert(0, str(project / "scripts"))
    try:
        import gen_dashboard  # noqa: E402
        return gen_dashboard.collect(project)
    finally:
        sys.path.pop(0)
        sys.modules.pop("gen_dashboard", None)


@pytest.mark.parametrize("label", [" · 상태: 승인 대기", " · 상태: approved", " · 승인: 여행자 A"])
def test_ADV06_ADV07_문서의_승인_글자는_승인이_아니다(project, label):
    """v0.2 단순화: 승인은 승인 기록으로만 판정한다. 문서의 글자(라벨)는 무시한다."""
    base(project, label=label)
    m = _collect(project)
    assert m.reqs["RQ-001"].approved is False
    approve(project, "changes/20261101-s")
    assert _collect(project).reqs["RQ-001"].approved is True


def test_ADV07_승인_뒤에_요구사항이_바뀌면_실패(project):
    base(project)
    assert approve(project, "changes/20261101-s").returncode == 0
    assert run_script(project, "check_views.py").returncode == 0
    spec = project / "changes/20261101-s/spec.md"
    spec.write_text(spec.read_text(encoding="utf-8").replace("후보를 찾는다", "후보를 모두 찾는다"), encoding="utf-8")
    res = run_script(project, "check_views.py")
    assert res.returncode == 1 and "승인 뒤에 바뀌었습니다" in res.stdout and "spec.md#결정 절" in res.stdout


def test_ADV07_변경_승인에_묶인_목업이_바뀌어도_실패(project):
    base(project)
    write(project, "docs/mockups/m.html", "<!-- hold-mockup: 요구사항=RQ-001; 변경=20261101-s -->\n<title>화면</title><p>A</p>")
    assert approve(project, "changes/20261101-s").returncode == 0
    m = _collect(project)
    assert m.mockups[0].approved and not m.errors
    write(project, "docs/mockups/m.html", "<!-- hold-mockup: 요구사항=RQ-001; 변경=20261101-s -->\n<title>화면</title><p>B</p>")
    res = run_script(project, "check_views.py")
    assert res.returncode == 1 and "docs/mockups/m.html" in res.stdout


def test_ADV07_에이전트_세션에서는_승인할_수_없다(project):
    base(project)
    res = subprocess.run([sys.executable, str(project / "scripts/approve.py"), "changes/20261101-s", "--by", "x",
                          "--root", str(project)], capture_output=True, text=True, env={**os.environ, "CLAUDECODE": "1"})
    assert res.returncode == 2


@pytest.mark.parametrize("row,msg", [
    ("| t2 | x | RQ-001 | 2026-11-01 |", "칸 수"),
    ("| <미정> 작업 | x | RQ-001 | 내일 | 모레 | | 몰라 |", "자리표시"),
    ("| t3 | x | RQ-001 | 2026-11-10 | 2026-11-01 | | 진행 |", "늦습니다"),
    ("| t4 | x | RQ-001 | 2026-11-01 | 9999-12-31 | | 예정 |", "범위"),
    ("| t5 | x | RQ-001 | 2026-11-01 | 2026-11-02 | 2026-11-02 | 진행 |", "실제 완료 날짜가 있는데"),
])
def test_ADV08_ADV11_깨진_일정_행은_오류(project, row, msg):
    base(project)
    approve(project, "changes/20261101-s")
    write(project, "changes/20261101-s/plan.md", "# Plan\n\n상태: draft\n\n## 모듈별 작업 범위\n- x\n\n## 일정\n"
          "| 작업 | 모듈 | 요구사항 | 예정 시작 | 예정 완료 | 실제 완료 | 상태 |\n|---|---|---|---|---|---|---|\n" + row + "\n")
    res = run_script(project, "gen_dashboard.py", "--check")
    assert res.returncode == 1 and msg in res.stdout, res.stdout


def test_ADV08_파이프_이스케이프는_칸을_나누지_않는다(project):
    base(project)
    approve(project, "changes/20261101-s")
    write(project, "changes/20261101-s/plan.md", "# Plan\n\n## 모듈별 작업 범위\n- x\n\n## 일정\n"
          "| 작업 | 모듈 | 요구사항 | 예정 시작 | 예정 완료 | 실제 완료 | 상태 |\n|---|---|---|---|---|---|---|\n"
          "| a \\| b | x | RQ-001 | 2026-11-01 | 2026-11-02 | | 진행 |\n")
    assert run_script(project, "gen_dashboard.py", "--check").returncode == 0


def test_ADV09_skip된_테스트와_docstring_밖의_글자는_연결이_아니다(project):
    base(project)
    approve(project, "changes/20261101-s")
    write(project, "tests/test_s.py", 'import pytest\n\n@pytest.mark.skip(reason="RQ-001 not yet")\ndef test_a():\n    """RQ-001"""\n')
    write(project, "tests/test_data.py", 'DATA = "RQ-1234"\n\ndef test_b():\n    assert DATA\n')
    sys.path.insert(0, str(project / "scripts"))
    import gen_dashboard  # noqa: E402
    m = gen_dashboard.collect(project)
    assert m.reqs["RQ-001"].tests == [] and not m.errors, m.errors
    sys.path.pop(0)
    sys.modules.pop("gen_dashboard", None)


def test_ADV10_결정_필요_이슈는_결정과_승인_없이_닫을_수_없다(project):
    base(project)
    approve(project, "changes/20261101-s")
    issue = "# ISS-001: 정렬\n\n- 유형: 결정 필요\n- 상태: 닫힘\n- 열림: 2026-11-01\n- 닫힘: {closed}\n- 관련: RQ-001\n\n## 결정\n{decision}\n"
    write(project, "docs/issues/ISS-001-a.md", issue.format(closed="", decision=""))
    res = run_script(project, "gen_dashboard.py", "--check")
    assert res.returncode == 1 and "'## 결정' 없이" in res.stdout and "닫힘 날짜" in res.stdout
    write(project, "docs/issues/ISS-001-a.md", issue.format(closed="2026-11-02", decision="가격순 (사람)"))
    res = run_script(project, "gen_dashboard.py", "--check")
    assert res.returncode == 1 and "승인 기록" in res.stdout
    assert approve(project, "docs/issues/ISS-001-a.md").returncode == 0
    assert run_script(project, "gen_dashboard.py", "--check").returncode == 0


def test_ADV11_생성_실패는_낡은_그림을_남기지_않는다(project, monkeypatch):
    base(project)
    approve(project, "changes/20261101-s")
    run_script(project, "gen_dashboard.py")
    sys.path.insert(0, str(project / "scripts"))
    import gen_dashboard  # noqa: E402
    gen_dashboard.write_failure(project, "시험용 실패")
    html = (project / ".hold/dashboard/index.html").read_text(encoding="utf-8")
    assert "만들지 못했습니다" in html and "요구사항 추적표" not in html
    sys.path.pop(0)
    sys.modules.pop("gen_dashboard", None)


def test_ADV15_보존본은_목업을_내장하고_입력_해시를_남긴다(project):
    base(project)
    approve(project, "changes/20261101-s")
    write(project, "docs/mockups/m.html", "<!-- hold-mockup: 요구사항=RQ-001 -->\n<title>화면</title><p>원래 화면</p>")
    run_script(project, "gen_dashboard.py", "--snapshot", "g2", "--today", "2026-11-03")
    snap = (project / "docs/hold/snapshots/20261103-g2.html").read_text(encoding="utf-8")
    assert "srcdoc=" in snap and "원래 화면" in snap
    assert '"inputs"' in snap and "changes/20261101-s/spec.md" in snap


def test_ADV16_보호_목록에_검사_장치와_승인_기록이_있다(project):
    for path in ("scripts/check_views.py", "scripts/gen_dashboard.py", ".pre-commit-config.yaml",
                 "docs/hold/approvals.toml", "docs/hold/kit.lock.json", "docs/hold/snapshots/x.html"):
        res = run_hook(project, "protect_paths.py", {"tool_name": "Write", "tool_input": {"file_path": path}})
        assert res.returncode == 2, path


def test_ADV20_대시보드_데이터는_파싱되는_JSON이다(project):
    base(project)
    approve(project, "changes/20261101-s")
    run_script(project, "gen_dashboard.py")
    html = (project / ".hold/dashboard/index.html").read_text(encoding="utf-8")
    raw = html.split('<script type="application/json" id="hold-data">', 1)[1].split("</script>", 1)[0]
    assert "inputs" in json.loads(raw)

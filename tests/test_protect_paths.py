"""R01: 보호 경로는 사람만 수정한다 — 일부러 넣은 위반이 걸리는지, 정상 작업은 통과하는지."""
import pytest

from conftest import run_hook


@pytest.mark.parametrize("path", [
    "app/contracts/dining.py",
    "tests/golden/test_dining_golden.py",
    "tests/contracts/test_api.py",
    "docs/architecture/stakeholders.md",
    "hold.toml",
    ".importlinter",
    ".claude/settings.json",
    "app\\contracts\\dining.py",          # Windows 경로
])
def test_보호_경로_수정은_차단된다(project, path):
    res = run_hook(project, "protect_paths.py", {"tool_name": "Edit", "tool_input": {"file_path": path}})
    assert res.returncode == 2
    assert "사람이 소유한 파일" in res.stderr


def test_절대경로도_차단된다(project):
    path = str(project / "app/contracts/dining.py")
    res = run_hook(project, "protect_paths.py", {"tool_name": "Write", "tool_input": {"file_path": path}})
    assert res.returncode == 2


@pytest.mark.parametrize("path", [
    "app/modules/dining/api.py",
    "changes/20261110-dining/contract_draft.py",
    "changes/20261110-dining/spec.md",
    "docs/architecture/views/context.md",
])
def test_보호되지_않은_경로는_허용된다(project, path):
    res = run_hook(project, "protect_paths.py", {"tool_name": "Edit", "tool_input": {"file_path": path}})
    assert res.returncode == 0, res.stderr


@pytest.mark.parametrize("cmd", [
    "echo x > tests/golden/test_a.py",
    "sed -i 's/Decimal/float/' app/contracts/dining.py",
    "cat new.py | tee app/contracts/dining.py",
    "rm -rf tests/evals",
    "git checkout -- app/contracts/dining.py",
])
def test_셸로_보호_경로를_바꾸는_것도_차단된다(project, cmd):
    res = run_hook(project, "protect_paths.py", {"tool_name": "Bash", "tool_input": {"command": cmd}})
    assert res.returncode == 2, cmd


@pytest.mark.parametrize("cmd", [
    "pytest tests/contracts tests/golden -q 2>&1",
    "cat hold.toml",
    "python scripts/check_views.py > /dev/null",
    "lint-imports && pyright app",
])
def test_보호_경로를_읽기만_하는_셸은_허용된다(project, cmd):
    res = run_hook(project, "protect_paths.py", {"tool_name": "Bash", "tool_input": {"command": cmd}})
    assert res.returncode == 0, (cmd, res.stderr)


def test_차단은_측정용_로그에_남는다(project):
    run_hook(project, "protect_paths.py", {"tool_name": "Edit", "tool_input": {"file_path": "app/contracts/a.py"}})
    log = (project / ".hold/logs/hooks.jsonl").read_text(encoding="utf-8")
    assert '"verdict": "block"' in log


# v0.2: 웹 확장 리뷰(ADV)가 확인한 코어 훅 우회를 막는다
@pytest.mark.parametrize("cmd", [
    "git show --output=app/contracts/dining.py HEAD:README.md",     # 읽기 명령의 쓰기 옵션
    "git diff -o tests/golden/x.py",
    "rm -rf tests/gold?n",                                          # 글롭
    "rm -rf app/*",
    "rm -rf .c?aude/hooks",
    "rm tests/{golden,evals}/x.py",                                 # 중괄호
    "rm APP/CONTRACTS/dining.py",                                   # 대소문자 (Windows)
    "cp x.toml HOLD.TOML",
    "cp x 'hold.toml::$DATA'",                                      # NTFS 대체 스트림
    "cp x 'hold.toml. '",                                           # 끝의 점·공백
    "bash -c 'rm tests/golden/a.py'",                               # 중첩 셸
    "echo $(rm -f hold.toml)",                                      # 명령 치환
    "env FOO=1 rm hold.toml",                                       # 래퍼
    "python -c \"open('app/contracts/a.py','w').write('')\"",     # 인라인 코드
    "Remove-Item app/contracts/dining.py",                          # PowerShell
])
def test_v02_우회도_차단된다(project, cmd):
    res = run_hook(project, "protect_paths.py", {"tool_name": "Bash", "tool_input": {"command": cmd}})
    assert res.returncode == 2, cmd


def test_해석할_수_없는데_보호_경로가_보이면_막는다(project):
    res = run_hook(project, "protect_paths.py", {"tool_name": "Bash", "tool_input": {"command": "rm 'hold.toml"}})
    assert res.returncode == 2
    res = run_hook(project, "protect_paths.py", {"tool_name": "Bash", "tool_input": {"command": "echo 'x"}})
    assert res.returncode == 0


@pytest.mark.parametrize("path", ["APP/Contracts/dining.py", "hold.toml::$DATA", "HOLD.toml.", "./hold.toml"])
def test_파일_도구의_대소문자_NTFS_변형도_차단된다(project, path):
    res = run_hook(project, "protect_paths.py", {"tool_name": "Write", "tool_input": {"file_path": path}})
    assert res.returncode == 2, path


@pytest.mark.parametrize("cmd", [
    "git show HEAD:app/contracts/dining.py",
    "git diff -- tests/golden",
    "git log --oneline -- hold.toml",
    "rm -rf build/* dist",
    "cp app/modules/dining/api.py /tmp/backup.py",
    "grep -r RQ- tests/golden",
    "python scripts/gen_dashboard.py --check",
    "rm tests/test_*.py",
])
def test_v02_정상_작업은_계속_허용된다(project, cmd):
    res = run_hook(project, "protect_paths.py", {"tool_name": "Bash", "tool_input": {"command": cmd}})
    assert res.returncode == 0, (cmd, res.stderr)

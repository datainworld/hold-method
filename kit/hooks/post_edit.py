#!/usr/bin/env python3
"""HOLD 수정 직후 검사 훅 (PostToolUse) — 규칙 R1(결과 검사)·R3(구조)·R4(산출물)·R5(대시보드 생성).

에이전트가 파일을 고친 직후, 고친 파일의 종류에 맞는 검사를 돌리고
실패하면 그 결과를 에이전트에게 돌려줍니다 (종료 코드 2).

- changes/<폴더>/ 아래 모든 파일(spec·plan·계약 초안·골든 초안), 이해관계자 정의서, 컨텍스트 뷰 → scripts/check_views.py (해당 변경만)
- docs/issues/*.md, docs/mockups/*.html → 그 파일의 추적 정합성 (gen_dashboard.validate)
- *.py → lint-imports (.importlinter 가 있을 때), pyright <파일> (설치되어 있을 때)
- 산출물(md·html)을 고쳤거나 Bash 를 실행했으면 비주얼 도구(대시보드)를 다시 만든다 (R5).
  생성이 실패하면 낡은 그림 대신 실패 안내 페이지를 남기고 에이전트에게 알린다.
- Bash 실행 뒤에는 보호 경로가 실행 전 스냅샷(protect_paths.py)과 같은지 비교해, 바뀌었으면 바로 보고한다 (R1 결과 검사)
- Bash 실행 뒤에 새로 생긴 승인 깨짐(R2)도 바로 보고한다 (sed 등으로 spec·목업·ADR·초안을 고친 경우)
- 실패마다 규칙 ID 를 붙여 .hold/logs/hooks.jsonl 에 남긴다 — 대시보드의 "방법론 점검표"가 이것을 센다
검사 도구가 설치되어 있지 않으면 건너뜁니다 (훅이 작업을 막지 않게).
"""
from __future__ import annotations

import json
import re
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    tomllib = None  # type: ignore[assignment]


def project_root() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()


def load_config(root: Path) -> dict:
    f = root / "hold.toml"
    if tomllib is None or not f.exists():
        return {}
    try:
        with f.open("rb") as fh:
            return tomllib.load(fh)
    except Exception as e:  # noqa: BLE001
        return {"_error": f"hold.toml 을 읽지 못했습니다: {e}"}


def rel_path(raw: str, root: Path) -> Path | None:
    p = Path(raw.replace("\\", "/"))
    if not p.is_absolute():
        p = root / p
    try:
        return p.resolve().relative_to(root)
    except ValueError:
        return None


def log(root: Path, cfg: dict, record: dict) -> None:
    rel = cfg.get("paths", {}).get("hook_log", ".hold/logs/hooks.jsonl")
    try:
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **record}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def run_tool(cmd: list[str], root: Path) -> str | None:
    """실패하면 출력의 앞부분을, 성공하면 None 을 돌려준다."""
    res = subprocess.run(cmd, cwd=root, capture_output=True, text=True)
    if res.returncode == 0:
        return None
    out = (res.stdout + res.stderr).strip().splitlines()
    return f"$ {' '.join(cmd)}\n" + "\n".join(out[:30])


def load_kit(root: Path, name: str):
    """설치된 키트 스크립트를 파일 경로로 불러온다 (같은 이름의 폴더로 가릴 수 없게)."""
    import importlib.util
    path = (root / "scripts" / f"{name}.py").resolve()
    if not path.is_file():
        raise ImportError(name)
    mod = sys.modules.get(name)
    if mod is not None and getattr(mod, "__file__", None) == str(path):
        return mod
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def tag(msg: str) -> str:
    found = re.findall(r"\((R\d)\)", msg)
    return f"[{found[-1] if found else 'R4'}] {msg}"


def new_approval_breaks(root: Path, cfg: dict) -> list[str]:
    """지금의 승인 깨짐(R2) 중 지난번 훅 실행 때 없던 것. 상태는 .hold/state/r2.json 에 둔다."""
    try:
        errors, _ = load_kit(root, "gen_dashboard").validate(root)
    except Exception:  # noqa: BLE001
        return []
    now = sorted({e for e in errors if "(R2)" in e})
    state = root / ".hold/state/r2.json"
    try:
        before = set(json.loads(state.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        before = set()
    try:
        state.parent.mkdir(parents=True, exist_ok=True)
        state.write_text(json.dumps(now, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return [e for e in now if e not in before]


def checks_for(rel: Path, root: Path, cfg: dict) -> list[str]:
    paths = cfg.get("paths", {})
    changes = Path(paths.get("changes", "changes"))
    docs = {Path(paths.get("stakeholders", "docs/architecture/stakeholders.md")),
            Path(paths.get("context_view", "docs/architecture/views/context.md"))}
    failures: list[str] = []

    in_change = (rel.parts[: len(changes.parts)] == changes.parts and len(rel.parts) > len(changes.parts) + 1
                 and not rel.parts[len(changes.parts)].startswith(("_", ".")))   # _template·_archive 는 변경이 아니다
    if in_change or rel in docs:
        try:
            check_views = load_kit(root, "check_views")
            only = [root / changes / rel.parts[len(changes.parts)]] if in_change else None
            failures += [tag(f) for f in check_views.run(root, only).failures]
        except ImportError:
            failures.append("[R1] scripts/check_views.py 가 없습니다. 산출물 검사를 할 수 없습니다. 사람에게 알리세요.")

    issues = Path(paths.get("issues", "docs/issues"))
    mockups = Path(paths.get("mockups", "docs/mockups"))
    adr = Path(paths.get("adr", "docs/adr"))
    shared = ((rel.parts[: len(issues.parts)] == issues.parts and rel.suffix == ".md")
              or (rel.parts[: len(mockups.parts)] == mockups.parts and rel.suffix == ".html")
              or (rel.parts[: len(adr.parts)] == adr.parts and rel.suffix == ".md"))
    if shared:
        # 이 파일 자체의 오류 + 이 파일을 묶은 변경 승인이 깨졌다는 오류 (목업·ADR 을 고친 경우)
        try:
            errors, _ = load_kit(root, "gen_dashboard").validate(root)
            mine = rel.as_posix()
            failures += [tag(e) for e in errors if e.startswith(mine + ":") or (" " + mine) in e]
        except ImportError:
            pass

    if rel.suffix == ".py":
        if (root / ".importlinter").exists() and shutil.which("lint-imports"):
            r = run_tool(["lint-imports"], root)
            if r:
                failures.append("[R3] 모듈 경계 위반:\n" + r)
        if shutil.which("pyright"):
            r = run_tool(["pyright", str(rel)], root)
            if r:
                failures.append("[R3] 타입 검사 실패:\n" + r)
    return failures


def refresh_dashboard(root: Path) -> str | None:
    """비주얼 도구를 산출물과 같게 유지한다 (R5). 실패하면 낡은 그림 대신 실패 안내를 남기고 메시지를 돌려준다."""
    try:
        gen_dashboard = load_kit(root, "gen_dashboard")
    except ImportError:
        return None
    try:
        gen_dashboard.build(root)
        return None
    except Exception as e:  # noqa: BLE001
        msg = f"[R5] 대시보드를 다시 만들지 못했습니다 ({type(e).__name__}: {e}). python scripts/gen_dashboard.py 로 원인을 확인하세요."
        try:
            gen_dashboard.write_failure(root, msg)
        except Exception:  # noqa: BLE001
            pass
        return msg


def protected_changes(root: Path, cfg: dict) -> list[str]:
    """Bash 실행 전 스냅샷과 비교해 바뀐 보호 파일 (정적 해석이 놓친 쓰기를 결과로 잡는다)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        import protect_paths  # noqa: E402 — 같은 폴더의 보호 훅
    except ImportError:
        return []
    return protect_paths.snapshot_diff(root, protect_paths.protected_paths(cfg, root))


def rules_of(failures: list[str]) -> list[str]:
    """실패 메시지 앞의 [R…] 표시를 모아 규칙 ID 목록으로 (방법론 점검표용)."""
    return sorted({m.group(1) for f in failures if (m := re.match(r"\[(R\d)\]", f))})   # 실행 한 번에 규칙당 1


def main() -> int:
    root = project_root()
    cfg = load_config(root)
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8", errors="replace"))   # Claude Code 는 UTF-8 JSON 을 보낸다
    except json.JSONDecodeError:
        return 0
    failures: list[str] = []
    if cfg.get("_error"):
        failures.append("[R1] " + cfg.pop("_error") + "\n보호 훅은 기본 보호 목록으로 판정 중입니다. 사람에게 알리세요.")
    if data.get("tool_name") == "Bash":
        changed = protected_changes(root, cfg)
        if changed:
            failures.append("[R1] 방금 실행한 명령 뒤에 사람이 소유한 파일이 바뀌었습니다 (HOLD H1, 결과 검사):\n  - "
                            + "\n  - ".join(changed[:20])
                            + "\n작업을 멈추고, 무엇이 왜 바뀌었는지 사람에게 보고하세요. 되돌리는 것도 사람이 합니다.")
        broken = new_approval_breaks(root, cfg)
        if broken:
            failures.append("[R2] 방금 실행한 명령 뒤에 사람이 승인한 내용이 바뀌었습니다:\n  - " + "\n  - ".join(broken)
                            + "\n되돌리거나, 사람에게 다시 승인을 요청하세요.")
        msg = refresh_dashboard(root)
        if msg:
            failures.append(msg)
        if failures:
            log(root, cfg, {"hook": "post_edit", "verdict": "fail", "tool": "Bash", "rules": rules_of(failures)})
            print("HOLD 검사가 실패했습니다.\n\n" + "\n\n".join(failures), file=sys.stderr)
            return 2
        return 0
    raw = (data.get("tool_input") or {}).get("file_path") or ""
    rel = rel_path(raw, root) if raw else None
    if rel is None:
        return 0
    failures += checks_for(rel, root, cfg)
    new_approval_breaks(root, cfg)          # 상태만 갱신 (이 편집의 R2 는 위에서 이미 보고)
    if rel.suffix in (".md", ".html"):
        msg = refresh_dashboard(root)
        if msg:
            failures.append(msg)
    if failures:
        log(root, cfg, {"hook": "post_edit", "verdict": "fail", "file": rel.as_posix(), "rules": rules_of(failures)})
        print("HOLD 검사가 실패했습니다. 아래를 고친 뒤 계속하세요.\n\n" + "\n\n".join(failures), file=sys.stderr)
        return 2
    return 0


def _utf8_stdio() -> None:
    """파이프로 읽는 쪽(코딩 에이전트, CI, Windows 콘솔 밖)에도 한국어 출력이 깨지거나 죽지 않게 UTF-8 로."""
    for stream in (sys.stdout, sys.stderr):
        try:
            if not stream.isatty():
                stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass


if __name__ == "__main__":
    _utf8_stdio()
    sys.exit(main())

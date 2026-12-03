import signal
import subprocess

import pytest

import start


def _run(command, *, force=False, stubborn=False):
    killed = []
    alive_after_term = {"state": stubborn}

    def kill(pid, sig):
        killed.append(sig)
        if sig == signal.SIGKILL:
            alive_after_term["state"] = False
        elif not stubborn:
            alive_after_term["state"] = False

    start.free_port(8000, force, find=lambda port: [(4242, command)], kill=kill,
                    alive=lambda pid: alive_after_term["state"], grace_seconds=0.2)
    return killed


def test_our_own_dev_server_is_stopped_gracefully():
    killed = _run(f"python -m uvicorn src.api.server:app --port 8000")
    assert killed == [signal.SIGTERM]


def test_a_process_that_ignores_sigterm_is_killed_after_the_grace_period():
    assert _run(f"node {start.PROJECT_DIR}/frontend/node_modules/.bin/vite", stubborn=True) == [signal.SIGTERM, signal.SIGKILL]


def test_a_foreign_process_is_never_touched_without_force():
    with pytest.raises(SystemExit) as exit_:
        _run("postgres -D /var/lib/postgresql")
    assert "postgres" in str(exit_.value) and "--force" in str(exit_.value)


def test_force_stops_a_foreign_process():
    assert _run("postgres -D /var/lib/postgresql", force=True) == [signal.SIGTERM]


def test_nothing_listening_means_nothing_to_do():
    start.free_port(8000, find=lambda port: [], kill=lambda *a: pytest.fail("must not kill"))


def test_terminate_process_group_escalates_to_sigkill_on_timeout():
    signals_sent = []

    class StubbornProc:
        pid = 99999

        def __init__(self):
            self._alive = True

        def poll(self):
            return None if self._alive else 0

        def wait(self, timeout=None):
            if self._alive:
                raise subprocess.TimeoutExpired(cmd="uvicorn", timeout=timeout)
            return 0

    proc = StubbornProc()

    def fake_killpg(pgid, sig):
        signals_sent.append((pgid, sig))
        if sig == signal.SIGKILL:
            proc._alive = False

    start.terminate_process_group(proc, grace_seconds=0.05, killpg=fake_killpg)
    assert signals_sent == [(99999, signal.SIGTERM), (99999, signal.SIGKILL)]


def test_sync_git_repo_skips_when_working_tree_is_dirty(tmp_path):
    (tmp_path / ".git").mkdir()
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        if cmd[:2] == ["git", "rev-parse"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="main\n", stderr="")
        if cmd[:2] == ["git", "status"]:
            return subprocess.CompletedProcess(cmd, 0, stdout=" M start.py\n", stderr="")
        pytest.fail(f"unexpected command: {cmd}")

    status, _ = start.sync_git_repo(tmp_path, run=fake_run, which=lambda name: "/usr/bin/git")
    assert status == "skipped"
    assert [c[:2] for c in calls] == [["git", "rev-parse"], ["git", "status"]]


def test_sync_git_repo_pulls_fast_forward_and_handles_offline_timeout(tmp_path):
    (tmp_path / ".git").mkdir()

    def run_updated(cmd, **kwargs):
        if cmd[:2] == ["git", "rev-parse"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="main\n", stderr="")
        if cmd[:2] == ["git", "status"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        if cmd[:2] == ["git", "pull"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="Updating abc..def\nFast-forward\n", stderr="")
        raise AssertionError(cmd)

    status, _ = start.sync_git_repo(tmp_path, run=run_updated, which=lambda name: "/usr/bin/git")
    assert status == "updated"

    def run_timeout(cmd, **kwargs):
        if cmd[:2] == ["git", "rev-parse"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="main\n", stderr="")
        if cmd[:2] == ["git", "status"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        raise subprocess.TimeoutExpired(cmd=cmd, timeout=1.0)

    status, _ = start.sync_git_repo(tmp_path, timeout_seconds=1.0, run=run_timeout, which=lambda name: "/usr/bin/git")
    assert status == "warning"


def test_startup_refresh_skips_during_pytest_and_when_disabled(monkeypatch, tmp_path):
    from src.api import match_refresh

    db_file = tmp_path / "football.db"
    db_file.write_text("", encoding="utf-8")
    monkeypatch.setattr(match_refresh, "DB_PATH", db_file)
    monkeypatch.setattr(match_refresh, "SEASONS", ["2026_27"])
    monkeypatch.setattr(match_refresh, "DEFAULT_SEASON", "2026_27")

    # Inside pytest, PYTEST_CURRENT_TEST is set -> startup auto-refresh must stay off.
    assert match_refresh.should_run_startup_refresh() is False

    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.setenv("PLM_AUTO_REFRESH_ON_STARTUP", "0")
    assert match_refresh.should_run_startup_refresh() is False

    monkeypatch.setenv("PLM_AUTO_REFRESH_ON_STARTUP", "1")
    assert match_refresh.should_run_startup_refresh() is True


def test_check_and_refresh_pending_on_startup_triggers_only_overdue_competitions(monkeypatch, tmp_path):
    from src.api import match_refresh

    db_file = tmp_path / "football.db"
    db_file.write_text("", encoding="utf-8")
    monkeypatch.setattr(match_refresh, "DB_PATH", db_file)
    monkeypatch.setattr(match_refresh, "SEASONS", ["2026_27"])

    pending_map = {
        "premier_league": [101, 102],
        "champions_league": [],
        "europa_league": [205],
    }
    started = []

    monkeypatch.setattr(
        match_refresh,
        "list_pending_matches",
        lambda season, competition: {"pending_match_ids": pending_map[competition], "count": len(pending_map[competition])},
    )
    monkeypatch.setattr(
        match_refresh,
        "start_batch_refresh_job",
        lambda season, competition, match_ids: (
            started.append((season, competition, list(match_ids))) or {"status": "completed", "already_running": False}
        ),
    )
    monkeypatch.setattr(match_refresh, "get_batch_refresh_status", lambda: {"status": "completed"})

    result = match_refresh.check_and_refresh_pending_on_startup(season="2026_27", poll_interval=0.01)
    assert result == {"skipped": False, "triggered": {"premier_league": 2, "europa_league": 1}}
    assert started == [("2026_27", "premier_league", [101, 102]), ("2026_27", "europa_league", [205])]

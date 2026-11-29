import logging

import pytest

from pkb import actions
from pkb.actions import apply
from pkb.rules import Alert

PID = 1234
TIDS = (1234, 1235, 1236)
CPU_ALERT = Alert("cpu", PID, "firefox", 95.0, 90, 0.0, 16.0)
MEM_ALERT = Alert("memory", None, None, 300, 400, 0.0, 16.0)


def cfg(enabled=True, dry_run=False, nice_value=10):
    return {"enabled": enabled, "dry_run": dry_run, "nice_value": nice_value}


@pytest.fixture
def proc(tmp_path):
    """Sahte /proc: /<pid>/comm ve /<pid>/task/<tid> klasörleri."""
    task = tmp_path / str(PID) / "task"
    task.mkdir(parents=True)
    (tmp_path / str(PID) / "comm").write_text("firefox\n")
    for tid in TIDS:
        (task / str(tid)).mkdir()
    return tmp_path


@pytest.fixture
def prio(monkeypatch):
    """Sahte getpriority/setpriority. Sözlük: tid -> nice değeri."""
    nices = {tid: 0 for tid in TIDS}

    def fake_get(which, tid):
        if tid not in nices:
            raise ProcessLookupError
        return nices[tid]

    def fake_set(which, tid, value):
        if tid not in nices:
            raise ProcessLookupError
        nices[tid] = value

    monkeypatch.setattr(actions.os, "getpriority", fake_get)
    monkeypatch.setattr(actions.os, "setpriority", fake_set)
    return nices


def test_disabled_does_nothing(proc, prio):
    assert apply(CPU_ALERT, cfg(enabled=False), proc) == 0
    assert set(prio.values()) == {0}


def test_memory_alert_is_skipped(proc, prio):
    assert apply(MEM_ALERT, cfg(), proc) == 0
    assert set(prio.values()) == {0}


def test_dry_run_only_logs(proc, prio, caplog):
    with caplog.at_level(logging.INFO, logger="pkb.actions"):
        assert apply(CPU_ALERT, cfg(dry_run=True), proc) == 0
    assert set(prio.values()) == {0}
    assert "[dry-run] firefox (PID 1234, 3 thread) önceliği 10 yapılırdı" in caplog.text


def test_lowers_priority_of_all_threads(proc, prio):
    assert apply(CPU_ALERT, cfg(), proc) == 3
    assert prio == {1234: 10, 1235: 10, 1236: 10}


def test_never_raises_priority(proc, prio):
    prio[1235] = 15  # bu thread zaten daha düşük öncelikte
    assert apply(CPU_ALERT, cfg(), proc) == 2
    assert prio[1235] == 15


def test_name_mismatch_does_nothing(proc, prio):
    (proc / str(PID) / "comm").write_text("bash\n")  # PID başka sürece geçmiş
    assert apply(CPU_ALERT, cfg(), proc) == 0
    assert set(prio.values()) == {0}


def test_process_gone_does_not_crash(tmp_path, prio):
    assert apply(CPU_ALERT, cfg(), tmp_path) == 0  # /proc/1234 yok


def test_thread_gone_continues_with_others(proc, prio):
    del prio[1235]  # bu thread bu arada bitti
    assert apply(CPU_ALERT, cfg(), proc) == 2
    assert prio == {1234: 10, 1236: 10}


def test_permission_error_does_not_crash(proc, monkeypatch, caplog):
    monkeypatch.setattr(actions.os, "getpriority", lambda which, tid: 0)

    def deny(which, tid, value):
        raise PermissionError

    monkeypatch.setattr(actions.os, "setpriority", deny)
    with caplog.at_level(logging.WARNING, logger="pkb.actions"):
        assert apply(CPU_ALERT, cfg(), proc) == 0
    assert "izin yok" in caplog.text

import copy
import logging
import signal

import pytest

from pkb import main as main_mod
from pkb.config import DEFAULTS
from pkb.main import JournalPrefixFormatter, _stderr_is_journal, handle_snapshot, main
from pkb.rules import RuleEngine

HOT = {100: {"name": "stress", "cpu_percent": 95.0, "rss_mb": 50.0, "uid": 1000}}
COLD = {100: {"name": "stress", "cpu_percent": 5.0, "rss_mb": 50.0, "uid": 1000}}


def snap(t, procs):
    return {"time": float(t), "mem_available_mb": 4000, "processes": procs}


@pytest.fixture
def calls(monkeypatch):
    """notify ve apply'ı sahteleriyle değiştirir; çağrıları kaydeder."""
    recorded = {"notify": [], "apply": []}
    monkeypatch.setattr(main_mod.notifier, "notify", lambda a: recorded["notify"].append(a))
    monkeypatch.setattr(
        main_mod.actions, "apply", lambda a, c: recorded["apply"].append((a, c))
    )
    return recorded


@pytest.fixture
def short_cfg():
    cfg = copy.deepcopy(DEFAULTS)
    cfg["cpu"]["duration_s"] = 2
    return cfg


# --- handle_snapshot ---

def test_handle_snapshot_notifies_and_applies(calls, short_cfg):
    engine = RuleEngine(short_cfg)
    handle_snapshot(snap(0, HOT), engine, short_cfg["actions"])
    alerts = handle_snapshot(snap(2, HOT), engine, short_cfg["actions"])
    assert len(alerts) == 1
    assert calls["notify"] == alerts
    assert calls["apply"] == [(alerts[0], short_cfg["actions"])]


def test_handle_snapshot_without_alerts_does_nothing(calls, short_cfg):
    engine = RuleEngine(short_cfg)
    for t in range(0, 10, 2):
        assert handle_snapshot(snap(t, COLD), engine, short_cfg["actions"]) == []
    assert calls == {"notify": [], "apply": []}


# --- main ---

class FakeCollector:
    """Gerçek /proc okumadan Collector.run'ı taklit eder."""

    instances = []
    script = []  # run() içinde sırayla çalıştırılacak fonksiyonlar

    def __init__(self):
        FakeCollector.instances.append(self)

    def run(self, interval, on_report, stop):
        self.interval, self.on_report, self.stop = interval, on_report, stop
        for step in FakeCollector.script:
            step(self)
        return 0


@pytest.fixture
def fake_env(monkeypatch, tmp_path):
    """main()'i sahte Collector, sahte sinyal kaydı ve geçici config ile çalıştırır."""
    FakeCollector.instances = []
    FakeCollector.script = []
    handlers = {}
    monkeypatch.setattr(main_mod, "Collector", FakeCollector)
    monkeypatch.setattr(main_mod, "to_rules_snapshot", lambda report: report)
    monkeypatch.setattr(main_mod.signal, "signal", lambda sig, h: handlers.__setitem__(sig, h))
    config = tmp_path / "pkb.yaml"
    config.write_text("interval_s: 3\ncpu:\n  duration_s: 2\n", encoding="utf-8")
    return {"handlers": handlers, "config": str(config)}


def test_main_runs_collector_with_configured_interval(fake_env):
    assert main(["--config", fake_env["config"]]) == 0
    [collector] = FakeCollector.instances
    assert collector.interval == 3


def test_main_wires_reports_to_notifier(fake_env, calls):
    FakeCollector.script = [
        lambda c: c.on_report(snap(0, HOT)),
        lambda c: c.on_report(snap(2, HOT)),
    ]
    assert main(["--config", fake_env["config"]]) == 0
    assert [a.name for a in calls["notify"]] == ["stress"]


def test_main_signal_sets_stop(fake_env):
    handlers = fake_env["handlers"]
    FakeCollector.script = [lambda c: handlers[signal.SIGTERM](signal.SIGTERM, None)]
    assert main(["--config", fake_env["config"]]) == 0
    assert set(handlers) == {signal.SIGTERM, signal.SIGINT}
    assert FakeCollector.instances[0].stop.is_set()


def test_main_config_error_returns_1(fake_env, tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("interval_s: -1\n", encoding="utf-8")
    assert main(["--config", str(bad)]) == 1
    assert FakeCollector.instances == []  # döngü hiç başlamadı


def test_main_missing_config_returns_1(fake_env, tmp_path):
    assert main(["--config", str(tmp_path / "yok.yaml")]) == 1


# --- journald önekleri ---

@pytest.mark.parametrize(
    "level, prefix",
    [
        (logging.CRITICAL, "<2>"),
        (logging.ERROR, "<3>"),
        (logging.WARNING, "<4>"),
        (logging.INFO, "<6>"),
        (logging.DEBUG, "<7>"),
    ],
)
def test_journal_prefix(level, prefix):
    record = logging.LogRecord("pkb", level, __file__, 1, "mesaj", None, None)
    assert JournalPrefixFormatter("%(message)s").format(record) == f"{prefix}mesaj"


def test_stderr_is_journal_without_env(monkeypatch):
    monkeypatch.delenv("JOURNAL_STREAM", raising=False)
    assert _stderr_is_journal() is False


def test_stderr_is_journal_matches_stderr(monkeypatch, tmp_path):
    f = open(tmp_path / "akış", "w")
    try:
        st = main_mod.os.fstat(f.fileno())
        monkeypatch.setattr(main_mod.sys, "stderr", f)
        monkeypatch.setenv("JOURNAL_STREAM", f"{st.st_dev}:{st.st_ino}")
        assert _stderr_is_journal() is True
        # Miras kalmış ama başka akışı gösteren değişken: önek eklenmemeli.
        monkeypatch.setenv("JOURNAL_STREAM", f"{st.st_dev}:{st.st_ino + 1}")
        assert _stderr_is_journal() is False
    finally:
        f.close()

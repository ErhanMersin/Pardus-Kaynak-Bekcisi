import copy

import pytest

from pkb.config import DEFAULTS
from pkb.rules import Alert, RuleEngine

# Varsayılanlar: CPU eşiği 90, süre 15 sn; bellek eşiği 400 MB, süre 15 sn; cooldown 60 sn.
HOT = {100: ("stress", 95.0)}
PLENTY_MB = 4000


def snap(t, procs=None, mem=PLENTY_MB):
    """Sahte snapshot. procs: {pid: (ad, cpu_yüzdesi)}"""
    return {
        "time": float(t),
        "mem_available_mb": mem,
        "processes": {
            pid: {"name": name, "cpu_percent": cpu, "rss_mb": 100.0, "uid": 1000}
            for pid, (name, cpu) in (procs or {}).items()
        },
    }


def alert_times(engine, times, procs=None, mem=PLENTY_MB):
    """Verilen zamanlarda aynı snapshot'ı besler, alarm zamanlarını döndürür."""
    result = []
    for t in times:
        result.extend(a.time for a in engine.evaluate(snap(t, procs, mem)))
    return result


@pytest.fixture
def engine():
    return RuleEngine(copy.deepcopy(DEFAULTS))


# --- CPU ---

def test_cpu_alarm_only_after_duration(engine):
    for t in range(0, 16, 2):  # 0..14: henüz 15 sn dolmadı
        assert engine.evaluate(snap(t, HOT)) == []
    assert engine.evaluate(snap(16, HOT)) == [
        Alert("cpu", 100, "stress", 95.0, 90, 0.0, 16.0)
    ]


def test_cpu_dip_resets_counter(engine):
    assert alert_times(engine, range(0, 12, 2), HOT) == []
    engine.evaluate(snap(12, {100: ("stress", 50.0)}))  # eşiğin altına indi
    assert alert_times(engine, range(14, 30, 2), HOT) == []  # 14+15=29'a kadar yok
    [alert] = engine.evaluate(snap(30, HOT))
    assert alert.since == 14.0


def test_cpu_exactly_at_threshold_does_not_alarm(engine):
    assert alert_times(engine, range(0, 40, 2), {100: ("stress", 90.0)}) == []


def test_cpu_cooldown_repeats_every_60s(engine):
    assert alert_times(engine, range(0, 140, 2), HOT) == [16.0, 76.0, 136.0]


def test_cpu_zero_cooldown_alarms_every_sample():
    cfg = copy.deepcopy(DEFAULTS)
    cfg["cooldown_s"] = 0
    assert alert_times(RuleEngine(cfg), range(0, 22, 2), HOT) == [16.0, 18.0, 20.0]


def test_cpu_whitelisted_process_never_alarms(engine):
    assert alert_times(engine, range(0, 40, 2), {1: ("Xorg", 100.0)}) == []


def test_cpu_processes_are_independent(engine):
    procs = {100: ("stress", 95.0), 200: ("make", 150.0)}
    for t in range(0, 16, 2):
        engine.evaluate(snap(t, procs))
    alerts = engine.evaluate(snap(16, procs))
    assert {(a.pid, a.name) for a in alerts} == {(100, "stress"), (200, "make")}


def test_cpu_pid_reuse_starts_fresh(engine):
    alert_times(engine, range(0, 12, 2), HOT)
    # Aynı PID artık başka bir süreç: eski sayaç devralınmamalı.
    reused = {100: ("make", 95.0)}
    assert alert_times(engine, range(12, 28, 2), reused) == []
    [alert] = engine.evaluate(snap(28, reused))
    assert (alert.name, alert.since) == ("make", 12.0)


def test_cpu_dead_process_is_forgotten(engine):
    assert alert_times(engine, range(0, 18, 2), HOT) == [16.0]
    engine.evaluate(snap(18))  # süreç kapandı
    assert engine._cpu_since == {} and engine._cpu_last_alert == {}
    # Aynı PID ve adla yeniden başlarsa sıfırdan sayılır, eski cooldown işlemez.
    assert alert_times(engine, range(20, 38, 2), HOT) == [36.0]


# --- Bellek ---

def test_memory_alarm_only_after_duration(engine):
    for t in range(0, 16, 2):
        assert engine.evaluate(snap(t, mem=300)) == []
    assert engine.evaluate(snap(16, mem=300)) == [
        Alert("memory", None, None, 300, 400, 0.0, 16.0)
    ]


def test_memory_exactly_at_minimum_does_not_alarm(engine):
    assert alert_times(engine, range(0, 40, 2), mem=400) == []


def test_memory_recovery_resets_counter(engine):
    assert alert_times(engine, range(0, 12, 2), mem=300) == []
    engine.evaluate(snap(12, mem=500))
    assert alert_times(engine, range(14, 30, 2), mem=300) == []
    [alert] = engine.evaluate(snap(30, mem=300))
    assert alert.since == 14.0


def test_memory_cooldown(engine):
    assert alert_times(engine, range(0, 80, 2), mem=300) == [16.0, 76.0]


def test_cpu_and_memory_together(engine):
    for t in range(0, 16, 2):
        engine.evaluate(snap(t, HOT, mem=300))
    kinds = [a.kind for a in engine.evaluate(snap(16, HOT, mem=300))]
    assert kinds == ["cpu", "memory"]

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
    # 14'teki ölçüm (12, 14] aralığının ortalaması: sayaç 12'den başlar, 12+15=27.
    assert alert_times(engine, range(14, 28, 2), HOT) == []
    [alert] = engine.evaluate(snap(28, HOT))
    assert alert.since == 12.0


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
    # Yeni süreç (10, 12] aralığında görüldü: sayacı 10'dan başlar, eskisinden (0) değil.
    assert alert_times(engine, range(12, 26, 2), reused) == []
    [alert] = engine.evaluate(snap(26, reused))
    assert (alert.name, alert.since) == ("make", 10.0)


def test_cpu_dead_process_is_forgotten(engine):
    assert alert_times(engine, range(0, 18, 2), HOT) == [16.0]
    engine.evaluate(snap(18))  # süreç kapandı
    assert engine._cpu_since == {} and engine._cpu_last_alert == {}
    # Aynı PID ve adla yeniden başlarsa sıfırdan sayılır (sayaç 18'den), eski cooldown işlemez.
    assert alert_times(engine, range(20, 38, 2), HOT) == [34.0]


def test_cpu_counter_starts_at_window_start(engine):
    # Erhan'ın ölçüm senaryosu, 1 sn aralıkla: yük 0.5 sn'de başlıyor.
    engine.evaluate(snap(0, {100: ("stress", 0.0)}))
    engine.evaluate(snap(1, {100: ("stress", 50.0)}))  # (0, 1] yarısı yüklü: eşik altı
    # (1, 2] tamamen yüklü: yük en geç 1. saniyeden beri var, sayaç 1'den başlar.
    assert alert_times(engine, range(2, 16), HOT) == []
    [alert] = engine.evaluate(snap(16, HOT))
    assert alert.since == 1.0
    # Gecikme: 16 - 0.5 = 15.5 sn; hedef duration_s + 2 = 17 sn.
    assert alert.time - 0.5 <= 15 + 2


def test_timer_jitter_does_not_delay_alarm(engine):
    # Gerçek ölçümde görülen durum: zaman damgaları milisaniyenin altında
    # sapıyor, 15 sn olması gereken fark 14.9998 çıkıyor.
    engine.evaluate(snap(0.50053, {100: ("stress", 0.0)}))
    assert alert_times(engine, [k + 0.5001 for k in range(1, 15)], HOT) == []
    [alert] = engine.evaluate(snap(15.50033, HOT))  # 15.50033 - 0.50053 = 14.9998
    assert alert.since == 0.50053


def test_timer_jitter_does_not_delay_cooldown(engine):
    assert alert_times(engine, range(0, 18, 2), HOT) == [16.0]
    # Cooldown 60 sn: 75.9998'de (16'dan 59.9998 sn sonra) tekrar alarm verilmeli.
    assert alert_times(engine, [74.0, 75.9998], HOT) == [75.9998]


def test_tolerance_never_fires_a_tick_early(engine):
    # Bir tur (1 sn) erken veya toleransın (0.1 sn) dışında kalan fark: alarm yok.
    engine.evaluate(snap(0, HOT))
    assert engine.evaluate(snap(14.0, HOT)) == []
    assert engine.evaluate(snap(14.85, HOT)) == []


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


def mem_alert(engine, procs):
    """Belleği 15+ sn düşük tutar, oluşan bellek alarmını döndürür.

    procs: {pid: (ad, rss_mb)}; CPU düşük tutulur ki yalnızca bellek alarmı olsun.
    """
    snapshot_procs = {
        pid: {"name": name, "cpu_percent": 1.0, "rss_mb": rss, "uid": 1000}
        for pid, (name, rss) in procs.items()
    }
    alerts = []
    for t in range(0, 18, 2):
        alerts += engine.evaluate({"time": float(t), "mem_available_mb": 300,
                                   "processes": snapshot_procs})
    [alert] = alerts
    return alert


def test_memory_alarm_names_top_process(engine):
    alert = mem_alert(engine, {1: ("stress-ng-vm", 3000.0), 2: ("bash", 5.0)})
    assert (alert.pid, alert.name, alert.rss_mb, alert.count, alert.group_rss_mb) == (
        1, "stress-ng-vm", 3000.0, 1, 3000.0
    )


def test_memory_alarm_picks_single_process_not_group(engine):
    # Gerçek ortamda görülen durum: 1.5 GB'lık tek süreç, toplamı daha büyük
    # (paylaşılan bellek yüzünden şişmiş) çok süreçli bir gruba kaybetmemeli.
    alert = mem_alert(engine, {
        1: ("python3", 1500.0),
        2: ("MainThread", 600.0), 3: ("MainThread", 570.0), 4: ("MainThread", 240.0),
        5: ("MainThread", 150.0),
    })
    assert (alert.pid, alert.name) == (1, "python3")


def test_memory_alarm_reports_same_name_group(engine):
    alert = mem_alert(engine, {1: ("firefox", 1100.0), 2: ("firefox", 300.0), 3: ("x", 500.0)})
    assert (alert.pid, alert.name, alert.rss_mb) == (1, "firefox", 1100.0)
    assert (alert.count, alert.group_rss_mb) == (2, 1400.0)


def test_memory_alarm_skips_whitelisted(engine):
    alert = mem_alert(engine, {1: ("Xorg", 5000.0), 2: ("firefox", 1000.0)})
    assert alert.name == "firefox"


def test_memory_alarm_without_candidates(engine):
    alert = mem_alert(engine, {1: ("Xorg", 5000.0)})
    assert (alert.pid, alert.name, alert.rss_mb, alert.count, alert.group_rss_mb) == (
        None, None, None, None, None
    )


def test_cpu_and_memory_together(engine):
    for t in range(0, 16, 2):
        engine.evaluate(snap(t, HOT, mem=300))
    kinds = [a.kind for a in engine.evaluate(snap(16, HOT, mem=300))]
    assert kinds == ["cpu", "memory"]

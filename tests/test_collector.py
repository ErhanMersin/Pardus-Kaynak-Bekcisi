"""pkb.collector birim testleri (sahte /proc ağacıyla, gerçek sisteme bağımsız)."""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from pkb.collector import (  # noqa: E402
    PF_KTHREAD,
    Collector,
    measure_self_usage,
    to_rules_snapshot,
    ParseError,
    parse_cpu_times,
    parse_loadavg,
    parse_meminfo,
    parse_pid_stat,
    parse_pressure,
    parse_statm,
)

MEMINFO = """\
MemTotal:        4000000 kB
MemFree:          500000 kB
MemAvailable:    1000000 kB
Buffers:          100000 kB
Cached:           600000 kB
SwapCached:            0 kB
SwapTotal:       2000000 kB
SwapFree:        1500000 kB
HugePages_Total:       0
"""

LOADAVG = "0.52 0.58 0.59 2/1234 5678\n"

PSI_FULL = """\
some avg10=1.50 avg60=0.80 avg300=0.25 total=123456
full avg10=0.50 avg60=0.10 avg300=0.05 total=6543
"""


def stat_line(pid, comm="bash", state="S", ppid=1, flags=4194560,
              utime=0, stime=0, threads=1, starttime=1000):
    # 52 alanlı gerçekçi bir /proc/[pid]/stat satırı üretir.
    fields = [str(pid), f"({comm})", state, str(ppid), str(pid), str(pid), "0", "-1",
              str(flags), "0", "0", "0", "0", str(utime), str(stime), "0", "0",
              "20", "0", str(threads), "0", str(starttime)]
    fields += ["0"] * (52 - len(fields))
    return " ".join(fields) + "\n"


def cpu_stat(user, system, idle):
    return (f"cpu  {user} 0 {system} {idle} 0 0 0 0 0 0\n"
            f"cpu0 {user} 0 {system} {idle} 0 0 0 0 0 0\n"
            "intr 0\nctxt 0\n")


class FakeProc:
    """tmp_path altında /proc benzeri bir dizin kurar."""

    def __init__(self, root):
        self.root = root
        self.write("meminfo", MEMINFO)
        self.write("loadavg", LOADAVG)
        self.write("stat", cpu_stat(0, 0, 0))

    def write(self, rel, content):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def add(self, pid, rss_pages=100, vms_pages=1000, **kw):
        self.write(f"{pid}/stat", stat_line(pid, **kw))
        self.write(f"{pid}/statm", f"{vms_pages} {rss_pages} 50 10 0 200 0\n")

    def remove(self, pid):
        d = self.root / str(pid)
        for f in d.iterdir():
            f.unlink()
        d.rmdir()


class FakeClock:
    def __init__(self, t=100.0):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def fake(tmp_path):
    return FakeProc(tmp_path)


def make_collector(fake, clock=None, **kw):
    kw.setdefault("clk_tck", 100)
    kw.setdefault("page_size", 4096)
    kw.setdefault("cpu_count", 4)
    return Collector(proc_root=str(fake.root), clock=clock or FakeClock(), **kw)


# --- ayrıştırıcılar ---------------------------------------------------------


def test_parse_pid_stat_basic():
    s = parse_pid_stat(stat_line(42, comm="firefox", state="R", ppid=7,
                                 utime=150, stime=50, threads=12, starttime=999))
    assert (s.pid, s.comm, s.state, s.ppid) == (42, "firefox", "R", 7)
    assert (s.utime, s.stime, s.num_threads, s.starttime) == (150, 50, 12, 999)
    assert not s.is_kernel_thread


@pytest.mark.parametrize("comm", ["Web Content", "a) (b", "(sd-pam)", ")"])
def test_parse_pid_stat_tricky_comm(comm):
    s = parse_pid_stat(stat_line(5, comm=comm, utime=7))
    assert s.comm == comm
    assert s.utime == 7


def test_parse_pid_stat_kernel_thread():
    s = parse_pid_stat(stat_line(2, comm="kthreadd", flags=PF_KTHREAD | 0x40))
    assert s.is_kernel_thread


@pytest.mark.parametrize("bad", ["", "12 bash S 1", "x (bash) S 1 2 3", "12 (bash) S " + "a " * 30])
def test_parse_pid_stat_invalid(bad):
    with pytest.raises(ParseError):
        parse_pid_stat(bad)


def test_parse_statm():
    assert parse_statm("1000 250 50 10 0 200 0\n") == (1000, 250)
    with pytest.raises(ParseError):
        parse_statm("12")


def test_parse_meminfo():
    m = parse_meminfo(MEMINFO)
    assert m.total == 4000000 * 1024
    assert m.available == 1000000 * 1024
    assert m.used == 3000000 * 1024
    assert m.used_percent == pytest.approx(75.0)
    assert m.swap_used == 500000 * 1024
    assert m.swap_used_percent == pytest.approx(25.0)


def test_parse_meminfo_without_memavailable():
    text = "\n".join(l for l in MEMINFO.splitlines() if not l.startswith("MemAvailable"))
    m = parse_meminfo(text)
    assert m.available == (500000 + 100000 + 600000) * 1024


def test_parse_meminfo_no_swap_and_missing_total():
    m = parse_meminfo("MemTotal: 1000 kB\nMemAvailable: 500 kB\n")
    assert m.swap_used_percent == 0.0
    with pytest.raises(ParseError):
        parse_meminfo("MemFree: 10 kB\n")


def test_parse_loadavg():
    l = parse_loadavg(LOADAVG)
    assert (l.load1, l.load5, l.load15) == (0.52, 0.58, 0.59)
    assert (l.running, l.total) == (2, 1234)
    with pytest.raises(ParseError):
        parse_loadavg("0.1 0.2")


def test_parse_pressure_some_and_full():
    p = parse_pressure(PSI_FULL)
    assert p.some.avg10 == 1.5 and p.some.total_us == 123456
    assert p.full is not None and p.full.avg60 == 0.1


def test_parse_pressure_some_only_and_invalid():
    p = parse_pressure("some avg10=0.00 avg60=0.00 avg300=0.00 total=0\n")
    assert p.full is None
    with pytest.raises(ParseError):
        parse_pressure("full avg10=0.00 avg60=0.00 avg300=0.00 total=0\n")
    with pytest.raises(ParseError):
        parse_pressure("some avg10=0.00\n")


def test_parse_cpu_times():
    t = parse_cpu_times("cpu  10 2 3 80 5 0 0 0 7 0\ncpu0 1 1 1 1 1 0 0 0\n")
    assert t.total == 10 + 2 + 3 + 80 + 5  # guest (7) dahil edilmez
    assert t.idle == 85
    with pytest.raises(ParseError):
        parse_cpu_times("intr 0\n")


# --- Collector --------------------------------------------------------------


def test_first_collect_has_zero_cpu(fake):
    fake.add(100, utime=500, rss_pages=256)
    r = make_collector(fake).collect()
    assert r.interval is None
    assert r.system.cpu_percent is None
    p = r.by_pid(100)
    assert p.cpu_percent == 0.0
    assert p.rss_bytes == 256 * 4096
    assert p.vms_bytes == 1000 * 4096
    assert p.mem_percent == pytest.approx(100.0 * 256 * 4096 / (4000000 * 1024))
    assert p.uid == os.getuid()


def test_cpu_percent_between_samples(fake):
    clock = FakeClock(100.0)
    c = make_collector(fake, clock)
    fake.add(100, comm="stress-ng", utime=0, stime=0)
    fake.add(200, comm="idle", utime=10, stime=10)
    fake.write("stat", cpu_stat(0, 0, 0))
    c.collect()

    clock.t = 102.0  # 2 saniye
    fake.add(100, comm="stress-ng", utime=150, stime=50)  # 200 tık = 2 s CPU
    fake.add(200, comm="idle", utime=10, stime=10)
    fake.write("stat", cpu_stat(150, 50, 600))  # 200 meşgul / 800 toplam
    r = c.collect()

    assert r.interval == pytest.approx(2.0)
    hog = r.by_pid(100)
    assert hog.cpu_percent == pytest.approx(100.0)
    assert hog.cpu_percent_normalized == pytest.approx(25.0)
    assert r.by_pid(200).cpu_percent == 0.0
    assert r.top_by_cpu(1)[0].pid == 100
    assert r.system.cpu_percent == pytest.approx(25.0)


def test_multithreaded_process_can_exceed_100(fake):
    clock = FakeClock(0.0)
    c = make_collector(fake, clock)
    fake.add(1, utime=0)
    c.collect()
    clock.t = 1.0
    fake.add(1, utime=300)  # 1 s içinde 3 s CPU
    assert c.collect().by_pid(1).cpu_percent == pytest.approx(300.0)


def test_pid_reuse_is_not_counted(fake):
    clock = FakeClock(0.0)
    c = make_collector(fake, clock)
    fake.add(300, utime=10, starttime=1000)
    c.collect()
    clock.t = 1.0
    fake.add(300, utime=5000, starttime=2000)  # aynı PID, yeni süreç
    assert c.collect().by_pid(300).cpu_percent == 0.0


def test_new_and_vanished_processes(fake):
    clock = FakeClock(0.0)
    c = make_collector(fake, clock)
    fake.add(1)
    fake.add(2)
    c.collect()
    clock.t = 1.0
    fake.remove(2)
    fake.add(3, utime=50)
    r = c.collect()
    assert {p.pid for p in r.processes} == {1, 3}
    assert r.by_pid(3).cpu_percent == 0.0  # önceki ölçüm yok


def test_process_disappearing_mid_read_is_skipped(fake):
    fake.add(1)
    fake.add(2)
    (fake.root / "2" / "statm").unlink()  # stat var, statm yok: yarış durumu
    fake.write("3/stat", "bozuk içerik")
    r = make_collector(fake).collect()
    assert [p.pid for p in r.processes] == [1]


def test_kernel_threads_filtered_by_default(fake):
    fake.add(1, comm="systemd")
    fake.add(2, comm="kthreadd", flags=PF_KTHREAD, rss_pages=0, vms_pages=0)
    assert [p.pid for p in make_collector(fake).collect().processes] == [1]
    r = make_collector(fake, include_kernel_threads=True).collect()
    assert r.by_pid(2).is_kernel_thread


def test_non_numeric_entries_ignored(fake):
    fake.add(10)
    fake.write("self/stat", stat_line(10))
    fake.write("sys/kernel/x", "")
    assert [p.pid for p in make_collector(fake).collect().processes] == [10]


def test_psi_missing_falls_back(fake):
    r = make_collector(fake).collect()
    assert r.system.pressure == {}
    assert not r.system.psi_available
    assert r.system.loadavg.load1 == 0.52


def test_psi_present(fake):
    fake.write("pressure/cpu", "some avg10=3.00 avg60=2.00 avg300=1.00 total=99\n")
    fake.write("pressure/memory", PSI_FULL)
    fake.write("pressure/io", "garbage\n")  # bozuk dosya atlanır
    r = make_collector(fake).collect()
    assert set(r.system.pressure) == {"cpu", "memory"}
    assert r.system.pressure["memory"].full.avg10 == 0.5
    assert r.system.psi_available


def test_top_by_memory(fake):
    fake.add(1, rss_pages=10)
    fake.add(2, rss_pages=500)
    fake.add(3, rss_pages=100)
    r = make_collector(fake).collect()
    assert [p.pid for p in r.top_by_memory(2)] == [2, 3]


def test_reset_forgets_previous(fake):
    clock = FakeClock(0.0)
    c = make_collector(fake, clock)
    fake.add(1, utime=0)
    c.collect()
    c.reset()
    clock.t = 1.0
    fake.add(1, utime=100)
    assert c.collect().by_pid(1).cpu_percent == 0.0


def test_non_increasing_clock_gives_no_interval(fake):
    clock = FakeClock(5.0)
    c = make_collector(fake, clock)
    fake.add(1, utime=0)
    c.collect()
    fake.add(1, utime=100)
    r = c.collect()  # saat ilerlemedi
    assert r.interval is None
    assert r.by_pid(1).cpu_percent == 0.0


# --- örnekleme döngüsü ------------------------------------------------------


class FakeStop:
    """threading.Event yerine: wait() gerçek bekleme yerine sahte saati ilerletir."""

    def __init__(self, clock, stop_after=None):
        self.clock = clock
        self.waits = []
        self.stop_after = stop_after
        self._set = False

    def is_set(self):
        return self._set

    def set(self):
        self._set = True

    def wait(self, timeout):
        self.waits.append(round(timeout, 6))
        self.clock.t += timeout
        if self.stop_after is not None and len(self.waits) >= self.stop_after:
            self._set = True
        return self._set


def test_run_calls_callback_at_fixed_interval(fake):
    clock = FakeClock(0.0)
    c = make_collector(fake, clock)
    fake.add(1)
    stop = FakeStop(clock)
    reports = []
    n = c.run(2.0, reports.append, stop, max_iterations=3)
    assert n == 3 and len(reports) == 3
    assert stop.waits == [2.0, 2.0, 2.0]
    assert [r.timestamp for r in reports] == [0.0, 2.0, 4.0]
    assert reports[0].interval is None and reports[1].interval == pytest.approx(2.0)


def test_run_skips_missed_ticks_when_slow(fake):
    clock = FakeClock(0.0)
    c = make_collector(fake, clock)
    stop = FakeStop(clock)

    def slow(_r):
        clock.t += 2.5  # 1 s aralıkla 2.5 s süren tur

    c.run(1.0, slow, stop, max_iterations=2)
    # Tur 0'da başladı, 2.5'te bitti: 1 ve 2 kaçırıldı, 3'e kadar 0.5 s beklenir.
    assert stop.waits[0] == pytest.approx(0.5)


def test_run_stops_on_event(fake):
    clock = FakeClock(0.0)
    c = make_collector(fake, clock)
    stop = FakeStop(clock, stop_after=2)
    assert c.run(1.0, lambda r: None, stop) == 2


def test_run_survives_errors(fake, caplog):
    clock = FakeClock(0.0)
    c = make_collector(fake, clock)
    calls = []

    def flaky(r):
        calls.append(r)
        if len(calls) == 1:
            raise RuntimeError("kural motoru hatası")

    (fake.root / "meminfo").unlink()
    stop = FakeStop(clock)
    # 1. tur: meminfo yok -> toplama hatası; sonra dosya geri gelir.
    orig_wait = stop.wait

    def wait(t):
        fake.write("meminfo", MEMINFO)
        return orig_wait(t)

    stop.wait = wait
    n = c.run(1.0, flaky, stop, max_iterations=3)
    assert len(calls) == 2  # ilk tur toplama hatası, ikinci tur geri çağırma hatası
    assert n == 1
    assert "örnekleme turu başarısız" in caplog.text


def test_run_rejects_bad_interval(fake):
    with pytest.raises(ValueError):
        make_collector(fake).run(0, lambda r: None, max_iterations=1)


@pytest.mark.skipif(not os.path.exists("/proc/self/stat"), reason="Linux /proc gerekli")
def test_measure_self_usage_smoke():
    u = measure_self_usage(duration=0.2, interval=0.1)
    assert u.iterations == 2
    assert u.rss_bytes > 0
    assert u.cpu_percent >= 0.0
    assert u.avg_collect_ms > 0.0


@pytest.mark.skipif(not os.path.exists("/proc/self/stat"), reason="Linux /proc gerekli")
def test_smoke_real_proc():
    c = Collector()
    c.collect()
    r = c.collect()
    assert r.system.meminfo.total > 0
    assert r.by_pid(os.getpid()) is not None


# --- rules.py arayüzü -------------------------------------------------------


def test_to_rules_snapshot_format(fake):
    clock = FakeClock(50.0)
    c = make_collector(fake, clock)
    fake.add(1234, comm="Web Content", utime=0, rss_pages=256)  # 1 MiB
    first = to_rules_snapshot(c.collect())
    assert first["processes"][1234]["cpu_percent"] == 0.0  # ilk tur

    clock.t = 52.0
    fake.add(1234, comm="Web Content", utime=200, rss_pages=256)
    snap = to_rules_snapshot(c.collect())

    assert set(snap) == {"time", "mem_available_mb", "processes"}
    assert isinstance(snap["time"], float) and snap["time"] == 52.0
    assert snap["mem_available_mb"] == 1000000 // 1024  # 1000000 kB -> 976 MiB
    assert isinstance(snap["mem_available_mb"], int)
    assert list(snap["processes"]) == [1234]
    assert isinstance(next(iter(snap["processes"])), int)
    info = snap["processes"][1234]
    assert info == {"name": "Web Content", "cpu_percent": 100.0, "rss_mb": 1.0,
                    "uid": os.getuid()}
    assert isinstance(info["uid"], int) and isinstance(info["rss_mb"], float)


def test_to_rules_snapshot_skips_unknown_uid(fake, monkeypatch):
    fake.add(1)
    fake.add(2)
    c = make_collector(fake)
    real_stat = os.stat

    def fake_stat(path, *a, **kw):
        if str(path).endswith("/2"):
            raise PermissionError
        return real_stat(path, *a, **kw)

    monkeypatch.setattr(os, "stat", fake_stat)
    snap = to_rules_snapshot(c.collect())
    assert list(snap["processes"]) == [1]


def test_to_rules_snapshot_works_with_rule_engine(fake):
    rules = pytest.importorskip("pkb.rules")
    config = pytest.importorskip("pkb.config")
    import copy

    cfg = copy.deepcopy(config.DEFAULTS)
    cfg["cpu"]["threshold_percent"] = 50
    cfg["cpu"]["duration_s"] = 2
    engine = rules.RuleEngine(cfg)
    clock = FakeClock(0.0)
    c = make_collector(fake, clock)
    alerts = []
    for i in range(4):
        clock.t = float(i)
        fake.add(77, comm="stress-ng", utime=100 * i)  # her saniye 1 s CPU = %100
        alerts += engine.evaluate(to_rules_snapshot(c.collect()))
    assert [(a.kind, a.pid, a.name) for a in alerts] == [("cpu", 77, "stress-ng")]

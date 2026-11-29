"""Pardus Kaynak Bekçisi: /proc tabanlı toplayıcı modül.

Bu modül psutil gibi üçüncü taraf kütüphaneler kullanmadan /proc dosya
sistemini doğrudan ayrıştırır ve kural motorunun (pkb.rules) kullanacağı
veri yapılarını üretir.

Okunan dosyalar:
    /proc/[pid]/stat     -> ad, durum, ppid, utime, stime, starttime, thread sayısı
    /proc/[pid]/statm    -> sanal bellek ve RSS (sayfa cinsinden)
    /proc/stat           -> sistem geneli CPU süreleri (toplam CPU yüzdesi için)
    /proc/meminfo        -> toplam / kullanılabilir bellek, takas
    /proc/loadavg        -> yük ortalamaları
    /proc/pressure/*     -> PSI (varsa; yoksa None)

Temel kullanım:

    from pkb.collector import Collector

    c = Collector()
    c.collect()                 # ilk çağrı: CPU yüzdeleri henüz 0.0 (referans yok)
    time.sleep(1)
    report = c.collect()        # artık süreç başına CPU yüzdesi anlamlı
    for p in report.top_by_cpu(5):
        print(p.pid, p.name, p.cpu_percent, p.rss_bytes)

CPU yüzdesi iki ardışık görüntü arasındaki farktan hesaplanır:

    cpu_percent = (Δ(utime + stime) / CLK_TCK) / Δt * 100

Bu değer top/htop ile aynı ölçektedir: tek çekirdeği tamamen kullanan süreç
%100, dört çekirdeği tamamen kullanan süreç %400 görünür. Çekirdek sayısına
bölünmüş değer için ProcessStats.cpu_percent_normalized kullanılabilir.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Optional

__all__ = [
    "ParseError",
    "ProcStat",
    "ProcSample",
    "ProcessStats",
    "MemInfo",
    "LoadAvg",
    "PressureLine",
    "Pressure",
    "CpuTimes",
    "SystemStats",
    "Snapshot",
    "Report",
    "Collector",
    "parse_pid_stat",
    "parse_statm",
    "parse_meminfo",
    "parse_loadavg",
    "parse_pressure",
    "parse_cpu_times",
    "SelfUsage",
    "to_rules_snapshot",
    "measure_self_usage",
]

log = logging.getLogger("pkb.collector")

# /proc/[pid]/stat "flags" alanındaki çekirdek iş parçacığı bayrağı (include/linux/sched.h)
PF_KTHREAD = 0x00200000

PSI_RESOURCES = ("cpu", "memory", "io")


class ParseError(ValueError):
    """/proc içeriği beklenen biçimde değilse fırlatılır."""


# ---------------------------------------------------------------------------
# Ham veri yapıları (tek bir okuma)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ProcStat:
    """/proc/[pid]/stat dosyasından ihtiyaç duyulan alanlar."""

    pid: int
    comm: str
    state: str
    ppid: int
    flags: int
    utime: int  # saat tıkı (clock tick)
    stime: int  # saat tıkı
    num_threads: int
    starttime: int  # açılıştan itibaren saat tıkı; PID yeniden kullanımını ayırt eder

    @property
    def is_kernel_thread(self) -> bool:
        return bool(self.flags & PF_KTHREAD)


@dataclass(frozen=True)
class ProcSample:
    """Bir sürecin tek bir andaki ham ölçümü."""

    stat: ProcStat
    vms_pages: int
    rss_pages: int
    uid: Optional[int]


@dataclass(frozen=True)
class MemInfo:
    """/proc/meminfo özeti. Tüm değerler bayt cinsindendir."""

    total: int
    available: int
    free: int
    buffers: int
    cached: int
    swap_total: int
    swap_free: int

    @property
    def used(self) -> int:
        return max(self.total - self.available, 0)

    @property
    def available_percent(self) -> float:
        return 100.0 * self.available / self.total if self.total else 0.0

    @property
    def used_percent(self) -> float:
        return 100.0 - self.available_percent if self.total else 0.0

    @property
    def swap_used(self) -> int:
        return max(self.swap_total - self.swap_free, 0)

    @property
    def swap_used_percent(self) -> float:
        return 100.0 * self.swap_used / self.swap_total if self.swap_total else 0.0


@dataclass(frozen=True)
class LoadAvg:
    """/proc/loadavg içeriği."""

    load1: float
    load5: float
    load15: float
    running: int
    total: int


@dataclass(frozen=True)
class PressureLine:
    """PSI dosyasındaki bir satır ("some" ya da "full")."""

    avg10: float
    avg60: float
    avg300: float
    total_us: int


@dataclass(frozen=True)
class Pressure:
    """/proc/pressure/<kaynak> içeriği. Çekirdek eski ise "full" olmayabilir."""

    some: PressureLine
    full: Optional[PressureLine] = None


@dataclass(frozen=True)
class CpuTimes:
    """/proc/stat içindeki toplam "cpu" satırı (saat tıkı)."""

    total: int
    idle: int  # idle + iowait


@dataclass(frozen=True)
class Snapshot:
    """Toplayıcının tek bir turda okuduğu ham veri."""

    timestamp: float  # monotonic saniye
    cpu_times: Optional[CpuTimes]
    meminfo: MemInfo
    loadavg: LoadAvg
    pressure: Dict[str, Pressure]
    processes: Dict[int, ProcSample]


# ---------------------------------------------------------------------------
# Türetilmiş veri yapıları (kural motoruna önerilen arayüz)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ProcessStats:
    """Kural motoruna verilen süreç bilgisi."""

    pid: int
    name: str
    state: str
    ppid: int
    uid: Optional[int]
    num_threads: int
    is_kernel_thread: bool
    cpu_percent: float  # top ölçeği: 1 çekirdek = %100
    cpu_percent_normalized: float  # tüm çekirdeklere göre: 0-100
    rss_bytes: int
    vms_bytes: int
    mem_percent: float  # toplam RAM'e oranla RSS


@dataclass(frozen=True)
class SystemStats:
    """Kural motoruna verilen sistem geneli göstergeler."""

    cpu_count: int
    cpu_percent: Optional[float]  # 0-100, ilk turda None
    meminfo: MemInfo
    loadavg: LoadAvg
    pressure: Dict[str, Pressure] = field(default_factory=dict)  # PSI yoksa boş

    @property
    def psi_available(self) -> bool:
        return bool(self.pressure)


@dataclass(frozen=True)
class Report:
    """Collector.collect() çıktısı: bir örnekleme turunun sonucu."""

    timestamp: float
    interval: Optional[float]  # önceki tura göre geçen süre (s), ilk turda None
    system: SystemStats
    processes: List[ProcessStats]

    def top_by_cpu(self, n: int = 5) -> List[ProcessStats]:
        return sorted(self.processes, key=lambda p: p.cpu_percent, reverse=True)[:n]

    def top_by_memory(self, n: int = 5) -> List[ProcessStats]:
        return sorted(self.processes, key=lambda p: p.rss_bytes, reverse=True)[:n]

    def by_pid(self, pid: int) -> Optional[ProcessStats]:
        for p in self.processes:
            if p.pid == pid:
                return p
        return None


MIB = 1024 * 1024


def to_rules_snapshot(report: Report) -> dict:
    """Report'u pkb.rules.RuleEngine.evaluate()'in beklediği sözlüğe çevirir.

    {
        "time": float,              # time.monotonic() (Report.timestamp)
        "mem_available_mb": int,    # MemAvailable, MiB (1024*1024), aşağı yuvarlanır
        "processes": {
            pid (int): {"name": str, "cpu_percent": float, "rss_mb": float, "uid": int},
        },
    }

    - name: /proc/[pid]/stat comm alanı (parantezsiz; çekirdek en fazla 15 karakter tutar).
    - cpu_percent: top ölçeği (%100 = bir çekirdek); ilk turda 0.0.
    - uid okunamayan (None) süreçler atlanır, çünkü kural motoru int bekler.
    """
    processes = {}
    for p in report.processes:
        if p.uid is None:
            continue
        processes[int(p.pid)] = {
            "name": p.name,
            "cpu_percent": float(p.cpu_percent),
            "rss_mb": p.rss_bytes / MIB,
            "uid": int(p.uid),
        }
    return {
        "time": float(report.timestamp),
        "mem_available_mb": int(report.system.meminfo.available // MIB),
        "processes": processes,
    }


# ---------------------------------------------------------------------------
# Ayrıştırıcılar (saf fonksiyonlar; metin alır, veri yapısı döndürür)
# ---------------------------------------------------------------------------


def parse_pid_stat(text: str) -> ProcStat:
    """/proc/[pid]/stat içeriğini ayrıştırır.

    Süreç adı (comm) parantez içindedir ve boşluk ya da parantez içerebilir,
    bu yüzden adın sonu son ')' karakteriyle bulunur.
    """
    text = text.strip()
    lpar = text.find("(")
    rpar = text.rfind(")")
    if lpar < 0 or rpar < lpar:
        raise ParseError("stat: süreç adı parantezleri bulunamadı")
    try:
        pid = int(text[:lpar].strip())
    except ValueError as e:
        raise ParseError(f"stat: geçersiz pid: {e}") from e
    comm = text[lpar + 1 : rpar]
    rest = text[rpar + 1 :].split()
    # rest[0] = alan 3 (state); alan N -> rest[N - 3]
    if len(rest) < 20:
        raise ParseError(f"stat: beklenenden az alan ({len(rest) + 2})")
    try:
        return ProcStat(
            pid=pid,
            comm=comm,
            state=rest[0],
            ppid=int(rest[1]),  # alan 4
            flags=int(rest[6]),  # alan 9
            utime=int(rest[11]),  # alan 14
            stime=int(rest[12]),  # alan 15
            num_threads=int(rest[17]),  # alan 20
            starttime=int(rest[19]),  # alan 22
        )
    except ValueError as e:
        raise ParseError(f"stat: sayısal alan okunamadı: {e}") from e


def parse_statm(text: str) -> tuple:
    """/proc/[pid]/statm içeriğinden (vms_pages, rss_pages) döndürür."""
    parts = text.split()
    if len(parts) < 2:
        raise ParseError("statm: en az iki alan bekleniyordu")
    try:
        return int(parts[0]), int(parts[1])
    except ValueError as e:
        raise ParseError(f"statm: {e}") from e


def parse_meminfo(text: str) -> MemInfo:
    """/proc/meminfo içeriğini ayrıştırır (kB -> bayt).

    MemAvailable 3.14 öncesi çekirdeklerde yoktur; bu durumda
    MemFree + Buffers + Cached yaklaşık değeri kullanılır.
    """
    values: Dict[str, int] = {}
    for line in text.splitlines():
        key, sep, rest = line.partition(":")
        if not sep:
            continue
        parts = rest.split()
        if not parts:
            continue
        try:
            num = int(parts[0])
        except ValueError:
            continue
        unit = parts[1].lower() if len(parts) > 1 else ""
        values[key.strip()] = num * 1024 if unit == "kb" else num

    if "MemTotal" not in values:
        raise ParseError("meminfo: MemTotal bulunamadı")
    free = values.get("MemFree", 0)
    buffers = values.get("Buffers", 0)
    cached = values.get("Cached", 0)
    available = values.get("MemAvailable", free + buffers + cached)
    return MemInfo(
        total=values["MemTotal"],
        available=available,
        free=free,
        buffers=buffers,
        cached=cached,
        swap_total=values.get("SwapTotal", 0),
        swap_free=values.get("SwapFree", 0),
    )


def parse_loadavg(text: str) -> LoadAvg:
    """/proc/loadavg içeriğini ayrıştırır: "0.52 0.58 0.59 2/1234 5678"."""
    parts = text.split()
    if len(parts) < 4 or "/" not in parts[3]:
        raise ParseError("loadavg: beklenmeyen biçim")
    try:
        running, total = parts[3].split("/", 1)
        return LoadAvg(
            load1=float(parts[0]),
            load5=float(parts[1]),
            load15=float(parts[2]),
            running=int(running),
            total=int(total),
        )
    except ValueError as e:
        raise ParseError(f"loadavg: {e}") from e


def _parse_pressure_line(fields: Iterable[str]) -> PressureLine:
    kv = {}
    for f in fields:
        k, sep, v = f.partition("=")
        if sep:
            kv[k] = v
    try:
        return PressureLine(
            avg10=float(kv["avg10"]),
            avg60=float(kv["avg60"]),
            avg300=float(kv["avg300"]),
            total_us=int(kv["total"]),
        )
    except (KeyError, ValueError) as e:
        raise ParseError(f"pressure: eksik ya da geçersiz alan: {e}") from e


def parse_pressure(text: str) -> Pressure:
    """/proc/pressure/{cpu,memory,io} içeriğini ayrıştırır.

    some avg10=0.00 avg60=0.00 avg300=0.00 total=0
    full avg10=0.00 avg60=0.00 avg300=0.00 total=0
    """
    some = full = None
    for line in text.splitlines():
        parts = line.split()
        if not parts:
            continue
        if parts[0] == "some":
            some = _parse_pressure_line(parts[1:])
        elif parts[0] == "full":
            full = _parse_pressure_line(parts[1:])
    if some is None:
        raise ParseError("pressure: 'some' satırı bulunamadı")
    return Pressure(some=some, full=full)


def parse_cpu_times(text: str) -> CpuTimes:
    """/proc/stat içindeki toplam "cpu " satırını ayrıştırır.

    Toplam süreye guest/guest_nice eklenmez; çekirdek bunları zaten
    user/nice içine sayar.
    """
    for line in text.splitlines():
        if line.startswith("cpu "):
            try:
                nums = [int(x) for x in line.split()[1:]]
            except ValueError as e:
                raise ParseError(f"stat: {e}") from e
            if len(nums) < 4:
                raise ParseError("stat: cpu satırında az alan")
            base = nums[:8]  # user nice system idle iowait irq softirq steal
            idle = nums[3] + (nums[4] if len(nums) > 4 else 0)
            return CpuTimes(total=sum(base), idle=idle)
    raise ParseError("stat: 'cpu' satırı bulunamadı")


# ---------------------------------------------------------------------------
# Toplayıcı
# ---------------------------------------------------------------------------


def _sysconf(name: str, default: int) -> int:
    try:
        value = os.sysconf(name)
        return value if value > 0 else default
    except (ValueError, OSError, AttributeError):
        return default


class Collector:
    """/proc'tan periyodik görüntü alır ve süreç başına oranları hesaplar.

    Parametreler testlerde sahte /proc dizini ve saat kullanmak için
    değiştirilebilir.
    """

    def __init__(
        self,
        proc_root: str = "/proc",
        clock: Callable[[], float] = time.monotonic,
        clk_tck: Optional[int] = None,
        page_size: Optional[int] = None,
        cpu_count: Optional[int] = None,
        include_kernel_threads: bool = False,
    ) -> None:
        self.proc_root = proc_root
        self.clock = clock
        self.clk_tck = clk_tck or _sysconf("SC_CLK_TCK", 100)
        self.page_size = page_size or _sysconf("SC_PAGE_SIZE", 4096)
        self.cpu_count = cpu_count or os.cpu_count() or 1
        self.include_kernel_threads = include_kernel_threads
        self._previous: Optional[Snapshot] = None

    # --- dosya okuma yardımcıları -----------------------------------------

    def _path(self, *parts: str) -> str:
        return self.proc_root + "/" + "/".join(parts)

    def _read(self, *parts: str) -> str:
        # open() yerine os.open/os.read: her turda yüzlerce küçük dosya
        # okunduğu için metin katmanının maliyeti servis yüküne belirgin ekler.
        fd = os.open(self._path(*parts), os.O_RDONLY | os.O_CLOEXEC)
        try:
            chunks = []
            while True:
                b = os.read(fd, 4096)
                if not b:
                    break
                chunks.append(b)
        finally:
            os.close(fd)
        return b"".join(chunks).decode("utf-8", "replace")

    def _list_pids(self) -> List[int]:
        try:
            names = os.listdir(self.proc_root)
        except OSError:
            return []
        return sorted(int(n) for n in names if n.isdigit())

    # --- okuma ---------------------------------------------------------------

    def read_process(self, pid: int) -> Optional[ProcSample]:
        """Tek bir sürecin ham verisini okur. Süreç kaybolmuşsa None döner."""
        try:
            stat = parse_pid_stat(self._read(str(pid), "stat"))
            vms, rss = parse_statm(self._read(str(pid), "statm"))
            try:
                uid: Optional[int] = os.stat(self._path(str(pid))).st_uid
            except OSError:
                uid = None
        except (OSError, ParseError):
            # Süreç okuma sırasında sonlandı (FileNotFoundError /
            # ProcessLookupError), erişim yok ya da içerik bozuk: atla.
            return None
        return ProcSample(stat=stat, vms_pages=vms, rss_pages=rss, uid=uid)

    def read_pressure(self) -> Dict[str, Pressure]:
        """PSI verisini okur; çekirdek desteklemiyorsa boş sözlük döner."""
        result: Dict[str, Pressure] = {}
        for res in PSI_RESOURCES:
            try:
                result[res] = parse_pressure(self._read("pressure", res))
            except (OSError, ParseError):
                continue
        return result

    def read_cpu_times(self) -> Optional[CpuTimes]:
        try:
            return parse_cpu_times(self._read("stat"))
        except (OSError, ParseError):
            return None

    def sample(self) -> Snapshot:
        """Tek bir ham görüntü alır (oran hesaplamaz)."""
        timestamp = self.clock()
        processes: Dict[int, ProcSample] = {}
        for pid in self._list_pids():
            s = self.read_process(pid)
            if s is None:
                continue
            if s.stat.is_kernel_thread and not self.include_kernel_threads:
                continue
            processes[pid] = s
        return Snapshot(
            timestamp=timestamp,
            cpu_times=self.read_cpu_times(),
            meminfo=parse_meminfo(self._read("meminfo")),
            loadavg=parse_loadavg(self._read("loadavg")),
            pressure=self.read_pressure(),
            processes=processes,
        )

    # --- hesaplama -----------------------------------------------------------

    def compute(self, prev: Optional[Snapshot], curr: Snapshot) -> Report:
        """İki görüntüden Report üretir. prev None ise CPU yüzdeleri 0.0'dır."""
        interval: Optional[float] = None
        if prev is not None:
            dt = curr.timestamp - prev.timestamp
            interval = dt if dt > 0 else None

        total_mem = curr.meminfo.total
        procs: List[ProcessStats] = []
        for pid, s in curr.processes.items():
            cpu = 0.0
            if interval is not None:
                old = prev.processes.get(pid) if prev else None
                # starttime farklıysa aynı PID'i yeni bir süreç almıştır.
                if old is not None and old.stat.starttime == s.stat.starttime:
                    dticks = (s.stat.utime + s.stat.stime) - (
                        old.stat.utime + old.stat.stime
                    )
                    if dticks > 0:
                        cpu = 100.0 * (dticks / self.clk_tck) / interval
            rss = s.rss_pages * self.page_size
            procs.append(
                ProcessStats(
                    pid=pid,
                    name=s.stat.comm,
                    state=s.stat.state,
                    ppid=s.stat.ppid,
                    uid=s.uid,
                    num_threads=s.stat.num_threads,
                    is_kernel_thread=s.stat.is_kernel_thread,
                    cpu_percent=cpu,
                    cpu_percent_normalized=cpu / self.cpu_count,
                    rss_bytes=rss,
                    vms_bytes=s.vms_pages * self.page_size,
                    mem_percent=100.0 * rss / total_mem if total_mem else 0.0,
                )
            )

        sys_cpu: Optional[float] = None
        if prev is not None and prev.cpu_times and curr.cpu_times:
            dtotal = curr.cpu_times.total - prev.cpu_times.total
            didle = curr.cpu_times.idle - prev.cpu_times.idle
            if dtotal > 0:
                sys_cpu = max(0.0, min(100.0, 100.0 * (dtotal - didle) / dtotal))

        return Report(
            timestamp=curr.timestamp,
            interval=interval,
            system=SystemStats(
                cpu_count=self.cpu_count,
                cpu_percent=sys_cpu,
                meminfo=curr.meminfo,
                loadavg=curr.loadavg,
                pressure=curr.pressure,
            ),
            processes=procs,
        )

    def collect(self) -> Report:
        """Yeni görüntü alır, bir öncekine göre Report döndürür ve durumu saklar."""
        curr = self.sample()
        report = self.compute(self._previous, curr)
        self._previous = curr
        return report

    def reset(self) -> None:
        """Önceki görüntüyü unutur (ör. uzun bir duraklamadan sonra)."""
        self._previous = None

    # --- örnekleme döngüsü ---------------------------------------------------

    def run(
        self,
        interval: float,
        on_report: Callable[[Report], None],
        stop: Optional[threading.Event] = None,
        max_iterations: Optional[int] = None,
    ) -> int:
        """Her ``interval`` saniyede bir collect() çağırıp sonucu ``on_report``'a verir.

        - Zamanlama sabit adımlıdır: bir tur uzun sürerse sonraki tur kaymaz,
          kaçırılan turlar atlanır (yük altında birikme olmaz).
        - ``stop`` olayı set edildiğinde (ör. systemd SIGTERM gönderdiğinde)
          bekleme hemen kesilir ve döngü biter.
        - Toplama ya da geri çağırma sırasında oluşan hata günlüğe yazılır,
          döngü devam eder; servis tek bir hatalı turda çökmez.

        Döndürdüğü değer başarıyla tamamlanan tur sayısıdır.
        """
        if interval <= 0:
            raise ValueError("interval pozitif olmalı")
        stop = stop or threading.Event()
        done = 0
        iteration = 0
        next_at = self.clock()
        while not stop.is_set():
            if max_iterations is not None and iteration >= max_iterations:
                break
            iteration += 1
            try:
                report = self.collect()
                on_report(report)
                done += 1
            except Exception:  # noqa: BLE001 - servis döngüsü ayakta kalmalı
                log.exception("örnekleme turu başarısız")
            next_at += interval
            now = self.clock()
            if now > next_at:
                # Geride kaldık: kaçırılan turları atla, bir sonraki ızgara noktasına hizala.
                missed = int((now - next_at) // interval) + 1
                next_at += missed * interval
            if stop.wait(max(0.0, next_at - now)):
                break
        return done


# ---------------------------------------------------------------------------
# Servis yükü ölçümü (başarı ölçütü: boşta CPU < %1, bellek < 30 MB)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SelfUsage:
    """Toplayıcı sürecinin kendi kaynak kullanımı (/proc/self üzerinden)."""

    duration: float
    iterations: int
    cpu_percent: float  # ölçüm süresince ortalama
    rss_bytes: int  # ölçüm sonundaki RSS
    peak_rss_bytes: int  # /proc/self/status VmHWM
    avg_collect_ms: float


def _read_self(collector: Collector) -> tuple:
    with open("/proc/self/stat", encoding="utf-8") as f:
        st = parse_pid_stat(f.read())
    with open("/proc/self/statm", encoding="utf-8") as f:
        _, rss = parse_statm(f.read())
    hwm = 0
    try:
        with open("/proc/self/status", encoding="utf-8") as f:
            for line in f:
                if line.startswith("VmHWM:"):
                    hwm = int(line.split()[1]) * 1024
                    break
    except (OSError, ValueError, IndexError):
        pass
    return st.utime + st.stime, rss * collector.page_size, hwm


def measure_self_usage(
    duration: float = 30.0, interval: float = 1.0, collector: Optional[Collector] = None
) -> SelfUsage:
    """Toplayıcıyı ``duration`` saniye çalıştırıp kendi CPU ve bellek maliyetini ölçer."""
    c = collector or Collector()
    times: List[float] = []

    def on_report(_r: Report) -> None:
        pass

    def timed_collect(orig=c.collect):
        t0 = time.perf_counter()
        r = orig()
        times.append(time.perf_counter() - t0)
        return r

    c.collect = timed_collect  # type: ignore[method-assign]
    ticks0, _, _ = _read_self(c)
    t0 = time.monotonic()
    n = c.run(interval, on_report, max_iterations=max(1, int(duration / interval)))
    elapsed = time.monotonic() - t0
    ticks1, rss, hwm = _read_self(c)
    del c.collect
    cpu = 100.0 * ((ticks1 - ticks0) / c.clk_tck) / elapsed if elapsed > 0 else 0.0
    return SelfUsage(
        duration=elapsed,
        iterations=n,
        cpu_percent=cpu,
        rss_bytes=rss,
        peak_rss_bytes=hwm,
        avg_collect_ms=1000.0 * sum(times) / len(times) if times else 0.0,
    )


def _main(argv: Optional[List[str]] = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(
        prog="python3 -m pkb.collector", description="PKB toplayıcısını elle dener."
    )
    ap.add_argument("-i", "--interval", type=float, default=1.0, help="örnekleme aralığı (s)")
    ap.add_argument("-n", "--count", type=int, default=2, help="tur sayısı (0 = sonsuz)")
    ap.add_argument("-t", "--top", type=int, default=5, help="gösterilecek süreç sayısı")
    ap.add_argument(
        "--bench", type=float, metavar="SANİYE", help="toplayıcının kendi yükünü ölç ve çık"
    )
    args = ap.parse_args(argv)

    if args.bench:
        u = measure_self_usage(args.bench, args.interval)
        print(
            f"{u.iterations} tur / {u.duration:.1f} s | CPU %{u.cpu_percent:.2f} "
            f"| RSS {u.rss_bytes / 2**20:.1f} MiB (tepe {u.peak_rss_bytes / 2**20:.1f} MiB) "
            f"| tur başına {u.avg_collect_ms:.1f} ms"
        )
        ok = u.cpu_percent < 1.0 and max(u.rss_bytes, u.peak_rss_bytes) < 30 * 2**20
        print("başarı ölçütü (CPU < %1, bellek < 30 MB):", "SAĞLANDI" if ok else "SAĞLANMADI")
        return 0 if ok else 1

    def show(r: Report) -> None:
        if r.interval is None:
            return  # ilk tur yalnızca referans
        m = r.system.meminfo
        print(
            f"CPU %{r.system.cpu_percent or 0:.1f} | bellek %{m.used_percent:.1f} "
            f"(kullanılabilir {m.available / 2**30:.2f} GiB) | yük {r.system.loadavg.load1:.2f} "
            f"| PSI {'var' if r.system.psi_available else 'yok'}"
        )
        for p in r.top_by_cpu(args.top):
            print(
                f"{p.pid:>7} {p.name:<16} %{p.cpu_percent:6.1f} "
                f"{p.rss_bytes / 2**20:8.1f} MiB"
            )
        print()

    stop = threading.Event()
    try:
        Collector().run(args.interval, show, stop, max_iterations=args.count or None)
    except KeyboardInterrupt:
        stop.set()
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())

# Toplayıcı modül (`pkb/collector.py`)

Sorumlu: Delfin Kütükcü. Bu belge üç amaca hizmet eder: 1. haftanın "/proc formatları" araştırma notu, modülün kullanım kılavuzu ve son rapordaki "Toplayıcı" bölümünün taslağı.

## 1. Görev

Proje önerisindeki tanım: `/proc/[pid]/stat`, `/proc/[pid]/statm`, `/proc/meminfo`, `/proc/loadavg` ve (varsa) `/proc/pressure/*` dosyalarının ayrıştırılması; örnekleme döngüsü; CPU yüzdesi ve bellek kullanımı hesabı; bu modül için birim testleri.

| Alt görev | Durum | Nerede |
|---|---|---|
| /proc ayrıştırıcıları | tamam | `parse_*` fonksiyonları |
| Örnekleme döngüsü | tamam | `Collector.run()` |
| CPU yüzdesi ve bellek hesabı | tamam | `Collector.compute()` |
| Birim testleri | tamam (41 test) | `tests/test_collector.py` |
| Servis yükü ölçümü (başarı ölçütü) | tamam | `python3 -m pkb.collector --bench 60` |

## 2. /proc formatları (araştırma notu)

Kaynak: `man 5 proc`, `Documentation/filesystems/proc.rst` ve `Documentation/accounting/psi.rst` (Linux çekirdeği).

### `/proc/[pid]/stat`

Tek satır, boşlukla ayrılmış 52 alan. Örnek:

```
4821 (cc1plus) R 4790 4790 3120 34816 4790 4194304 98231 0 0 0 1532 87 0 0 20 0 1 0 245310 2147483648 489001 ...
```

Kullandığımız alanlar (1'den sayılır):

| No | Ad | Anlamı |
|---|---|---|
| 1 | pid | süreç kimliği |
| 2 | comm | yürütülebilir dosya adı, parantez içinde, en fazla 15 karakter |
| 3 | state | R çalışıyor, S uyuyor, D kesintisiz bekleme (çoğu zaman G/Ç), Z zombi, T durdurulmuş, I boşta çekirdek iş parçacığı |
| 4 | ppid | ebeveyn süreç |
| 9 | flags | `PF_*` bayrakları; `PF_KTHREAD = 0x00200000` çekirdek iş parçacığını gösterir |
| 14 | utime | kullanıcı kipinde geçen süre, saat tıkı cinsinden |
| 15 | stime | çekirdek kipinde geçen süre, saat tıkı cinsinden |
| 20 | num_threads | iş parçacığı sayısı |
| 22 | starttime | sürecin açılıştan bu yana başladığı an, saat tıkı cinsinden |

Tuzaklar:

- **comm boşluk ve parantez içerebilir.** Örneğin Firefox'un `Web Content` süreci ya da `a) (b` gibi bir ad. Satırı doğrudan `split()` ile bölmek alanları kaydırır. Bu yüzden ad, ilk `(` ile **son** `)` arasından alınır, kalan alanlar son `)` sonrasından bölünür.
- Saat tıkı (`CLK_TCK`) neredeyse her zaman 100'dür, ama sabit yazılmaz: `os.sysconf("SC_CLK_TCK")` ile okunur.
- **PID yeniden kullanımı:** Bir süreç ölüp aynı PID'i yeni bir süreç alırsa utime farkı anlamsız olur. `starttime` değişmişse farklı süreç kabul edilir.
- Okuma sırasında süreç sonlanabilir (`FileNotFoundError`, `ProcessLookupError`) ya da başka kullanıcının süreci için izin olmayabilir. Bu süreçler o turda atlanır.

### `/proc/[pid]/statm`

`size resident shared text lib data dt`, hepsi **sayfa** cinsinden. Kullandığımız: `size` (sanal bellek, VMS) ve `resident` (RSS). Bayta çevirmek için `os.sysconf("SC_PAGE_SIZE")` (genelde 4096) ile çarpılır. `status` dosyasındaki `VmRSS` ile aynı bilgiyi verir ama ayrıştırması çok daha ucuzdur.

### `/proc/stat`

İlk satır (`cpu  user nice system idle iowait irq softirq steal guest guest_nice`) tüm çekirdeklerin toplamıdır. Sistem geneli CPU yüzdesi iki ölçüm arasındaki farktan hesaplanır: `meşgul = Δtoplam − Δ(idle + iowait)`. `guest` ve `guest_nice` çekirdek tarafından zaten `user`/`nice` içine sayıldığı için toplama eklenmez.

### `/proc/meminfo`

`Anahtar: değer kB` satırları. Kullandığımız: `MemTotal`, `MemFree`, `MemAvailable`, `Buffers`, `Cached`, `SwapTotal`, `SwapFree`.

- **Bellek baskısı için doğru gösterge `MemAvailable`'dır**, `MemFree` değil. Linux boş belleği önbelleğe verdiği için `MemFree` normal durumda bile küçük görünür. `MemAvailable`, takasa düşmeden yeni uygulamalara verilebilecek belleğin çekirdek tahminidir.
- `MemAvailable` 3.14 öncesi çekirdeklerde yoktur. Bu durumda `MemFree + Buffers + Cached` yaklaşık değeri kullanılır (Pardus 25 için gerekmez, yine de güvenli tarafta kalıyoruz).

### `/proc/loadavg`

`0.52 0.58 0.59 2/1234 5678`: 1, 5 ve 15 dakikalık yük ortalaması, çalışabilir/toplam iş parçacığı, son PID. Linux'ta yük ortalaması D durumundaki (G/Ç bekleyen) görevleri de sayar, bu yüzden yalnızca CPU göstergesi değildir. Çekirdek sayısıyla birlikte yorumlanmalıdır.

### `/proc/pressure/{cpu,memory,io}` (PSI)

```
some avg10=1.50 avg60=0.80 avg300=0.25 total=123456
full avg10=0.50 avg60=0.10 avg300=0.05 total=6543
```

- `some`: en az bir görevin bu kaynağı beklerken geçirdiği zaman yüzdesi. `full`: tüm görevlerin aynı anda beklediği zaman yüzdesi. `total` mikrosaniye cinsinden birikimli süredir.
- Linux 4.20 ile geldi. `CONFIG_PSI` kapalıysa ya da `psi=0` ile açılmışsa dosyalar yoktur. Eski çekirdeklerde `cpu` dosyasında `full` satırı bulunmaz.
- Önerideki risk tablosuna uygun olarak PSI isteğe bağlıdır: dosya yoksa ya da bozuksa `SystemStats.pressure` boş döner, `meminfo` ve `loadavg` ile çalışmaya devam edilir.

## 3. Hesaplamalar

**Süreç başına CPU yüzdesi** (top/htop ile aynı ölçek):

```
cpu_percent = (Δ(utime + stime) / CLK_TCK) / Δt × 100
```

`Δt` monoton saatle (`time.monotonic`) ölçülür. Böylece sistem saati değişse bile hesap bozulmaz. Tek çekirdeği tamamen kullanan süreç %100, dört iş parçacığıyla dört çekirdeği dolduran süreç %400 görünür. Tüm makineye göre 0–100 arası değer için `cpu_percent_normalized = cpu_percent / çekirdek_sayısı` kullanılır. İlk turda karşılaştırılacak önceki ölçüm olmadığından tüm değerler 0'dır.

**Bellek:** `rss_bytes = resident × sayfa_boyutu`, `mem_percent = rss_bytes / MemTotal × 100`. Sistem geneli için `used = MemTotal − MemAvailable`.

## 4. Kural motoruna arayüz

Her örnekleme turunda bir `Report` üretilir. Tüm sınıflar değiştirilemez (`frozen`) dataclass'tır, bellek değerleri bayt cinsindendir.

```python
from pkb.collector import Collector

def kurallari_isle(report):          # rules modülü burayı sağlar
    for p in report.top_by_cpu(5):
        ...

stop = threading.Event()             # SIGTERM gelince stop.set()
Collector().run(interval=1.0, on_report=kurallari_isle, stop=stop)
```

| Alan | Tür | Açıklama |
|---|---|---|
| `report.timestamp` | float | monoton saniye; süreklilik ("N saniye boyunca") hesabı için |
| `report.interval` | float veya None | önceki tura göre geçen süre, ilk turda None |
| `report.processes` | list[ProcessStats] | çekirdek iş parçacıkları varsayılan olarak hariç |
| `report.system` | SystemStats | sistem geneli göstergeler |
| `top_by_cpu(n)`, `top_by_memory(n)`, `by_pid(pid)` | yardımcılar | |

`ProcessStats`: `pid`, `name`, `state`, `ppid`, `uid`, `num_threads`, `is_kernel_thread`, `cpu_percent`, `cpu_percent_normalized`, `rss_bytes`, `vms_bytes`, `mem_percent`.

`SystemStats`: `cpu_count`, `cpu_percent` (ilk turda None), `meminfo` (`total`, `available`, `available_percent`, `used`, `used_percent`, `swap_total`, `swap_used`, `swap_used_percent`), `loadavg` (`load1`, `load5`, `load15`, `running`, `total`), `pressure` (`{"cpu"|"memory"|"io": Pressure(some, full)}`), `psi_available`.

"Sistem süreci mi?" sorusu için `uid` (0 = root, 1000 altı = sistem hesabı) ve `is_kernel_thread` alanları sağlanır. Kararı kural motoru verir.

### rules.py ile bağlantı: `to_rules_snapshot(report)`

`pkb.rules.RuleEngine.evaluate()` sözlük biçiminde bir snapshot bekler. `to_rules_snapshot()` bir `Report`'u bu biçime çevirir:

```python
snapshot = {
    "time": float,              # time.monotonic()
    "mem_available_mb": int,    # MemAvailable / (1024*1024), aşağı yuvarlanmış
    "processes": {pid: {"name": str, "cpu_percent": float, "rss_mb": float, "uid": int}},
}
```

- Anahtarlar `int` PID'dir. `name`, stat'taki comm alanıdır (parantezsiz, en fazla 15 karakter).
- `cpu_percent` top ölçeğindedir. İlk turda karşılaştırma yapılamadığından 0.0'dır.
- MB burada MiB (1024×1024 bayt) anlamındadır; `free -m` ile aynı birim.
- `uid`'i okunamayan süreçler (`None`) snapshot'a alınmaz. Çekirdek iş parçacıkları zaten varsayılan olarak hariçtir.

main.py'de kullanım:

```python
engine = RuleEngine(cfg)
Collector().run(cfg["interval_s"], lambda r: handle(engine.evaluate(to_rules_snapshot(r))), stop)
```

## 5. Örnekleme döngüsü

`Collector.run(interval, on_report, stop=None, max_iterations=None)`:

- **Sabit ızgara:** Turlar `t0, t0+aralık, t0+2·aralık, ...` anlarında başlar. Toplama süresi beklemeden düşülür, böylece zaman içinde kayma birikmez.
- **Geride kalınca tur atlama:** Sistem çok yüklüyken bir tur aralıktan uzun sürerse kaçırılan turlar art arda çalıştırılmaz, bir sonraki ızgara noktası beklenir. Yük altındaki makineye ek yük bindirmemek için bu önemlidir.
- **Hızlı durma:** Bekleme `threading.Event.wait` ile yapılır. systemd'nin SIGTERM'i geldiğinde `stop.set()` bekleme süresini beklemeden döngüyü bitirir.
- **Hataya dayanıklılık:** Toplama ya da `on_report` sırasındaki bir hata `logging` ile kaydedilir ve döngü devam eder.

## 6. Servis yükü

Önerideki başarı ölçütü: boşta CPU %1'in altında, bellek 30 MB'ın altında. Ölçmek için:

```
python3 -m pkb.collector --bench 60          # 60 s, 1 s aralık
```

Geliştirme ortamında (81 süreç, Python 3.13) 20 saniyelik ölçüm: **CPU %0,35, RSS 16,5 MiB, tur başına 3,6 ms**. Ölçüt sağlandı. Tur maliyeti süreç sayısıyla doğrusal büyür (süreç başına yaklaşık 25 µs). 250 süreçli tipik bir masaüstünde %1'in altında kalması beklenir, ama asıl değer Pardus makinesinde ölçülmeli (Erhan'ın test tablosu). Dosyalar `open()` yerine `os.open/os.read` ile okunur. Bu, profil ölçümünde tur süresini yaklaşık %20 kısalttı.

## 7. Testler

```
python3 -m pytest -q tests
```

Testler gerçek sisteme bağlı değildir: `tmp_path` altında sahte bir `/proc` ağacı ve sahte saat kurulur. Sınanan durumlar:

- boşluk ve parantez içeren süreç adları, bozuk `stat` satırları
- `MemAvailable` olmayan `meminfo`, takas olmayan sistem
- PSI yok, yalnızca `some` satırı var, bozuk PSI dosyası
- iki tur arasında CPU yüzdesi, %100'ü aşan çok iş parçacıklı süreç, sistem geneli CPU
- PID yeniden kullanımı, kaybolan ve yeni çıkan süreçler, okuma sırasında kaybolan süreç
- çekirdek iş parçacığı filtresi, ilerlemeyen saat
- örnekleme döngüsünde sabit aralık, geride kalınca tur atlama, durdurma, hata sonrası devam

Ayrıca gerçek `/proc` üzerinde iki duman testi vardır (`/proc` yoksa atlanır).

## 8. Elle deneme

```
python3 -m pkb.collector                  # 1 s arayla 2 tur, en çok CPU kullanan 5 süreç
python3 -m pkb.collector -n 0 -i 2        # 2 s arayla, Ctrl+C'ye kadar
```

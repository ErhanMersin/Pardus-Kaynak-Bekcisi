# Pardus Kaynak Bekçisi (PKB)

PKB, Pardus masaüstünde bir süreç CPU'yu veya belleği uzun süre aşırı tükettiğinde kullanıcıyı **sistem donmadan önce** uyaran bir arka plan servisidir. `/proc` dosya sistemini doğrudan okur, eşiğin belirli bir süre boyunca aralıksız aşılmasını alarm sayar ve suçlu süreci adı ve PID'iyle masaüstü bildirimi olarak gösterir. Uyarılar journald günlüğüne de yazılır. İsteğe bağlı olarak süreci öldürmeden önceliğini düşürebilir.

Örnek bildirim:

> **PKB: Yüksek CPU**
> stress-ng-cpu (PID 4821) 15 sn'dir %100 CPU kullanıyor (eşik %90)

BIL461 İşletim Sistemleri dersi, "Pardus için Çözüm Geliştirme" projesi. Teknik ayrıntılar ve test sonuçları için `technical_report.pdf` dosyasına bakın.

> **Teslim klasöründe:** Kaynak kod `source_code/` klasöründedir. Bu belgedeki bütün komutlar ve dosya yolları o klasöre göredir.

## Ekip

| Üye | Sorumluluk |
|---|---|
| Delfin Kütükcü | Toplayıcı: `pkb/collector.py` |
| Zeynep Sarılar | Yapılandırma, kural motoru, bildirim, eylem ve ana döngü: `pkb/config.py`, `pkb/rules.py`, `pkb/notifier.py`, `pkb/actions.py`, `pkb/main.py` |
| Erhan Hıdır Mersin | systemd servisi, `.deb` paketi, ölçüm betikleri ve Pardus testleri: `systemd/`, `debian/`, `scripts/` |

## 1. Hedef sistem ve gereksinimler

| | |
|---|---|
| Hedef sürüm | **Pardus 25.2 XFCE, amd64** (testler bu sürümde yapıldı) |
| Çekirdek | `/proc` dosya sistemi olan herhangi bir Linux çekirdeği (test: 6.12) |
| Oturum | Grafik masaüstü oturumu ve bildirim sunucusu (XFCE'de `xfce4-notifyd` hazır gelir) |
| Servis yöneticisi | systemd (Pardus'ta varsayılan) |
| Donanım | Ek gereksinim yok. Servis boştayken ortalama %0,5 CPU ve en fazla 17 MB bellek kullanır |
| Yetki | Kurulum için `sudo`. Servis root olmadan, oturum açan kullanıcı olarak çalışır |

## 2. Gerekli yazılım ve kütüphaneler

PKB, Python 3 standart kütüphanesiyle yazılmıştır. `psutil` gibi izleme kütüphaneleri kullanılmaz; `/proc` dosyaları kendi kodumuzla okunur.

| Paket | Ne için | Ne zaman |
|---|---|---|
| `python3` (≥ 3.10) | Programın kendisi | Çalışma zamanı (Pardus'ta kurulu gelir) |
| `python3-yaml` | Ayar dosyasını okumak | Çalışma zamanı |
| `libnotify-bin` | Masaüstü bildirimi (`notify-send`) | Çalışma zamanı |
| `build-essential`, `debhelper`, `dh-python` | `.deb` paketini derlemek | Yalnızca kurulumda |
| `stress-ng` | Örnek senaryodaki yapay yük | Yalnızca deneme |
| `python3-pytest` | Birim testleri | Yalnızca geliştirme |

Çalışma zamanı bağımlılıklarını paket kurulumu sırasında `apt` kendiliğinden kurar.

## 3. Kurulum

**1. Derleme araçlarını kurun:**

```bash
sudo apt update
sudo apt install build-essential debhelper dh-python
```

**2. Paketi derleyin.** Kaynak kod klasöründe (teslim klasöründe `source_code/`, repoda proje kök klasörü):

```bash
cd source_code
dpkg-buildpackage -us -uc -b
```

Paket bir üst klasörde oluşur: `../pkb_0.1.2_all.deb`. (`-us -uc` paketi imzalamaz, `-b` yalnızca kurulabilir paketi üretir.)

Kaynak kodu GitHub'dan da alabilirsiniz: `git clone https://github.com/ErhanMersin/Pardus-Kaynak-Bekcisi.git`

**3. Paketi kurun:**

```bash
cd ..
sudo apt install ./pkb_0.1.2_all.deb
```

Baştaki `./` gereklidir; apt böylece paketi depoda aramak yerine bu dosyayı kurar. Sonda `_apt` kullanıcısının dosyaya erişemediğini söyleyen bir not çıkabilir; kurulum hatası değildir.

Kurulan dosyalar:

| Dosya | Yer |
|---|---|
| Program | `/usr/share/pkb/pkb/` |
| Ayar dosyası | `/etc/pkb/pkb.yaml` |
| Servis | `/usr/lib/systemd/user/pkb.service` |

## 4. Çalıştırma

PKB bir systemd **kullanıcı servisidir**. Paket, servisi bütün kullanıcılar için etkinleştirir; sonraki girişlerde kendiliğinden başlar. Kurulumdan hemen sonra, açık olan oturumda bir kez elle başlatın:

```bash
systemctl --user daemon-reload
systemctl --user start pkb
```

> `systemctl --user` ve `journalctl --user` komutlarında **`sudo` kullanmayın**; servis sizin kullanıcınıza aittir.

Servisin çalıştığını kontrol edin:

```bash
systemctl --user is-active pkb      # beklenen çıktı: active
systemctl --user status pkb --no-pager
```

Diğer komutlar:

```bash
systemctl --user stop pkb           # bu oturum için durdurur
systemctl --user restart pkb        # ayar değişikliğinden sonra
```

## 5. Temel işlevlerin kullanımı

**Uyarılar kendiliğinden gelir.** Servis çalışırken kullanıcının bir şey yapması gerekmez. Varsayılan ayarlarla:

- Bir sürecin CPU kullanımı **15 saniye boyunca aralıksız %90'ın üzerinde** kalırsa "PKB: Yüksek CPU" bildirimi gelir. %100, bir çekirdeğin tamamıdır (`top` ile aynı ölçek).
- Sistemdeki kullanılabilir bellek **15 saniye boyunca 400 MB'ın altında** kalırsa "PKB: Bellek azaldı" bildirimi gelir. Bildirimde en çok bellek kullanan süreç de yazar.
- Eşiğin altına bir kez inmek sayacı sıfırlar; kısa tepeler uyarı üretmez.
- Aynı süreç için 60 saniye dolmadan ikinci uyarı gelmez.

**Geçmiş uyarıları görmek:**

```bash
journalctl --user -u pkb -n 20 --no-pager   # son 20 kayıt
journalctl --user -u pkb -p warning         # yalnızca uyarılar ve hatalar
journalctl --user -u pkb -f                 # canlı izleme (çıkış: Ctrl+C)
```

**Ayarları değiştirmek:**

```bash
sudo nano /etc/pkb/pkb.yaml
systemctl --user restart pkb                # ayarlar yalnızca başlangıçta okunur
systemctl --user is-active pkb              # "failed" ise ayar dosyasında hata var
```

| Ayar | Varsayılan | Anlamı |
|---|---|---|
| `interval_s` | 1 | Kaç saniyede bir ölçüm yapılacağı |
| `cpu.threshold_percent` | 90 | Süreç başına CPU eşiği |
| `cpu.duration_s` | 15 | CPU eşiğinin kaç saniye aralıksız aşılması gerektiği |
| `memory.min_available_mb` | 400 | Kullanılabilir bellek eşiği (MB) |
| `memory.duration_s` | 15 | Belleğin kaç saniye eşiğin altında kalması gerektiği |
| `cooldown_s` | 60 | Aynı süreç için iki uyarı arasındaki en kısa süre |
| `whitelist` | Masaüstü ve sistem süreçleri | Uyarı vermeyecek süreç adları (en fazla 15 karakter; adları görmek için `ps -eo comm`) |
| `actions.enabled` | `false` | Öncelik düşürmeyi açar |
| `actions.dry_run` | `true` | Deneme modu: yalnızca günlüğe yazar, önceliği değiştirmez |
| `actions.nice_value` | 10 | Uygulanacak nice değeri (0–19, büyük değer = düşük öncelik) |

Ayar dosyasında hatalı bir değer varsa servis başlamaz ve günlüğe hatanın nerede olduğunu yazar (ör. `interval_s pozitif bir sayı olmalı (verilen: 0)`).

**Öncelik düşürme (isteğe bağlı):** Varsayılan olarak kapalıdır. Açmak için önce `enabled: true` ile deneme modunda günlüğü inceleyin, sonra `dry_run: false` yapın. Uyarı veren sürecin bütün thread'lerinin nice değeri yükseltilir; süreç öldürülmez. Servis yalnızca kendi kullanıcısının süreçlerini değiştirebilir.

## 6. Örnek kullanım senaryosu

Bir program CPU'yu sürekli kullanıyor ve kullanıcı bunu fark etmiyor. Bu durumu `stress-ng` ile canlandırın.

```bash
sudo apt install stress-ng
```

**CPU senaryosu.** Bir terminalde günlüğü izleyin:

```bash
journalctl --user -u pkb -f
```

İkinci bir terminalde tek çekirdeği dolduran bir yük başlatın:

```bash
stress-ng --cpu 1 --timeout 60s
```

**Beklenen sonuç:** Yaklaşık 15–16 saniye sonra ekranda "PKB: Yüksek CPU" bildirimi görünür. Bildirimde `stress-ng-cpu` süreci, PID'i ve CPU yüzdesi yazar. Aynı satır ilk terminaldeki günlükte de çıkar.

**Bellek senaryosu.** Kullanılabilir belleği eşiğin (400 MB) altına indirecek kadar bellek ayıran bir yük başlatın. Aşağıdaki komut ayrılacak miktarı `free -m` çıktısından hesaplar ve sisteme yaklaşık 300 MB bırakır:

```bash
A=$(free -m | awk '/^Mem:/{print $7}')
stress-ng --vm 1 --vm-bytes $((A - 300))M --vm-keep --timeout 60s
```

**Beklenen sonuç:** Yaklaşık 15–17 saniye sonra "PKB: Bellek azaldı" bildirimi gelir. Bildirimde kullanılabilir bellek ve en çok bellek kullanan süreç (`stress-ng-vm`, PID'i ve kullandığı bellek) yazar. Yük bitince sistem normale döner.

## 7. Paketi kurmadan çalıştırma ve testler

Kaynak kod klasöründe:

```bash
sudo apt install python3-yaml libnotify-bin python3-pytest
python3 -m pytest -q tests                               # birim testleri (139 test)
python3 -m pkb.main --config config/pkb.yaml --verbose   # programı doğrudan çalıştırır
```

Paket kuruluysa çift uyarı almamak için önce servisi durdurun: `systemctl --user stop pkb`. Elle çalıştırılan program `Ctrl+C` ile kapanır.

Toplayıcıyı tek başına denemek için (`top` benzeri bir özet basar): `python3 -m pkb.collector -n 5`

## 8. Kaldırma

```bash
systemctl --user stop pkb
sudo apt purge pkb          # ayar dosyasını bırakmak için "purge" yerine "remove"
systemctl --user daemon-reload
```

## 9. Bilinen kısıtlar

- Testler tek bir Pardus sanal makinesinde yapıldı; fiziksel bilgisayarda denenmedi.
- Öncelik düşürme yalnızca kullanıcının kendi süreçlerinde çalışır; `ionice` (G/Ç önceliği) yoktur.
- Paket güncellenince çalışan servis eski kodla devam eder; `systemctl --user restart pkb` gerekir.

Ayrıntılar ve test sonuçları: `technical_report.pdf`, `docs/test-raporu.md`.

## Klasör yapısı

| Yol | İçerik |
|---|---|
| `pkb/` | Program: `main.py`, `collector.py`, `config.py`, `rules.py`, `notifier.py`, `actions.py` |
| `config/pkb.yaml` | Varsayılan ayar dosyası |
| `systemd/pkb.service` | systemd kullanıcı servisi birimi |
| `debian/` | `.deb` paketleme dosyaları |
| `tests/` | pytest birim testleri |
| `scripts/` | Pardus üzerindeki ölçüm betikleri (bkz. `scripts/README.md`) |
| `docs/` | Kurulum yönergesi, toplayıcı belgesi, servis/paket açıklaması ve test raporu |
| `sonuclar/` | Ölçüm betiklerinin ham sonuçları |
| `LICENSE` | Lisans metni (GPL-3.0) |

## Lisans

PKB, [GNU Genel Kamu Lisansı sürüm 3](https://www.gnu.org/licenses/gpl-3.0.html) veya (tercihinize göre) daha sonraki bir sürümü (GPL-3.0-or-later) ile lisanslanmıştır. Lisansın tam metni `LICENSE` dosyasındadır.

Telif hakkı © 2026 Delfin Kütükcü, Zeynep Sarılar, Erhan Hıdır Mersin.

Çalışma zamanında kullanılan dış bileşenler kendi lisanslarıyla dağıtılır: PyYAML (MIT), libnotify / `notify-send` (LGPL-2.1+).

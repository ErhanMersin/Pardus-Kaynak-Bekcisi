# Servis, paketleme ve test (Erhan)

Bu belge, projede Erhan'ın sorumlu olduğu kısmı açıklar: systemd servisi, `.deb` paketi, kurulum yönergesi ve ölçüm betikleri. Test sonuçları [test-raporu.md](test-raporu.md) dosyasındadır. Toplayıcıyı Delfin, yapılandırma, kural motoru, bildirim, eylem ve ana döngüyü Zeynep yazdı.

## 1. Parçalar nasıl birleşiyor?

```
Delfin ve Zeynep'in kodu (pkb/, config/)
        │  debian/ dosyalarıyla paketlenir
        ▼
pkb_0.1.2_all.deb ── apt install ──► /usr/share/pkb, /etc/pkb, systemd birimi
                                              │  kullanıcı oturum açınca
                                              ▼
                                      PKB servisi ──► bildirim + journald
                                              ▲               │
                         yük + /proc ölçümü   │               │ uyarılar
                                              └── scripts/ ◄──┘
                                                     │
                                                     ▼
                                 sonuclar/ ──► docs/test-sonuclari.md
```

Betikler PKB'nin içine eklenmez, çalışan servisi dışarıdan ölçer. İstisna olarak, ayarları okumak için PKB'nin `load_config()` fonksiyonunu, öncelik testinde de `apply()` fonksiyonunu kullanırlar.

| Dosya | Görevi |
|---|---|
| `systemd/pkb.service` | Servisin nasıl başlayacağı, duracağı ve yeniden başlayacağı |
| `debian/` | `.deb` paketinin nasıl oluşturulacağı |
| `docs/kurulum.md` | Derleme, kurulum, kullanım, güncelleme ve kaldırma |
| `scripts/` | Ölçüm betikleri ve özet tablosu |
| `tests/test_betikler.py` | Betiklerdeki yardımcı fonksiyonların ve özetin birim testleri |
| `sonuclar/` | Pardus'taki testlerin ham verileri |

## 2. systemd servisi

PKB, root yetkisiyle çalışan bir sistem servisi değil, **kullanıcı servisidir** (`systemctl --user`). Kullanıcının oturumunda çalıştığı için `notify-send` ile masaüstüne bildirim gönderebilir. Root yetkisine de ihtiyaç duymaz. Bunun bir sınırı vardır: öncelik düşürme açılsa bile, normal bir kullanıcının servisi başka kullanıcıların süreçlerinin önceliğini değiştiremez.

| Satır | Neden var? |
|---|---|
| `ConditionUser=!@system` | Servis tüm kullanıcılar için etkinleştirilir. Bu satır, root ve giriş ekranı gibi sistem hesaplarında çalışmasını engeller |
| `Type=exec` | `python3` başlatılamazsa `systemctl start` hata verir. Yalnızca programın başlatıldığını gösterir. Ayar dosyası hatası daha sonra ortaya çıkabilir, bu yüzden servisin durumu ayrıca kontrol edilir |
| `WorkingDirectory=/usr/share/pkb` | `python3 -m pkb.main` komutu `pkb` modülünü bu klasörde bulur |
| `ExecStart=...` | PKB'yi `/etc/pkb/pkb.yaml` ayarlarıyla başlatır |
| `SyslogIdentifier=pkb` | Günlükte `python3` yerine `pkb` adı görünür |
| `Restart=on-failure`, `RestartSec=5` | Servis beklenmedik şekilde kapanırsa 5 saniye sonra yeniden başlatılır. `systemctl stop` ile durdurulursa yeniden başlatılmaz |
| `RestartPreventExitStatus=1` | Çıkış kodu 1 ise servis yeniden başlatılmaz. Hatalı ayar dosyası yeniden denenerek düzelmez. Yakalanmamış bir Python hatası da 1 koduyla çıktığı için onda da yeniden denenmez |
| `NoNewPrivileges=yes` | Servis ve başlattığı programlar (örneğin `notify-send`), sudo gibi yollarla ek yetki kazanamaz |
| `WantedBy=default.target` | Servis etkinse kullanıcının systemd oturumuyla birlikte başlar |

## 3. `.deb` paketi

Paketi **debhelper** oluşturur. `debian/rules` dosyasındaki `dh $@` komutu gerekli paketleme adımlarını sırayla çalıştırır.

| Dosya | Görevi |
|---|---|
| `control` | Paketin adı, açıklaması ve bağımlılıkları. PKB saf Python olduğu için `Architecture: all` kullanılır |
| `changelog` | Paketin sürümü ve değişiklikler. 0.1.1 ile bellek uyarısına süreç bilgisi eklendi, 0.1.2 ile CPU uyarısı hızlandı |
| `pkb.install` | Dosyaların kurulacağı yerler |
| `rules` | Paketleme adımlarını debhelper ile çalıştırır |
| `source/format` | Paketin `native` olduğunu belirtir. Debian dosyaları proje koduyla aynı repodadır |

**Dosyaların kurulduğu yerler:**

- `pkb/*.py` → `/usr/share/pkb/pkb/`
- `config/pkb.yaml` → `/etc/pkb/pkb.yaml`
- `systemd/pkb.service` → `/usr/lib/systemd/user/pkb.service`

**Bağımlılıklar:** Python 3.10 veya üstü, ayar dosyasını okumak için `python3-yaml` ve `notify-send` için `libnotify-bin`. Bunlardan biri kurulu değilse apt paketi kurarken onu da kurar. `python3-yaml` ve `libnotify-bin` için bu, temiz kurulum testinde denendi.

**Servis:** `dh_installsystemduser` servisi tüm kullanıcılar için etkinleştirir. Servis sonraki girişlerde kendiliğinden başlar. O sırada açık olan oturumda ise bir kez elle başlatılması gerekir. Tek bir kullanıcıda kapatmak için `mask`, herkes için otomatik başlamayı kapatmak için `sudo systemctl --global disable pkb` kullanılır.

**Ayar dosyası:** `/etc` altındaki dosyalar yapılandırma dosyası (conffile) sayılır. Bu yüzden kullanıcının değişiklikleri güncellemede sorulmadan silinmez. `remove` ayar dosyasını bırakır, `purge` siler.

**Güncelleme:** Paket, çalışan kullanıcı servislerini yeniden başlatmaz. Servis yeniden başlatılana kadar **eski kodu kullanır**. Güncellemeden sonra şu komutlar çalıştırılmalıdır:

```bash
systemctl --user daemon-reload
systemctl --user restart pkb
```

Bunu testlerde de yaşadık. İlk dört ölçüm, 0.1.1 kurulu olmasına rağmen 0.1.0 kodunu ölçtü ([ayrıntılar](test-raporu.md#ölçülen-sürüm)).

`.gitattributes`, paket, servis ve betik dosyalarının satır sonlarını Windows'ta da LF olarak tutar. `debian/rules` gibi dosyalarda CRLF olması derlemeyi bozabilir. `sonuclar/` altındaki ham dosyalarda Git satır sonlarını değiştirmez.

## 4. Ölçüm betikleri

### Ortak kod: `ortak.py`

| Fonksiyon | Görevi |
|---|---|
| `hazirlik()` | Servisin çalıştığını ve betiğin ihtiyaç duyduğu programların kurulu olduğunu kontrol eder, ayarları okur. PKB'nin kodu veya ayarı servis başladıktan sonra değiştiyse testi başlatmaz |
| `degisen_dosyalar()` | Değişiklikleri dosyanın `ctime` değeriyle bulur. Paketten kurulan dosyaların `mtime` değeri kurulum zamanını göstermediği için kullanılmaz |
| `servis_degisti_mi()` | Servisin test sırasında durup durmadığını veya yeniden başlayıp başlamadığını kontrol eder |
| `uyarilar()`, `uyari_coz()` | Uyarıları journald'dan okur; tür, süreç adı, PID, süre ve bellek gibi bilgileri ayırır |
| `surec_oku()`, `rss_mb()`, `bellek_mb()`, `sistem_cpu()` | CPU ve bellek değerlerini doğrudan `/proc`'tan okur |
| `alt_surecler()`, `isci_bul()` | stress-ng'nin asıl yükü oluşturan alt süreçlerini bulur |
| `en_dusuk_cpu()` | Belirli uzunluktaki zaman aralıklarında görülen en düşük CPU kullanımını hesaplar |
| `Yuk` | Yükü başlatır. `with` bloğu hata veya Ctrl+C ile bitse bile yükü ve alt süreçlerini durdurmaya çalışır |
| `kaydet()` | Ham verileri CSV'ye, özeti JSON'a yazar ve sonucu ekranda gösterir |

**Zaman nasıl ölçülüyor?** Betikler `time.monotonic()` ile journald'ın `__MONOTONIC_TIMESTAMP` değerini karşılaştırır. Linux'ta ikisi de aynı saati kullanır. Bu yüzden sistem saati değişse de süre doğru hesaplanır. Yine de sanal makinedeki duraksamalar ölçümü etkileyebilir.

**Neden PKB'nin toplayıcısı kullanılmıyor?** PKB'nin ölçümünü yine PKB'nin toplayıcısıyla kontrol etseydik, oradaki bir hata iki tarafta da olur ve fark edilmeyebilirdi. Bu yüzden betikler CPU ve bellek değerlerini `/proc`'tan ayrıca okur.

### Test betikleri

| Betik | Nasıl çalışır? |
|---|---|
| `cpu_tespit.py` | 10 kez CPU yükü başlatır. Uyarının doğru süreç için gelip gelmediğine bakar. Gecikmeyi hem yükün başından hem de PKB sayacıyla ölçer. CPU kullanımı eşiğe veya altına inen denemeleri işaretler ve örnekler arasındaki en uzun boşluğu kaydeder |
| `bellek_tespit.py` | Kullanılabilir belleği gerçek eşiğin yaklaşık 100 MB altına indirir. Süreç adını, PID'i, süreç belleğini ve kullanılabilir belleği karşılaştırır. Kullanılabilir belleğin 150 MB'ın altına indiğini görürse yükü durdurur |
| `beyaz_liste.py` | Biri beyaz listedeki adı kullanan, diğeri kontrol için olan iki yük çalıştırır. Kontrol süreci uyarı vermezse sonuç geçersiz sayılır |
| `servis_yuku.py` | Çalışan servisin CPU ve bellek kullanımını 5 dakika ölçer. Sistem boşta değilse sonuç geçersiz sayılır |
| `oncelik_etkisi.py` | Sabit bir işin süresini yük yokken, normal öncelikli yükle ve düşük öncelikli yükle ölçer. `--ayri-oturum`, yükü ayrı bir oturumda başlatır |
| `yanlis_alarm.py` | 30 dakikalık normal kullanımdaki uyarıları sayar. Test yarıda kesilirse sonuç geçersiz sayılır. 0.1.2 ile 30 dk'da 0 uyarı |
| `ozet.py` | Kaydedilmiş bütün sonuçlardan `docs/test-sonuclari.md` dosyasını oluşturur |

**Olası sonuçlar:** `SAĞLANDI` hedefin tutulduğunu, `SAĞLANMADI` tutulmadığını gösterir. `GEÇERSİZ` ise test koşulları sağlanmadığı için sonucun değerlendirilemediği anlamına gelir.

**Bütün sonuçlar korunur:** `ozet.py` başarısız ve geçersiz sonuçları da tabloya ekler. Bir sonuç hakkında sonradan öğrenilenler, ham dosyalar değiştirilmeden `scripts/duzeltmeler.json` dosyasına yazılır ve ilgili sonucun üstünde gösterilir.

### Birim testleri: `tests/test_betikler.py`

Bu testler şunları kontrol eder:

- Uyarıları okuyan kodun, Zeynep'in gerçek `format_message()` çıktısını okuyabilmesi. Uyarı metni uyumsuz bir şekilde değişirse testler bunu yakalayabilir
- Servisten yeni dosyaların bulunması
- En düşük CPU kullanımının doğru hesaplanması
- Özette geçersiz sonuçların ve sonradan eklenen notların da görünmesi

## 5. Kısa sorular ve cevaplar

**PKB neden root olarak çalışmıyor?** Masaüstü bildirimini kullanıcının oturumundan gönderebilmek için. İzleme için de root yetkisi gerekmiyor.

**Servis çökerse ne olur?** `SIGKILL` gibi beklenmedik bir kapanmada 5 saniye sonra yeniden başlar. Bu, Pardus'ta denendi. Çıkış kodu 1 olan hatalarda, örneğin hatalı ayar dosyasında, yeniden başlamaz.

**CPU uyarısı tam 15. saniyede mi gelir?** Hemen hemen. 0.1.2'de PKB saniyede bir ölçüm yapar ve sayacı eşiğin aşıldığı ölçüm aralığının başından başlatır. Uyarı, CPU kullanımı eşiği aştıktan sonra normalde en fazla 15 + 1 = 16 sn içinde gelir. 0.1.1'de ölçüm aralığı 2 sn'ydi ve uyarı yükün başından çoğunlukla 18–20 sn sonra geliyordu.

**CPU gecikmesi hedefi tuttu mu?** Evet, 0.1.2 ile PKB uyarıyı 10 denemenin hepsinde 17 sn'nin altında, 15–16 sn'de verdi. Yükün başından ölçüldüğünde 10 denemenin 7'sinde 17 sn'nin altında kaldı (ortanca 15,89 sn). Aşan üç denemede sanal makinenin CPU süresi hesabı gecikti (0.1.1'de bu sayı 0/10'du). Öneride sürenin hangi andan başlayacağı yazmadığı için iki ölçüm de verildi. 0.1.0 ile yapılan bir denemede PKB sayacı 33 sn'ye çıktı. Bunun nedeni büyük olasılıkla sanal makinenin zamanlaması, ama kesin olarak kanıtlanmadı.

**Öncelik düşürmek işe yarıyor mu?** Ayrı oturum testinde belirgin bir iyileşme görüldü (%31). Aynı oturum testinde ortanca süre %17 kısaldı, ama aralıklar çakıştığı için bizim ölçütümüze göre hedef tutmadı. Servisin uyarıdan sonra önceliği kendiliğinden düşürmesi ise Pardus'ta henüz denenmedi.

**Yanlış alarm hedefi tuttu mu?** Evet. 0.1.2 ile 30 dakikalık normal kullanımda hiç uyarı gelmedi; beyaz listedeki süreçler için de uyarı yoktu. Test bir kez yapıldı.

## 6. Eksikler

- Servisin önceliği kendiliğinden düşürme denemesi yapılmadı. 30 dakikalık yanlış alarm testi yalnızca bir kez yapıldı.
- Öneride istenen açık kaynak lisansı henüz eklenmedi. Pakette `debian/copyright` dosyası da yok.
- Paketteki `pkb@example.invalid` geçici bir adrestir. Yerine ekibin ortak adresi yazılmalıdır.
- Demo ve video henüz hazırlanmadı.

Lisans veya adres değişikliği paketi etkilerse paket yeniden derlenmeli ve kurulumu tekrar denenmelidir.

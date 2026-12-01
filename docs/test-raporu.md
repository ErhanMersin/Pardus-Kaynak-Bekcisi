# Test raporu

Bu rapor, PKB'nin 1 Aralık 2026'da Pardus üzerinde yapılan testlerini özetler.

- Betiklerin ürettiği bütün sonuçlar: [test-sonuclari.md](test-sonuclari.md)
- Ham veriler: [sonuclar/](../sonuclar)
- Ölçüm yöntemi: [scripts/README.md](../scripts/README.md)

## 1. Özet

Aksi yazmıyorsa sonuçlar 0.1.1 paketiyle alındı.

| Ölçüt | Hedef | Ölçülen | Durum |
|---|---|---|---|
| CPU: doğru süreç | 10/10 (bizim seçtiğimiz deneme sayısı) | 10/10 | Sağlandı |
| CPU gecikmesi, PKB sayacına göre | en fazla 17 sn (15 + 2) | 10/10 deneme; 15–17 sn | Sağlandı |
| CPU gecikmesi, yükün başından | en fazla 17 sn (15 + 2) | 0/10 deneme; 18,15–36,52 sn | **Sağlanmadı** |
| Bellek: uyarı, doğru süreç ve bellek değerleri | her biri 3/3 (bizim seçtiğimiz deneme sayısı) | her biri 3/3 | Sağlandı |
| Beyaz listedeki süreç uyarı vermez | 0 uyarı | 0 uyarı (yalnızca `xfdesktop` adı denendi) | Bu denemede sağlandı |
| Servisin boştaki CPU kullanımı | %1'in altında | ortalama %0,22 | Sağlandı |
| Servisin bellek kullanımı | 30 MB'ın altında | en yüksek 17,1 MB | Sağlandı |
| 30 dakikalık kullanımda yanlış alarm | en fazla 1 | ölçülmedi | **Yapılmadı, doğrulanmadı** |
| Öncelik etkisi, aynı oturum (ek işlev) | ölçülebilir iyileşme | ortanca %17 kısaldı, aralıklar çakışıyor | **Sağlanmadı** |
| Öncelik etkisi, ayrı oturum (ek işlev) | ölçülebilir iyileşme | ortanca %31 kısaldı, aralıklar çakışmıyor | Sağlandı |

Öneride gecikmenin hangi andan başlayacağı yazmıyor. Bu yüzden iki ölçüm de verildi. Yükün başından ölçüldüğünde hedef **hiçbir denemede** tutmadı.

Beyaz liste testi, listedeki bütün adların normal kullanımda uyarı vermediğini göstermez. Bu da yanlış alarm testinde ölçülecekti.

0.1.0 koduyla yapılan ilk ölçümler 3. bölümdedir. Bunlardan birinde PKB sayacı 33 sn'ye çıktı ve hedef tutmadı.

## 2. Test ortamı

| | |
|---|---|
| Sistem | Pardus 25.2 XFCE, çekirdek 6.12.118+deb13-amd64 |
| Sanal makine | VirtualBox 7.2.4; 4 işlemci, 3921 MB RAM |
| Bilgisayar | Windows 11, Intel Core 7 150U, 15,7 GB RAM |
| Yazılım | Python 3.13.5, stress-ng 0.19.02 |
| PKB ayarları | ölçüm aralığı 2 sn; CPU %90 / 15 sn; bellek 400 MB / 15 sn; aynı uyarı için bekleme 60 sn; öncelik düşürme kapalı |

Sonuçlar tek bir sanal makinede alındı. Fiziksel bir Pardus bilgisayarında test yapılmadı.

**Sanal makinenin zamanlaması:** Hyper-V etkin olduğu için VirtualBox yavaş "Snail" modunda çalıştı. VirtualBox günlüğünde iki ölçüm grubu sırasında da zamanlama uyarıları vardı. Bu uyarılar zamana bağlı ölçümleri etkilemiş olabilir. VirtualBox günlükleri repoda yok. Raporda kullanılan kayıtlar 3. bölümde ve sonuçların notlarında özetlendi.

## 3. Betiklerle yapılan ölçümler

### Ölçülen sürüm

İlk dört ölçüm (18:00–18:10) sonuç dosyalarında 0.1.1 olarak görünür, ama **aslında 0.1.0 kodunu ölçtü**. Paket güncellenmiş, servis ise yeniden başlatılmamıştı:

- Servisin kaydedilen başlangıç saati (17:47:44), 0.1.1 dosyalarının kurulmasından (17:55:29) öncedir. Pardus'un saati açılışta geri kalmış görünüyor. VirtualBox günlüğüne göre son yeniden başlatma yaklaşık 17:54'tedir. Bu da kurulumdan öncedir.
- Bellek uyarılarında 0.1.1 ile eklenen süreç bilgisi yoktu.

Bu sonuçlar silinmedi ve ham dosyalar değiştirilmedi. Durum, özet tablosuna not olarak eklendi. Betikler artık PKB'nin kodu veya ayarı servisten yeniyse çalışmıyor. Dört test, Pardus tamamen kapatılıp açıldıktan sonra 0.1.1 ile tekrarlandı.

### CPU tespiti

Her grupta 10 kez `stress-ng --cpu 1` çalıştırıldı. Her yük, PKB'nin ölçüm aralığının farklı bir anında başlatıldı. Uyarı, 20 denemenin hepsinde doğru süreç için geldi.

| Ölçüm | 0.1.0 (18:05) | 0.1.1 (18:31) |
|---|---|---|
| PKB sayacı: hedefi tutan deneme | 9/10 | 10/10 |
| PKB sayacı: en düşük / ortanca / en yüksek | 16 / 16 / 33 sn | 15 / 16 / 17 sn |
| Yükün başından: hedefi tutan deneme | 0/10 | 0/10 |
| Yükün başından: en düşük / ortanca / en yüksek | 18,03 / 19,41 / 36,64 sn | 18,15 / 19,23 / 36,52 sn |

CPU kuralının kodu iki sürümde aynıdır. 20 denemenin 18'inde yükün başından geçen süre 18–20,5 sn, ikisinde yaklaşık 37 sn oldu.

**Yükün başından geçen süre neden daha uzun?** PKB 2 saniyede bir ölçüm yapar ve sayacı, eşiğin aşıldığını gördüğü ilk ölçümde başlatır. Yükün ilk kez eşiğin üstünde görülmesi genellikle 2–4 sn sürer. Ölçümler 2 sn arayla yapıldığı için 15 saniyelik koşul da genellikle 16. saniyede sağlanır. Bu iki süre toplandığında yaklaşık 18–20 sn eder.

**33 sn'lik PKB sayacı (0.1.0, 9. deneme):** Sayaç sıfırlansaydı uyarıdaki süre de yeniden başlardı. Bu yüzden sıfırlanma 33 sn'yi açıklamaz.

- Betik normalde saniyede yaklaşık 10 örnek alır. Yükün 19,8. saniyesinden sonra çoğunlukla saniyede yalnızca 1 örnek alabildi. Bu, yaklaşık 18:04:42'ye denk geliyor.
- VirtualBox 18:04:42'de 60 saniyelik zaman farkını kapatmaktan vazgeçti. 18:04:49'da da Pardus'tan 4 saniye sinyal alamadığını yazdı.
- PKB günlüğünde hata yoktu.
- Çekirdek günlüğünde 8. deneme sırasında 3 ve 15 saniyelik gecikme kayıtları var, 9. deneme sırasında yok.

Neden büyük olasılıkla sanal makinenin zamanlamasıdır. Bu **güçlü bir kanıttır, ama kesin kanıt değildir**.

**36,52 sn'lik gecikme (0.1.1, 1. deneme):** PKB sayacı 15 sn'ydi ve yük sırasında ölçülen CPU kullanımı eşiğin altına indi (en düşük %66,6). Bu, sayacın sıfırlanmış olmasıyla uyumludur ama bunu kanıtlamaz. VirtualBox uyarıları (18:29:30 ve 18:30:24) bu denemeyle eşleştirilemedi.

### Bellek tespiti

`stress-ng --vm` ile kullanılabilir bellek, gerçek 400 MB eşiğinin yaklaşık 100 MB altına indirildi. Her grupta 3 deneme yapıldı. Kullanılabilir bellek 150 MB'ın altına inseydi yük durdurulacaktı, ama hiçbir denemede bu sınıra inilmedi.

| Kontrol | 0.1.0 (18:09) | 0.1.1 (18:36) |
|---|---|---|
| Uyarı geldi | 3/3 | 3/3 |
| Doğru süreç adı ve PID | 0/3 | 3/3 |
| Süreç belleği (fark en fazla %10) | 0/3 | 3/3 |
| Kullanılabilir bellek (fark en fazla 50 MB) | 3/3 | 3/3 |

0.1.0'ın bellek uyarısında süreç bilgisi yoktu, 0/3 sonuçlarının nedeni budur. 0.1.1'de:

| Deneme | Bildirilen / ölçülen kullanılabilir bellek | Bildirilen / ölçülen süreç belleği |
|---|---|---|
| 1 | 325 / 325,3 MB | 2764,8 / 2732,1 MB |
| 2 | 277 / 277,8 MB | 2764,8 / 2762,1 MB |
| 3 | 286 / 286,7 MB | 2764,8 / 2757,1 MB |

Uyarı, 1 GB ve üzerini tek ondalıkla gösterir. Üç uyarıda da süreç belleği 2,7 GB olarak yazıldı. Tablodaki 2764,8 MB, bu yuvarlanmış değerin karşılığıdır.

Öneride fark için sınır verilmediğinden %10 ve 50 MB sınırlarını test için biz seçtik. Bellek uyarısının gecikmesi için de öneride sınır yok. 0.1.1'de uyarı, eşiğin altına inilmesinden 15,48–17,37 sn sonra geldi.

### Beyaz liste

Aynı CPU yükünü üreten iki süreç birlikte çalıştırıldı. Birine beyaz listedeki `xfdesktop` adı, diğerine listede olmayan `pkb-kontrol` adı verildi. Gerçek masaüstü süreçleri kullanılmadı. İki sürümde de `xfdesktop` için uyarı gelmedi, kontrol süreci için 1 uyarı geldi. 0.1.1'de ikisinin de ortalama CPU kullanımı %99,9'du.

### Servis yükü

Bilgisayar boştayken çalışan PKB servisi 5 dakika boyunca ölçüldü. CPU yüzdesi tek çekirdeğe göredir.

| | 0.1.0 (18:00) | 0.1.1 (18:27) |
|---|---|---|
| Ortalama CPU | %0,27 | %0,22 |
| En yüksek bellek | 17,0 MB | 17,1 MB |
| Sistem geneli ortalama CPU | %0,3 | %0,2 |

### Öncelik etkisi (ek işlev)

Arka planda 4 stress-ng işçisi çalışırken sabit bir hesaplama işinin süresi ölçüldü. Her durum 5 kez denendi. Normal ve düşük öncelikli yükün sırası her turda değiştirildi.

| | Aynı oturum | Ayrı oturum |
|---|---|---|
| Yük yok, ortanca | 3,48 sn | 4,45 sn |
| Normal öncelikli yük, ortanca (en düşük–en yüksek) | 5,65 sn (4,64–6,42) | 10,58 sn (9,35–11,51) |
| Düşük öncelikli yük, ortanca (en düşük–en yüksek) | 4,67 sn (4,49–5,70) | 7,29 sn (7,05–7,52) |
| Ortancadaki kısalma | %17 | %31 |
| Sonuç | Aralıklar çakışıyor, **sağlanmadı** | Aralıklar çakışmıyor, sağlandı |

- Öneri "ölçülebilir iyileşme" istiyor, ama bunun nasıl belirleneceğini söylemiyor. Düşük öncelikteki en uzun süre, normal önceliktekinin en kısasından azsa iyileşme var saydık. Bu ölçütü ölçümlerden önce biz seçtik ve sonuçlardan sonra değiştirmedik.
- İki test farklı zamanlarda yapıldı ve yük yokken ölçülen süreler de farklıydı. Bu yüzden iki testin süreleri birbiriyle karşılaştırılmamalıdır. Oturumlar arasındaki farkın nedeni araştırılmadı.
- Önceliği betik, kurulu paketteki eylem koduyla düşürdü. **Servisin uyarıdan sonra önceliği kendiliğinden düşürmesi Pardus'ta denenmedi.** Bu özellik varsayılan olarak kapalıdır.

## 4. Elle yapılan testler

Bu testler betiklerle değil, terminal komutlarıyla yapıldı. Süreler saatlerden hesaplandığı için daha az kesindir. Çıktıları `sonuclar/` klasöründe yoktur.

### Servis (paketten önce, elle kurularak)

| Test | Sonuç |
|---|---|
| Başlatma, günlük ve masaüstü bildirimi | Çalıştı |
| `SIGKILL` sonrası kendiliğinden yeniden başlama | Çalıştı (`NRestarts=1`) |
| Düzgün durdurma | Çalıştı |
| Hatalı ayar dosyası | Servis beklendiği gibi `failed` oldu (çıkış kodu 1) ve yeniden denemedi |
| Yeniden başlatmadan sonra otomatik başlama | Çalıştı |

### Paket (asıl Pardus)

| Test | Sonuç |
|---|---|
| 0.1.0: derleme, kurma, otomatik başlama ve bildirim | Çalıştı |
| 0.1.0: `remove`, `purge` ve yeniden kurma | Çalıştı; `remove` ayar dosyasını bıraktı, `purge` sildi |
| 0.1.0'dan 0.1.1'e güncelleme | Paket güncellendi. Beklendiği gibi, çalışan servis yeniden başlatılana kadar eski kodu kullandı |
| `mask --now`, ardından `unmask` ve `start` | `inactive` ve `masked`, ardından `active` |
| `--global disable`, ardından `--global enable` | `disabled`, ardından `enabled` |

### Temiz kurulum (0.1.1)

Paket, **PKB'nin daha önce kurulmadığı bir Pardus 25.2 klonunda** denendi. Klon, proje dosyaları ve PKB eklenmeden önce alınan kayıttan oluşturuldu. Bu, yeni kurulmuş bir Pardus değildi. Klonda stress-ng, VirtualBox Guest Additions ve derleme araçları gibi ek paketler de vardı. Testten önce `python3-yaml` ve `libnotify-bin` kaldırıldı.

| Kontrol | Sonuç |
|---|---|
| Başlangıçta PKB, `/etc/pkb` ve `/usr/share/pkb` yoktu | Doğrulandı |
| apt `python3-yaml` ve `libnotify-bin` paketlerini kendiliğinden kurdu | Çalıştı |
| Servis çalıştı, tek bir PKB süreci vardı | Çalıştı |
| Doğru süreç için uyarı ve masaüstü bildirimi geldi | Çalıştı |
| Yeniden başlatmadan sonra servis kendiliğinden başladı, yeniden uyarı verdi | Çalıştı |
| `remove`: program kaldırıldı, ayar dosyası kaldı | Çalıştı |
| `purge`: ayar dosyası silindi, otomatik başlatma bağlantısının da olmadığı doğrulandı | Çalıştı |

Klondaki iki CPU uyarısı yükün başından yaklaşık 19 ve 20 sn (±1 sn) sonra geldi. İkisinde de PKB sayacı 16 sn'ydi.

### Geliştirme sırasındaki denemeler

Bu denemeler 0.1.1'den önceki kodla yapıldı.

- **CPU:** Yükün başından geçen süre üç denemede 18,2–19,2 sn, 17–19 sn ve **24–26 sn** olarak hesaplandı. Üçünde de PKB sayacı 16 sn'ydi. 24–26 sn'nin nedeni bilinmiyor. Diğer iki uyarının süresi, yükün başlama saati veya uyarı saati kaydedilmediği için hesaplanamadı.
- **Bellek:** Eşik geçici olarak 2000 MB yapıldı. PKB kullanılabilir belleği 1540 MB, `free -m` ise 1541 MB gösterdi. Uyarı, yükün başından 18,1–19,1 sn sonra geldi ve PKB sayacı 16 sn'ydi.

### Birim testleri

`ec6b9f9` sürümünde, Pardus'ta `python3 -m pytest -q tests` komutuyla **135 testin hepsi geçti**. Bu sayıya ekipteki herkesin testleri dahildir. Sonraki değişikliklerde (`783264b` ve bu raporun eklendiği sürüm) çalışan kod değişmedi. Yalnızca belgeler, sonuç dosyaları ve bir betiğin açıklaması güncellendi.

## 5. Yapılmayan testler ve sınırlamalar

- **30 dakikalık yanlış alarm testi yapılmadı.** Bu ölçütün sağlandığı söylenemez. Betik hazır: `python3 scripts/yanlis_alarm.py`.
- **Servisin uyarıdan sonra önceliği kendiliğinden düşürmesi denenmedi.**
- CPU gecikmesi, yükün başından ölçüldüğünde hedefi tutmadı.
- Deneme sayıları azdır: her CPU grubunda 10, her bellek grubunda 3, öncelik testindeki her durumda 5.
- Yük testlerinde stress-ng, beyaz liste testinde ise yapay süreçler kullanıldı. Gerçek uygulamalar farklı davranabilir.
- Zamanlama uyarıları yüzünden, süreye bağlı sonuçlar fiziksel bir bilgisayarda farklı çıkabilir. Bu ayrıca ölçülmedi.

## 6. Testleri tekrarlama

Önce [kurulum yönergesini](kurulum.md), ardından [betik yönergesini](../scripts/README.md) izleyin. Yeni sonuçlardan özet tablosunu oluşturmak için `python3 scripts/ozet.py` komutunu çalıştırın. Bu komut yalnızca [test-sonuclari.md](test-sonuclari.md) dosyasını günceller. **Bu rapordaki sayılar elle güncellenmelidir.**

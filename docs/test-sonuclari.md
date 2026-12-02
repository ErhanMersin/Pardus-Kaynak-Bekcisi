# Test sonuçları

Bu dosyayı `python3 scripts/ozet.py` üretir; elle değiştirmeyin. Testlerin nasıl yapıldığı [scripts/README.md](../scripts/README.md) dosyasında, ham veriler `sonuclar/` klasöründedir. Her testin bütün çalıştırmaları tarih sırasıyla listelenir.

## CPU tespiti

### 2026-12-01 18:05:27

> **Sonradan eklenen not:** Ölçülen kod 0.1.1 değil 0.1.0'dır: 0.1.1 kurulduktan sonra servis yeniden başlatılmamıştı. Ortam satırındaki sürüm yalnızca kurulu paketi gösterir. CPU kuralı iki sürümde aynıdır.

> **Sonradan eklenen not:** 9. denemede PKB sayacı 33 sn'dir; sayacın sıfırlanması bunu açıklamaz. Betiğin örnekleri bu denemenin 19,8. saniyesinden sonra seyrekleşti. VirtualBox günlüğünde yaklaşık aynı anda (18:04:42) 60 sn'lik zaman farkını kapatmaktan vazgeçme kaydı, 18:04:49'da da Pardus'tan 4 sn sinyal alınamadığı kaydı var. PKB günlüğünde hata yok. Neden büyük olasılıkla sanal makinenin zamanlamasıdır, ama bu kesin kanıt değildir.

| Kontrol | Hedef | Ölçülen | Durum |
|---|---|---|---|
| CPU: doğru süreç için uyarı | 10/10 | 10/10 | SAĞLANDI |
| CPU: gecikme (PKB sayacı) | en fazla 17 sn | 9/10 deneme; en düşük 16.00, ortanca 16.00, en yüksek 33.00 sn | SAĞLANMADI |
| CPU: gecikme (yükün başından) | en fazla 17 sn | 0/10 deneme; en düşük 18.03, ortanca 19.41, en yüksek 36.64 sn | SAĞLANMADI |

- İşçinin CPU kullanımı 2 saniyelik bir aralıkta %90 veya altına inen denemeler: 7, 8, 9. İnen denemelerde PKB'nin sayacı sıfırlanmış olabilir.
- Ortam: Pardus GNU/Linux 25 (yirmibes), çekirdek 6.12.118+deb13-amd64, 4 işlemci, 3921 MB RAM, sanallaştırma: oracle, Python 3.13.5, pkb paketi 0.1.1, stress-ng, version 0.19.02 (gcc 14.2.0, x86_64 Linux 6.12.118+deb13-amd64)
- Ayarlar: ölçüm aralığı 2 sn; CPU %90 / 15 sn; bellek 400 MB / 15 sn; cooldown 60 sn
- Ham veri: `sonuclar/cpu_tespit_20261201-180527.csv`, `sonuclar/cpu_tespit_20261201-180527_ornekler.csv`

### 2026-12-01 18:31:59

> **Sonradan eklenen not:** 1. denemede yükün başından 36,5 sn geçti, PKB sayacı ise 15 sn'dir. Aynı denemede işçinin CPU kullanımı eşiğin altına indi; bu, sayacın sıfırlanmış olmasıyla uyumludur ama kesin kanıt değildir. Test sırasında VirtualBox günlüğünde Pardus'tan 4 sn sinyal alınamadığı (18:29:30) ve 60 sn'lik zaman farkını kapatmaktan vazgeçildiği (18:30:24) kayıtları var. Bu kayıtlar 1. denemeyle eşleştirilemedi.

| Kontrol | Hedef | Ölçülen | Durum |
|---|---|---|---|
| CPU: doğru süreç için uyarı | 10/10 | 10/10 | SAĞLANDI |
| CPU: gecikme (PKB sayacı) | en fazla 17 sn | 10/10 deneme; en düşük 15.00, ortanca 16.00, en yüksek 17.00 sn | SAĞLANDI |
| CPU: gecikme (yükün başından) | en fazla 17 sn | 0/10 deneme; en düşük 18.15, ortanca 19.23, en yüksek 36.52 sn | SAĞLANMADI |

- İşçinin CPU kullanımı 2 saniyelik bir aralıkta %90 veya altına inen denemeler: 1, 4. İnen denemelerde PKB'nin sayacı sıfırlanmış olabilir. Sıfırlanma yalnızca yükün başından ölçülen gecikmeyi uzatır, PKB sayacını uzatmaz.
- Betiğin kendi örnekleri arasındaki en uzun boşluk: 1.4 sn (normalde 1 sn'nin altındadır; uzun boşluk sistemin duraksadığını gösterebilir).
- Ortam: Pardus GNU/Linux 25 (yirmibes), çekirdek 6.12.118+deb13-amd64, 4 işlemci, 3921 MB RAM, sanallaştırma: oracle, Python 3.13.5, pkb paketi 0.1.1, stress-ng, version 0.19.02 (gcc 14.2.0, x86_64 Linux 6.12.118+deb13-amd64)
- Ayarlar: ölçüm aralığı 2 sn; CPU %90 / 15 sn; bellek 400 MB / 15 sn; cooldown 60 sn
- Ham veri: `sonuclar/cpu_tespit_20261201-183159.csv`, `sonuclar/cpu_tespit_20261201-183159_ornekler.csv`

### 2026-12-02 11:47:06

> **Sonradan eklenen not:** 5., 9. ve 10. denemelerde yükün başından 17 sn aşıldı; üçünde de PKB sayacı 16 sn'dir. 5. ve 9. denemelerde işçinin CPU süresi 1–2 sn hiç artmadı, sonraki saniyede ise 2–3 sn arttı. Tek çekirdekli bir yük saniyede 1 sn'den fazla CPU harcayamayacağı için işçi aralıksız çalışmış, Pardus'un CPU süresi hesabı sanal makinede gecikmeli güncellenmiştir. PKB'nin sayacı bu yüzden büyük olasılıkla sıfırlandı. 10. denemede işçi 1,4 sn geç başladı ve betik birçok kez 1–2 sn'de bir örnek alabildi; sanal makine yavaşlamıştır. Fiziksel bilgisayarda denenmediği için neden kesin değildir.

| Kontrol | Hedef | Ölçülen | Durum |
|---|---|---|---|
| CPU: doğru süreç için uyarı | 10/10 | 10/10 | SAĞLANDI |
| CPU: gecikme (PKB sayacı) | en fazla 17 sn | 10/10 deneme; en düşük 15.00, ortanca 15.00, en yüksek 16.00 sn | SAĞLANDI |
| CPU: gecikme (yükün başından) | en fazla 17 sn | 7/10 deneme; en düşük 15.17, ortanca 15.89, en yüksek 21.09 sn | SAĞLANMADI |

- İşçinin CPU kullanımı 1 saniyelik bir aralıkta %90 veya altına inen denemeler: 2, 3, 4, 5, 8, 9. İnen denemelerde PKB'nin sayacı sıfırlanmış olabilir. Sıfırlanma yalnızca yükün başından ölçülen gecikmeyi uzatır, PKB sayacını uzatmaz.
- Betiğin kendi örnekleri arasındaki en uzun boşluk: 2.0 sn (normalde 1 sn'nin altındadır; uzun boşluk sistemin duraksadığını gösterebilir).
- Ortam: Pardus GNU/Linux 25 (yirmibes), çekirdek 6.12.118+deb13-amd64, 4 işlemci, 3921 MB RAM, sanallaştırma: oracle, Python 3.13.5, pkb paketi 0.1.2, stress-ng, version 0.19.02 (gcc 14.2.0, x86_64 Linux 6.12.118+deb13-amd64)
- Ayarlar: ölçüm aralığı 1 sn; CPU %90 / 15 sn; bellek 400 MB / 15 sn; cooldown 60 sn
- Ham veri: `sonuclar/cpu_tespit_20261202-114706.csv`, `sonuclar/cpu_tespit_20261202-114706_ornekler.csv`

## Bellek tespiti

### 2026-12-01 18:09:53

> **Sonradan eklenen not:** Ölçülen kod 0.1.1 değil 0.1.0'dır: 0.1.1 kurulduktan sonra servis yeniden başlatılmamıştı. Ortam satırındaki sürüm yalnızca kurulu paketi gösterir. 0.1.0'ın bellek uyarısında süreç bilgisi yoktur; süreç kontrolleri bu yüzden sağlanmadı.

| Kontrol | Hedef | Ölçülen | Durum |
|---|---|---|---|
| Bellek: uyarı (400 MB eşiği) | 3/3 (uyarı gelir) | 3/3 | SAĞLANDI |
| Bellek: doğru süreç | 3/3 (stress-ng-vm ve doğru PID) | 0/3 | SAĞLANMADI |
| Bellek: süreç belleği | 3/3 (fark en fazla %10) | 0/3 | SAĞLANMADI |
| Bellek: sistemdeki kullanılabilir bellek | 3/3 (fark en fazla 50 MB) | 3/3 | SAĞLANDI |

- Gecikme için öneride sınır yok. Eşiğin altına inilmesinden uyarıya kadar: en düşük 16.22, ortanca 16.36, en yüksek 17.25 sn; yükün başından: en düşük 16.83, ortanca 16.98, en yüksek 22.40 sn.
- Fark sınırları (MB ve %) öneride yok, bu test için seçildi. Uyarı 1 GB ve üzerini tek ondalıkla yazdığı için süreç belleğinde yuvarlama farkı oluşur.
- Ortam: Pardus GNU/Linux 25 (yirmibes), çekirdek 6.12.118+deb13-amd64, 4 işlemci, 3921 MB RAM, sanallaştırma: oracle, Python 3.13.5, pkb paketi 0.1.1, stress-ng, version 0.19.02 (gcc 14.2.0, x86_64 Linux 6.12.118+deb13-amd64)
- Ayarlar: ölçüm aralığı 2 sn; CPU %90 / 15 sn; bellek 400 MB / 15 sn; cooldown 60 sn
- Ham veri: `sonuclar/bellek_tespit_20261201-180953.csv`, `sonuclar/bellek_tespit_20261201-180953_ornekler.csv`

### 2026-12-01 18:36:33

| Kontrol | Hedef | Ölçülen | Durum |
|---|---|---|---|
| Bellek: uyarı (400 MB eşiği) | 3/3 (uyarı gelir) | 3/3 | SAĞLANDI |
| Bellek: doğru süreç | 3/3 (stress-ng-vm ve doğru PID) | 3/3 | SAĞLANDI |
| Bellek: süreç belleği | 3/3 (fark en fazla %10) | 3/3 | SAĞLANDI |
| Bellek: sistemdeki kullanılabilir bellek | 3/3 (fark en fazla 50 MB) | 3/3 | SAĞLANDI |

- Gecikme için öneride sınır yok. Eşiğin altına inilmesinden uyarıya kadar: en düşük 15.48, ortanca 16.34, en yüksek 17.37 sn; yükün başından: en düşük 16.97, ortanca 17.02, en yüksek 23.56 sn.
- Fark sınırları (MB ve %) öneride yok, bu test için seçildi. Uyarı 1 GB ve üzerini tek ondalıkla yazdığı için süreç belleğinde yuvarlama farkı oluşur.
- Ortam: Pardus GNU/Linux 25 (yirmibes), çekirdek 6.12.118+deb13-amd64, 4 işlemci, 3921 MB RAM, sanallaştırma: oracle, Python 3.13.5, pkb paketi 0.1.1, stress-ng, version 0.19.02 (gcc 14.2.0, x86_64 Linux 6.12.118+deb13-amd64)
- Ayarlar: ölçüm aralığı 2 sn; CPU %90 / 15 sn; bellek 400 MB / 15 sn; cooldown 60 sn
- Ham veri: `sonuclar/bellek_tespit_20261201-183633.csv`, `sonuclar/bellek_tespit_20261201-183633_ornekler.csv`

## Beyaz liste

### 2026-12-01 18:06:22

> **Sonradan eklenen not:** Ölçülen kod 0.1.1 değil 0.1.0'dır: 0.1.1 kurulduktan sonra servis yeniden başlatılmamıştı. Ortam satırındaki sürüm yalnızca kurulu paketi gösterir.

| Kontrol | Hedef | Ölçülen | Durum |
|---|---|---|---|
| Beyaz liste: listedeki süreç uyarı vermez | 0 uyarı (kontrol süreci uyarı verir) | xfdesktop: 0 uyarı (ort. CPU %99.8); pkb-kontrol: 1 uyarı (ort. CPU %100.0) | SAĞLANDI |

- Ortam: Pardus GNU/Linux 25 (yirmibes), çekirdek 6.12.118+deb13-amd64, 4 işlemci, 3921 MB RAM, sanallaştırma: oracle, Python 3.13.5, pkb paketi 0.1.1, stress-ng, version 0.19.02 (gcc 14.2.0, x86_64 Linux 6.12.118+deb13-amd64)
- Ayarlar: ölçüm aralığı 2 sn; CPU %90 / 15 sn; bellek 400 MB / 15 sn; cooldown 60 sn
- Ham veri: `sonuclar/beyaz_liste_20261201-180622.csv`

### 2026-12-01 18:32:53

| Kontrol | Hedef | Ölçülen | Durum |
|---|---|---|---|
| Beyaz liste: listedeki süreç uyarı vermez | 0 uyarı (kontrol süreci uyarı verir) | xfdesktop: 0 uyarı (ort. CPU %99.9); pkb-kontrol: 1 uyarı (ort. CPU %99.9) | SAĞLANDI |

- Ortam: Pardus GNU/Linux 25 (yirmibes), çekirdek 6.12.118+deb13-amd64, 4 işlemci, 3921 MB RAM, sanallaştırma: oracle, Python 3.13.5, pkb paketi 0.1.1, stress-ng, version 0.19.02 (gcc 14.2.0, x86_64 Linux 6.12.118+deb13-amd64)
- Ayarlar: ölçüm aralığı 2 sn; CPU %90 / 15 sn; bellek 400 MB / 15 sn; cooldown 60 sn
- Ham veri: `sonuclar/beyaz_liste_20261201-183253.csv`

## Yanlış alarm

### 2026-12-02 15:44:01

| Kontrol | Hedef | Ölçülen | Durum |
|---|---|---|---|
| Yanlış alarm: 30 dk normal kullanım | en fazla 1 | 30.0 dk'da 0 uyarı | SAĞLANDI |
| Yanlış alarm: beyaz listedeki süreçler | 0 uyarı | 0 uyarı | SAĞLANDI |

- Testteki bütün uyarılar yanlış alarm sayılır. Uyarıya neden olan süreçler ham verideki CSV dosyasındadır (uyarı yoksa CSV oluşmaz).
- Ortam: Pardus GNU/Linux 25 (yirmibes), çekirdek 6.12.111+deb13-amd64, 4 işlemci, 3921 MB RAM, sanallaştırma: oracle, Python 3.13.5, pkb paketi 0.1.2, stress-ng yok
- Ayarlar: ölçüm aralığı 1 sn; CPU %90 / 15 sn; bellek 400 MB / 15 sn; cooldown 60 sn
- Ham veri: yok

## Servis yükü

### 2026-12-01 18:00:46

> **Sonradan eklenen not:** Ölçülen kod 0.1.1 değil 0.1.0'dır: 0.1.1 kurulduktan sonra servis yeniden başlatılmamıştı. Ortam satırındaki sürüm yalnızca kurulu paketi gösterir.

| Kontrol | Hedef | Ölçülen | Durum |
|---|---|---|---|
| Servis yükü: CPU (boşta) | %1'in altında | ortalama %0.27 | SAĞLANDI |
| Servis yükü: bellek (RSS) | 30 MB'ın altında | en yüksek 17.0 MB | SAĞLANDI |

- Süre: 300 sn. Sistem geneli CPU ortalaması: %0.3 (boşta sayılması için %10'un altında olmalı; bu sınır öneride yok, test için seçildi).
- PKB'nin CPU yüzdesi bir çekirdeğe göredir (top ile aynı ölçek). MB = 1024 × 1024 bayt.
- Ortam: Pardus GNU/Linux 25 (yirmibes), çekirdek 6.12.118+deb13-amd64, 4 işlemci, 3921 MB RAM, sanallaştırma: oracle, Python 3.13.5, pkb paketi 0.1.1, stress-ng, version 0.19.02 (gcc 14.2.0, x86_64 Linux 6.12.118+deb13-amd64)
- Ayarlar: ölçüm aralığı 2 sn; CPU %90 / 15 sn; bellek 400 MB / 15 sn; cooldown 60 sn
- Ham veri: `sonuclar/servis_yuku_20261201-180046.csv`

### 2026-12-01 18:27:13

| Kontrol | Hedef | Ölçülen | Durum |
|---|---|---|---|
| Servis yükü: CPU (boşta) | %1'in altında | ortalama %0.22 | SAĞLANDI |
| Servis yükü: bellek (RSS) | 30 MB'ın altında | en yüksek 17.1 MB | SAĞLANDI |

- Süre: 300 sn. Sistem geneli CPU ortalaması: %0.2 (boşta sayılması için %10'un altında olmalı; bu sınır öneride yok, test için seçildi).
- PKB'nin CPU yüzdesi bir çekirdeğe göredir (top ile aynı ölçek). MB = 1024 × 1024 bayt.
- Ortam: Pardus GNU/Linux 25 (yirmibes), çekirdek 6.12.118+deb13-amd64, 4 işlemci, 3921 MB RAM, sanallaştırma: oracle, Python 3.13.5, pkb paketi 0.1.1, stress-ng, version 0.19.02 (gcc 14.2.0, x86_64 Linux 6.12.118+deb13-amd64)
- Ayarlar: ölçüm aralığı 2 sn; CPU %90 / 15 sn; bellek 400 MB / 15 sn; cooldown 60 sn
- Ham veri: `sonuclar/servis_yuku_20261201-182713.csv`

### 2026-12-02 11:52:34

| Kontrol | Hedef | Ölçülen | Durum |
|---|---|---|---|
| Servis yükü: CPU (boşta) | %1'in altında | ortalama %0.50 | SAĞLANDI |
| Servis yükü: bellek (RSS) | 30 MB'ın altında | en yüksek 17.1 MB | SAĞLANDI |

- Süre: 300 sn. Sistem geneli CPU ortalaması: %0.1 (boşta sayılması için %10'un altında olmalı; bu sınır öneride yok, test için seçildi).
- PKB'nin CPU yüzdesi bir çekirdeğe göredir (top ile aynı ölçek). MB = 1024 × 1024 bayt.
- Ortam: Pardus GNU/Linux 25 (yirmibes), çekirdek 6.12.118+deb13-amd64, 4 işlemci, 3921 MB RAM, sanallaştırma: oracle, Python 3.13.5, pkb paketi 0.1.2, stress-ng, version 0.19.02 (gcc 14.2.0, x86_64 Linux 6.12.118+deb13-amd64)
- Ayarlar: ölçüm aralığı 1 sn; CPU %90 / 15 sn; bellek 400 MB / 15 sn; cooldown 60 sn
- Ham veri: `sonuclar/servis_yuku_20261202-115234.csv`

## Öncelik etkisi (ek işlev)

### 2026-12-01 18:40:31

| Kontrol | Hedef | Ölçülen | Durum |
|---|---|---|---|
| Öncelik etkisi (aynı oturum) | ölçülebilir iyileşme (düşük öncelikteki en uzun süre, normaldeki en kısadan az) | ortanca 5.65 → 4.67 sn (değişim %-17); yüksüz 3.48 sn | SAĞLANMADI |

- Normal öncelik: en düşük 4.64, ortanca 5.65, en yüksek 6.42 sn. Düşük öncelik (nice 10): en düşük 4.49, ortanca 4.67, en yüksek 5.70 sn.
- Arka plan yükü: 4 stress-ng işçisi, aynı oturum. Autogroup: açık.
- Öncelik, kurulu paketteki pkb.actions.apply() ile düşürüldü; servisin uyarıdan eyleme kadar bütün akışı bu testte ölçülmez.
- Ortam: Pardus GNU/Linux 25 (yirmibes), çekirdek 6.12.118+deb13-amd64, 4 işlemci, 3921 MB RAM, sanallaştırma: oracle, Python 3.13.5, pkb paketi 0.1.1, stress-ng, version 0.19.02 (gcc 14.2.0, x86_64 Linux 6.12.118+deb13-amd64)
- Ayarlar: ölçüm aralığı 2 sn; CPU %90 / 15 sn; bellek 400 MB / 15 sn; cooldown 60 sn
- Ham veri: `sonuclar/oncelik_etkisi_20261201-184031.csv`

### 2026-12-01 18:45:41

| Kontrol | Hedef | Ölçülen | Durum |
|---|---|---|---|
| Öncelik etkisi (ayrı oturum) | ölçülebilir iyileşme (düşük öncelikteki en uzun süre, normaldeki en kısadan az) | ortanca 10.58 → 7.29 sn (değişim %-31); yüksüz 4.45 sn | SAĞLANDI |

- Normal öncelik: en düşük 9.35, ortanca 10.58, en yüksek 11.51 sn. Düşük öncelik (nice 10): en düşük 7.05, ortanca 7.29, en yüksek 7.52 sn.
- Arka plan yükü: 4 stress-ng işçisi, ayrı oturum. Autogroup: açık.
- Öncelik, kurulu paketteki pkb.actions.apply() ile düşürüldü; servisin uyarıdan eyleme kadar bütün akışı bu testte ölçülmez.
- Ortam: Pardus GNU/Linux 25 (yirmibes), çekirdek 6.12.118+deb13-amd64, 4 işlemci, 3921 MB RAM, sanallaştırma: oracle, Python 3.13.5, pkb paketi 0.1.1, stress-ng, version 0.19.02 (gcc 14.2.0, x86_64 Linux 6.12.118+deb13-amd64)
- Ayarlar: ölçüm aralığı 2 sn; CPU %90 / 15 sn; bellek 400 MB / 15 sn; cooldown 60 sn
- Ham veri: `sonuclar/oncelik_etkisi_20261201-184541.csv`

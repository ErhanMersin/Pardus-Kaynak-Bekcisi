# Ölçüm betikleri

Betikler, **paketten kurulup çalışan** PKB servisini önerideki başarı ölçütlerine göre test eder. Uyarıları journald'dan okur; CPU ve bellek değerlerini PKB'nin kodundan bağımsız olarak `/proc` üzerinden ölçer.

## Hazırlık

1. PKB'yi [kurulum yönergesine](../docs/kurulum.md) göre kurun ve servisi başlatın.
2. stress-ng'yi kurun: `sudo apt install stress-ng`
3. Elle başlatılmış başka bir PKB varsa kapatın.
4. Komutları proje klasöründe, `sudo` kullanmadan ve teker teker çalıştırın. Testleri aynı anda çalıştırmayın.

PKB'nin kodu veya ayar dosyası servis başladıktan sonra değiştiyse (örneğin paket güncellendiyse) betikler çalışmaz. Önce `systemctl --user daemon-reload; systemctl --user restart pkb` çalıştırın.

## Testler

| Komut | Ne ölçer? | Yaklaşık süre |
|---|---|---|
| `python3 scripts/servis_yuku.py` | Boştayken servisin CPU ve bellek kullanımı | 5 dk |
| `python3 scripts/cpu_tespit.py` | Doğru süreç için uyarı ve gecikme (10 deneme) | 4–5 dk; uyarı gelmezse daha uzun |
| `python3 scripts/beyaz_liste.py` | Beyaz listedeki süreç uyarı vermiyor mu? | 1 dk |
| `python3 scripts/bellek_tespit.py` | Gerçek bellek eşiğinde doğru süreç ve değer (3 deneme) | 3–4 dk |
| `python3 scripts/oncelik_etkisi.py` | Öncelik düşürmenin ön plandaki işe etkisi (ek işlev) | 2–3 dk |
| `python3 scripts/yanlis_alarm.py` | 30 dakikalık normal kullanımdaki uyarılar | 30 dk |
| `python3 scripts/ozet.py` | Sonuçlardan `docs/test-sonuclari.md` dosyasını üretir | birkaç saniye |

Seçenekleri görmek için: `python3 scripts/cpu_tespit.py --help` (diğer ölçüm betiklerinde de çalışır; `ozet.py` seçenek almaz).

- **Servis yükü:** Test sırasında bilgisayarı kullanmayın. Sistem geneli CPU ortalaması %10 veya üzerindeyse sonuç geçersiz sayılır.
- **Bellek:** Kullanılabilir belleği gerçek eşiğin yaklaşık 100 MB altına indirir. Açık işlerinizi kaydedin ve büyük programları kapatın. Kullanılabilir bellek 150 MB'ın altına inerse betik yükü durdurur. Bu bir güvenlik önlemidir, sistemin yavaşlamayacağını garanti etmez.
- **Öncelik etkisi:** Autogroup, `nice` değerinin oturumlar arasındaki etkisini değiştirebilir; bu, sistemin cgroup düzenine de bağlıdır. Bu yüzden testi hem normal hem de `--ayri-oturum` ile çalıştırın. İki çalıştırma farklı zamanlarda yapıldığı için sürelerini birbiriyle değil, her birini kendi içinde karşılaştırın.
- **Yanlış alarm:** Tarayıcı, ofis ve terminali normal kullanın. stress-ng gibi yük programları çalıştırmayın. Test 30 dakikadan önce biterse sonuç geçersiz sayılır.

## Ölçüm yöntemi

- **CPU gecikmesi iki şekilde verilir.** *Yükün başından* gecikme, stress-ng'nin başlatıldığı andan uyarının günlüğe yazıldığı ana kadardır. *PKB sayacı* ise uyarı metnindeki süredir ve eşiğin aşıldığını gören ilk ölçümden başlar. Öneride sürenin hangi andan başlayacağı yazmadığı için ikisi de 17 saniyelik (15 + 2) sınırla karşılaştırılır.
- **Her CPU denemesi farklı bir anda başlar.** Denemeler arasına rastgele bir bekleme eklenir. Böylece sonuçlar yükün PKB'nin ölçüm aralığının hep aynı anında başlamasına bağlı kalmaz.
- **Sayaç sıfırlanmış olabilir mi?** CPU testi, stress-ng işçisinin CPU süresini saniyede yaklaşık 10 kez kaydeder. Kullanım, PKB'nin ölçüm aralığı uzunluğundaki bir sürede eşiğe veya altına indiyse deneme işaretlenir. PKB'nin ölçüm anları bilinmediği için bu kesin kanıt değil, olası bir nedendir. Sıfırlanma PKB sayacını uzatmaz, yalnızca yükün başından ölçülen gecikmeyi uzatır. Betik kendi örnekleri arasındaki en uzun boşluğu da yazar; büyük bir boşluk sistemin o sırada duraksadığını gösterebilir.
- **Beyaz liste testinde bir kontrol süreci vardır.** Listede olmayan kontrol süreci aynı yükte uyarı vermezse sonuç geçersiz sayılır.
- **Bellekteki fark sınırları test için seçildi.** Kullanılabilir bellek için 50 MB, süreç belleği için %10 farka izin verilir. Uyarı 1 GB ve üzerini tek ondalıkla gösterdiği için yuvarlama farkı oluşur.
- **Öncelik testi eylemin etkisini ölçer.** Önceliği kurulu paketteki `pkb.actions.apply()` ile düşürür. Servisin uyarıdan eyleme kadar bütün akışını ölçmez. Düşük öncelikteki en uzun süre, normal önceliktekinin en kısasından azsa iyileşme var sayılır.

## Sonuçlar

Her çalıştırma `sonuclar/` klasörüne bir JSON özeti ve ham verileri içeren CSV dosyaları yazar. Yanlış alarm testinde uyarı gelmezse CSV oluşmaz. `ozet.py` geçersiz olanlar dahil bütün çalıştırmaları tabloya ekler; beğenilmeyen sonuçları silmeyin. Bir sonuç hakkında sonradan öğrenilenler, ham dosyalar değiştirilmeden `duzeltmeler.json` dosyasına yazılır ve tabloda sonucun üstünde gösterilir.

Dosyalara kullanıcı veya bilgisayar adı yazılmaz. Yanlış alarm sonuçlarında uyarıya neden olan programların adları bulunur; paylaşmadan önce kontrol edin.

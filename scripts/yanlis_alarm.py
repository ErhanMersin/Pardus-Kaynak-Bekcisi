"""Yanlış alarm testi: normal kullanım sırasında kaç uyarı geliyor?

Betik çalışırken bilgisayarı normal kullanın (tarayıcı, ofis, terminal);
stress-ng gibi yük programları çalıştırmayın. Betik servisin uyarılarını sayar.
Süre dolmadan Ctrl+C yapılırsa sonuç geçersiz olarak kaydedilir.

Çalıştırma: python3 scripts/yanlis_alarm.py [--dakika 30]
"""

import argparse
import time

import ortak

HEDEF_DAKIKA = 30
EN_FAZLA_ALARM = 1


def main():
    parser = argparse.ArgumentParser(description="Yanlış alarm testi")
    parser.add_argument("--dakika", type=float, default=HEDEF_DAKIKA,
                        help=f"test süresi (varsayılan ve öneride: {HEDEF_DAKIKA})")
    args = parser.parse_args()
    if args.dakika <= 0:
        parser.error("--dakika pozitif olmalı")

    ayarlar, pid = ortak.hazirlik()
    print(f"{args.dakika:g} dakikalık test başladı. Bilgisayarı normal kullanın.", flush=True)

    t0 = time.monotonic()
    bitis = t0 + args.dakika * 60
    sonraki_bilgi = t0 + 300
    servis_degisti = tamamlandi = False
    try:
        while time.monotonic() < bitis:
            time.sleep(min(10, max(0.1, bitis - time.monotonic())))
            if ortak.servis_degisti_mi(pid):
                servis_degisti = True
                print("Servis durdu ya da yeniden başladı; test bitiriliyor.")
                break
            if time.monotonic() >= sonraki_bilgi:
                sonraki_bilgi += 300
                print(f"Kalan: {(bitis - time.monotonic()) / 60:.0f} dk, "
                      f"uyarı: {len(ortak.uyarilar(t0))}", flush=True)
        else:
            tamamlandi = True
    except KeyboardInterrupt:
        print("\nTest yarıda kesildi.")
    gecen_dk = (time.monotonic() - t0) / 60

    gelen = ortak.uyarilar(t0)
    satirlar = [
        {"zaman_dk": round((u["zaman"] - t0) / 60, 2), "tur": u["tur"], "ad": u["ad"],
         "pid": u["pid"], "deger": u["deger"], "pkb_sayaci_s": u["sure"]}
        for u in gelen
    ]
    beyaz = [u for u in gelen if u["ad"] in ayarlar["whitelist"]]

    gecerli = tamamlandi and not servis_degisti and args.dakika >= HEDEF_DAKIKA
    kontroller = [
        ortak.kontrol(f"Yanlış alarm: {HEDEF_DAKIKA} dk normal kullanım",
                      f"en fazla {EN_FAZLA_ALARM}", f"{gecen_dk:.1f} dk'da {len(gelen)} uyarı",
                      ortak.durum(len(gelen) <= EN_FAZLA_ALARM) if gecerli else ortak.GECERSIZ),
        ortak.kontrol("Yanlış alarm: beyaz listedeki süreçler", "0 uyarı",
                      f"{len(beyaz)} uyarı",
                      ortak.durum(not beyaz) if gecerli else ortak.GECERSIZ),
    ]
    notlar = ["Testteki bütün uyarılar yanlış alarm sayılır. Uyarıya neden olan süreçler "
              "ham verideki CSV dosyasındadır (uyarı yoksa CSV oluşmaz)."]
    if not gecerli:
        notlar.append(f"Test geçersiz: {HEDEF_DAKIKA} dakika kesintisiz tamamlanmalı ve "
                      "servis bu sırada yeniden başlamamalı.")
    ortak.kaydet("yanlis_alarm", ayarlar, kontroller, {"": satirlar}, notlar)


if __name__ == "__main__":
    main()

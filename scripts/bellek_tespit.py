"""Bellek tespit testi: uyarıdaki süreç ve bellek değerleri doğru mu?

Kullanılabilir bellek, /etc/pkb/pkb.yaml'daki gerçek eşiğin biraz altına
(varsayılan: 100 MB) inecek kadar "stress-ng --vm" yükü başlatılır. Kullanılabilir
bellek güvenlik sınırının altına inerse yük hemen durdurulur.

Çalıştırma: python3 scripts/bellek_tespit.py [--tekrar 3] [--pay 100] [--evet]
"""

import argparse
import time

import ortak

ISCI_ADI = "stress-ng-vm"
GUVENLIK_MB = 150        # bunun altında yük hemen durdurulur
SISTEM_TOLERANSI_MB = 50  # kullanılabilir bellek için kabul edilen fark
RSS_TOLERANSI = 0.10     # süreç belleği için kabul edilen oran (uyarı GB'yi yuvarlar)


def en_yakin(ornekler, zaman):
    return min(ornekler, key=lambda o: abs(o["mutlak"] - zaman))


def bekle_cooldown(cooldown):
    """Önceki bellek uyarısının bekleme süresi dolana kadar bekler."""
    onceki = [u["zaman"] for u in ortak.uyarilar() if u["tur"] == "bellek"]
    if onceki:
        kalan = onceki[-1] + cooldown + 5 - time.monotonic()
        if kalan > 0:
            print(f"Önceki uyarının bekleme süresi için {kalan:.0f} sn bekleniyor...", flush=True)
            time.sleep(kalan)


def tek_deneme(no, ayarlar, pay):
    esik = ayarlar["memory"]["min_available_mb"]
    en_fazla = ayarlar["memory"]["duration_s"] + ortak.BEKLEME_PAYI_S
    miktar = int(ortak.bellek_mb() - (esik - pay))
    if miktar < 100:
        ortak.hata("Kullanılabilir bellek zaten eşiğe çok yakın. Açık programları kapatın.")

    isci = None
    ornekler = []
    uyari = None
    guvenlik = False

    t0 = time.monotonic()
    komut = ["stress-ng", "--vm", "1", "--vm-bytes", f"{miktar}M", "--vm-keep",
             "--oomable", "--timeout", f"{int(en_fazla) + 10}s"]
    with ortak.Yuk(komut) as yuk:
        sonraki_bakis = t0 + 1
        while uyari is None and time.monotonic() - t0 < en_fazla and not yuk.bitti_mi():
            kullanilabilir = ortak.bellek_mb()
            if kullanilabilir < GUVENLIK_MB:
                guvenlik = True
                break
            # stress-ng-vm adlı birden çok süreç olabilir; belleği tutan en büyüğüdür.
            adaylar = [(ortak.rss_mb(pid) or 0, pid)
                       for pid in ortak.isci_bul(yuk.pid, ISCI_ADI)]
            rss, isci = max(adaylar, default=(0, None))
            simdi = time.monotonic()
            ornekler.append({
                "tekrar": no, "mutlak": simdi, "zaman_s": round(simdi - t0, 3),
                "kullanilabilir_mb": round(kullanilabilir, 1),
                "isci_pid": isci, "isci_rss_mb": round(rss, 1),
                "bos_takas_mb": round(ortak.bellek_mb("SwapFree"), 1),
            })
            if simdi >= sonraki_bakis:
                sonraki_bakis += 1
                uyari = next((u for u in ortak.uyarilar(t0, satir=50) if u["tur"] == "bellek"),
                             None)
            time.sleep(0.2)

    altinda = next((o for o in ornekler if o["kullanilabilir_mb"] < esik), None)
    yakin = en_yakin(ornekler, uyari["zaman"]) if uyari and ornekler else None
    satir = {
        "tekrar": no,
        "yuk_mb": miktar,
        "uyari_geldi": uyari is not None,
        "guvenlik_durdurdu": guvenlik,
        "en_dusuk_kullanilabilir_mb": min((o["kullanilabilir_mb"] for o in ornekler),
                                          default=None),
        "bildirilen_kullanilabilir_mb": uyari["deger"] if uyari else None,
        "olculen_kullanilabilir_mb": yakin["kullanilabilir_mb"] if yakin else None,
        "bildirilen_ad": uyari["ad"] if uyari else None,
        "bildirilen_pid": uyari["pid"] if uyari else None,
        "gercek_pid": yakin["isci_pid"] if yakin else None,
        "bildirilen_rss_mb": round(uyari["rss_mb"], 1) if uyari and uyari["rss_mb"] else None,
        "olculen_rss_mb": yakin["isci_rss_mb"] if yakin else None,
        "gecikme_yuk_s": round(uyari["zaman"] - t0, 3) if uyari else None,
        "gecikme_esik_s": (round(uyari["zaman"] - altinda["mutlak"], 3)
                           if uyari and altinda else None),
        "pkb_sayaci_s": uyari["sure"] if uyari else None,
    }
    for o in ornekler:
        del o["mutlak"]
    return satir, ornekler


def surec_dogru(s):
    return (s["uyari_geldi"] and s["bildirilen_ad"] == ISCI_ADI
            and s["bildirilen_pid"] == s["gercek_pid"])


def sistem_degeri_dogru(s):
    return s["uyari_geldi"] and abs(
        s["bildirilen_kullanilabilir_mb"] - s["olculen_kullanilabilir_mb"]
    ) <= SISTEM_TOLERANSI_MB


def rss_dogru(s):
    if not surec_dogru(s) or not s["bildirilen_rss_mb"] or not s["olculen_rss_mb"]:
        return False
    return abs(s["bildirilen_rss_mb"] - s["olculen_rss_mb"]) <= RSS_TOLERANSI * s["olculen_rss_mb"]


def main():
    parser = argparse.ArgumentParser(description="Bellek tespit testi")
    parser.add_argument("--tekrar", type=int, default=3, help="deneme sayısı (varsayılan: 3)")
    parser.add_argument("--pay", type=int, default=100,
                        help="eşiğin kaç MB altına inileceği (varsayılan: 100)")
    parser.add_argument("--evet", action="store_true", help="onay sormadan başla")
    args = parser.parse_args()
    if args.tekrar < 1 or args.pay < 1:
        parser.error("--tekrar ve --pay en az 1 olmalı")

    ayarlar, servis_pid = ortak.hazirlik("stress-ng")
    if ISCI_ADI in ayarlar["whitelist"]:
        ortak.hata(f"{ISCI_ADI} beyaz listede; uyarıda süreç olarak gösterilmez.")
    esik = ayarlar["memory"]["min_available_mb"]
    if esik - args.pay < GUVENLIK_MB + 50:
        ortak.hata(f"Hedef ({esik - args.pay:g} MB) güvenlik sınırına ({GUVENLIK_MB} MB) "
                   "çok yakın. Daha küçük bir --pay verin.")

    print(f"Kullanılabilir bellek: {ortak.bellek_mb():.0f} MB, eşik: {esik:g} MB")
    print(f"Her denemede kullanılabilir bellek yaklaşık {esik - args.pay:g} MB'a inecek. "
          f"{GUVENLIK_MB} MB'ın altına inerse yük durdurulur.")
    print("Pardus bu sırada yavaşlayabilir. Açık işlerinizi kaydedin.")
    if not args.evet and input("Devam edilsin mi? [e/h] ").strip().lower() != "e":
        ortak.hata("iptal edildi")

    satirlar, ornekler = [], []
    for no in range(1, args.tekrar + 1):
        bekle_cooldown(ayarlar["cooldown_s"])
        time.sleep(2 * ayarlar["interval_s"])  # önceki yükten sonra sayaç sıfırlansın
        satir, ham = tek_deneme(no, ayarlar, args.pay)
        satirlar.append(satir)
        ornekler.extend(ham)
        print(f"{no}/{args.tekrar}: uyarı={'geldi' if satir['uyari_geldi'] else 'gelmedi'}, "
              f"süreç={satir['bildirilen_ad']} (PID {satir['bildirilen_pid']}), "
              f"en düşük kullanılabilir={satir['en_dusuk_kullanilabilir_mb']} MB", flush=True)
        if satir["guvenlik_durdurdu"]:
            print("Güvenlik sınırına inildi; kalan denemeler yapılmayacak.")
            break

    n = args.tekrar
    gelen = [s for s in satirlar if s["uyari_geldi"]]

    def sayim(ad, hedef, uygun_mu):
        uygun = sum(bool(uygun_mu(s)) for s in satirlar)
        return ortak.kontrol(ad, f"{n}/{n} ({hedef})", f"{uygun}/{n}", ortak.durum(uygun == n))

    kontroller = [
        sayim(f"Bellek: uyarı ({esik:g} MB eşiği)", "uyarı gelir", lambda s: s["uyari_geldi"]),
        sayim("Bellek: doğru süreç", f"{ISCI_ADI} ve doğru PID", surec_dogru),
        sayim("Bellek: süreç belleği", f"fark en fazla %{RSS_TOLERANSI * 100:.0f}", rss_dogru),
        sayim("Bellek: sistemdeki kullanılabilir bellek",
              f"fark en fazla {SISTEM_TOLERANSI_MB} MB", sistem_degeri_dogru),
    ]
    notlar = [
        "Gecikme için öneride sınır yok. Eşiğin altına inilmesinden uyarıya kadar: "
        + ortak.aralik([s["gecikme_esik_s"] for s in gelen if s["gecikme_esik_s"] is not None])
        + "; yükün başından: " + ortak.aralik([s["gecikme_yuk_s"] for s in gelen]) + ".",
        "Fark sınırları (MB ve %) öneride yok, bu test için seçildi. Uyarı 1 GB ve üzerini "
        "tek ondalıkla yazdığı için süreç belleğinde yuvarlama farkı oluşur.",
    ]
    if any(s["guvenlik_durdurdu"] for s in satirlar):
        notlar.append("Güvenlik sınırına inildiği için test erken durduruldu.")
    if ortak.servis_degisti_mi(servis_pid):
        notlar.append("Servis ölçüm sırasında durdu ya da yeniden başladı; sonuç geçersiz.")
        for k in kontroller:
            k["durum"] = ortak.GECERSIZ
    ortak.kaydet("bellek_tespit", ayarlar, kontroller,
                 {"": satirlar, "ornekler": ornekler}, notlar)


if __name__ == "__main__":
    main()

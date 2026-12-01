"""CPU tespit testi: doğru süreç için uyarı geliyor mu, ne kadar sürüyor?

Her tekrarda "stress-ng --cpu 1" başlatılır ve servisin uyarısı beklenir.
İki gecikme ayrı ayrı raporlanır:
  - yük başından: stress-ng başlatıldığı andan uyarının günlüğe yazıldığı ana
  - PKB sayacı: uyarı metnindeki süre (eşiğin aşıldığını gören ilk ölçümden)

Çalıştırma: python3 scripts/cpu_tespit.py [--tekrar 10]
"""

import argparse
import random
import time

import ortak

ISCI_ADI = "stress-ng-cpu"


def tek_deneme(no, ayarlar):
    esik = ayarlar["cpu"]["threshold_percent"]
    aralik_s = ayarlar["interval_s"]
    en_fazla = ayarlar["cpu"]["duration_s"] + ortak.BEKLEME_PAYI_S
    isci = None
    ornekler = []  # (zaman, işçinin toplam CPU saniyesi)
    uyari = None

    t0 = time.monotonic()
    # --timeout: betik beklenmedik biçimde kapansa bile yük sonsuza dek sürmesin.
    with ortak.Yuk(["stress-ng", "--cpu", "1", "--timeout", f"{int(en_fazla) + 10}s"]) as yuk:
        sonraki_bakis = t0 + 1
        while uyari is None and time.monotonic() - t0 < en_fazla and not yuk.bitti_mi():
            if isci is None:
                bulunan = ortak.isci_bul(yuk.pid, ISCI_ADI)
                isci = bulunan[0] if bulunan else None
            else:
                bilgi = ortak.surec_oku(isci)
                if bilgi is not None and bilgi[2] > 0:
                    ornekler.append((time.monotonic(), bilgi[2]))
            if time.monotonic() >= sonraki_bakis:
                sonraki_bakis += 1
                uyari = next(
                    (u for u in ortak.uyarilar(t0, satir=50)
                     if u["tur"] == "cpu" and u["pid"] == isci), None,
                )
            time.sleep(0.1)

    en_dusuk = ortak.en_dusuk_cpu(ornekler, aralik_s)
    satir = {
        "tekrar": no,
        "isci_pid": isci,
        "uyari_geldi": uyari is not None,
        "bildirilen_ad": uyari["ad"] if uyari else None,
        "bildirilen_cpu": uyari["deger"] if uyari else None,
        "gecikme_yuk_s": round(uyari["zaman"] - t0, 3) if uyari else None,
        "pkb_sayaci_s": uyari["sure"] if uyari else None,
        "isci_basladi_s": round(ornekler[0][0] - t0, 3) if ornekler else None,
        "en_dusuk_cpu_yuzde": round(en_dusuk, 1) if en_dusuk is not None else None,
        "esige_indi": en_dusuk is not None and en_dusuk <= esik,
        # Örnekler yaklaşık 0,1 sn arayla alınır; büyük boşluk, betiğin de
        # o sırada çalışamadığını gösterir (ör. sanal makine duraksadı).
        "en_uzun_bosluk_s": round(max(
            (b[0] - a[0] for a, b in zip(ornekler, ornekler[1:])), default=0), 3),
    }
    ham = [
        {"tekrar": no, "zaman_s": round(t - t0, 3), "cpu_saniyesi": round(cpu, 2)}
        for t, cpu in ornekler
    ]
    return satir, ham


def main():
    parser = argparse.ArgumentParser(description="CPU tespit testi")
    parser.add_argument("--tekrar", type=int, default=10, help="deneme sayısı (varsayılan: 10)")
    args = parser.parse_args()
    if args.tekrar < 1:
        parser.error("--tekrar en az 1 olmalı")

    ayarlar, servis_pid = ortak.hazirlik("stress-ng")
    if ISCI_ADI in ayarlar["whitelist"]:
        ortak.hata(f"{ISCI_ADI} beyaz listede; uyarı gelmez.")
    sinir = ayarlar["cpu"]["duration_s"] + ortak.GECIKME_PAYI_S

    satirlar, ornekler = [], []
    for no in range(1, args.tekrar + 1):
        # Yük, PKB'nin ölçüm aralığının her seferinde farklı bir anında başlasın.
        time.sleep(2 * ayarlar["interval_s"] + random.uniform(0, ayarlar["interval_s"]))
        satir, ham = tek_deneme(no, ayarlar)
        satirlar.append(satir)
        ornekler.extend(ham)
        print(f"{no}/{args.tekrar}: yük başından {satir['gecikme_yuk_s']} sn, "
              f"PKB sayacı {satir['pkb_sayaci_s']} sn, "
              f"en düşük CPU %{satir['en_dusuk_cpu_yuzde']}", flush=True)

    gelen = [s for s in satirlar if s["uyari_geldi"]]
    dogru = sum(s["bildirilen_ad"] == ISCI_ADI for s in gelen)
    yuk = [s["gecikme_yuk_s"] for s in gelen]
    sayac = [s["pkb_sayaci_s"] for s in gelen]
    n = len(satirlar)

    def gecikme(ad, degerler):
        uygun = sum(d <= sinir for d in degerler)
        return ortak.kontrol(
            ad, f"en fazla {sinir:g} sn", f"{uygun}/{n} deneme; {ortak.aralik(degerler)}",
            ortak.durum(uygun == n),
        )

    kontroller = [
        ortak.kontrol("CPU: doğru süreç için uyarı", f"{n}/{n}", f"{dogru}/{n}",
                      ortak.durum(dogru == n)),
        gecikme("CPU: gecikme (PKB sayacı)", sayac),
        gecikme("CPU: gecikme (yükün başından)", yuk),
    ]
    inen = [str(s["tekrar"]) for s in satirlar if s["esige_indi"]]
    notlar = [
        f"İşçinin CPU kullanımı {ayarlar['interval_s']:g} saniyelik bir aralıkta "
        f"%{ayarlar['cpu']['threshold_percent']:g} veya altına inen denemeler: "
        + (", ".join(inen) if inen else "yok")
        + ". İnen denemelerde PKB'nin sayacı sıfırlanmış olabilir. Sıfırlanma yalnızca yükün "
        "başından ölçülen gecikmeyi uzatır, PKB sayacını uzatmaz.",
        "Betiğin kendi örnekleri arasındaki en uzun boşluk: "
        f"{max(s['en_uzun_bosluk_s'] for s in satirlar):.1f} sn (normalde 1 sn'nin altındadır; "
        "uzun boşluk sistemin duraksadığını gösterebilir).",
    ]
    gec = [str(s["tekrar"]) for s in gelen if s["pkb_sayaci_s"] > sinir]
    if gec:
        notlar.append(f"PKB sayacı sınırı aşan denemeler: {', '.join(gec)}. Nedeni bu testle "
                      "belirlenemez; ham verilere ve servis günlüğüne bakın.")
    if ortak.servis_degisti_mi(servis_pid):
        notlar.append("Servis ölçüm sırasında durdu ya da yeniden başladı; sonuç geçersiz.")
        for k in kontroller:
            k["durum"] = ortak.GECERSIZ
    ortak.kaydet("cpu_tespit", ayarlar, kontroller, {"": satirlar, "ornekler": ornekler}, notlar)


if __name__ == "__main__":
    main()

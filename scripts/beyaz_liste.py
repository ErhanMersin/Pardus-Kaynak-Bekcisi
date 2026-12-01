"""Beyaz liste testi: listedeki süreç yük üretse de uyarı gelmemeli.

Aynı CPU yükünü üreten iki süreç birlikte çalıştırılır. Birinin adı beyaz
listeden seçilir, diğeri listede olmayan bir kontrol süreci olur. Kontrol
süreci uyarı vermezse "uyarı gelmedi" sonucu bir şey kanıtlamaz; test geçersiz
sayılır. Süreçler adlarını /proc/self/comm ile değiştirir, bu yüzden ayar
dosyasını değiştirmek ya da gerçek masaüstü süreçlerine dokunmak gerekmez.

Çalıştırma: python3 scripts/beyaz_liste.py
"""

import argparse
import sys
import time

import ortak

KONTROL_ADI = "pkb-kontrol"
YUK_KODU = (
    "import sys, time\n"
    "open('/proc/self/comm', 'w').write(sys.argv[1])\n"
    "son = time.monotonic() + float(sys.argv[2])\n"
    "while time.monotonic() < son: pass\n"
)


def yuk_komutu(ad, sure):
    return [sys.executable, "-I", "-c", YUK_KODU, ad, str(sure)]


def main():
    parser = argparse.ArgumentParser(description="Beyaz liste testi")
    parser.add_argument("--ad", help="denenecek beyaz liste adı (varsayılan: xfdesktop)")
    args = parser.parse_args()

    ayarlar, servis_pid = ortak.hazirlik()
    liste = ayarlar["whitelist"]
    if not liste:
        ortak.hata("beyaz liste boş")
    ad = args.ad or ("xfdesktop" if "xfdesktop" in liste else liste[0])
    if ad not in liste:
        ortak.hata(f"{ad} beyaz listede değil: {', '.join(liste)}")
    if KONTROL_ADI in liste:
        ortak.hata(f"{KONTROL_ADI} beyaz listede olmamalı")

    esik = ayarlar["cpu"]["threshold_percent"]
    if esik >= 100:
        ortak.hata("Tek iş parçacıklı yük %100 veya üzeri CPU eşiğini aşamaz.")
    sure = ayarlar["cpu"]["duration_s"] + 30
    print(f"'{ad}' (beyaz listede) ve '{KONTROL_ADI}' {sure:g} sn çalışacak...", flush=True)

    t0 = time.monotonic()
    with ortak.Yuk(yuk_komutu(ad, sure + 30)) as beyaz, \
            ortak.Yuk(yuk_komutu(KONTROL_ADI, sure + 30)) as kontrol:
        pidler = {"beyaz": beyaz.pid, "kontrol": kontrol.pid}
        time.sleep(1)
        adlar = {k: (ortak.surec_oku(p) or (None,))[0] for k, p in pidler.items()}
        if adlar != {"beyaz": ad, "kontrol": KONTROL_ADI}:
            ortak.hata(f"süreç adları ayarlanamadı: {adlar}")
        ilk = {k: (time.monotonic(), ortak.surec_oku(p)[2]) for k, p in pidler.items()}
        time.sleep(sure - 1)
        # Süreçlerden biri erken kapandıysa CPU ortalaması hesaplanamaz.
        son = {k: (time.monotonic(), (ortak.surec_oku(p) or (None, None, None))[2])
               for k, p in pidler.items()}
    time.sleep(1)
    gelen = [u for u in ortak.uyarilar(t0) if u["tur"] == "cpu"]

    satirlar = []
    for k, pid in pidler.items():
        sonuc = [u for u in gelen if u["pid"] == pid]
        ort = (100 * (son[k][1] - ilk[k][1]) / (son[k][0] - ilk[k][0])
               if son[k][1] is not None else None)
        satirlar.append({
            "surec": k,
            "ad": adlar[k],
            "pid": pid,
            "beyaz_listede": k == "beyaz",
            "ortalama_cpu_yuzde": round(ort, 1) if ort is not None else None,
            "uyari_sayisi": len(sonuc),
            "ilk_uyari_s": round(sonuc[0]["zaman"] - t0, 3) if sonuc else None,
        })
    beyaz_satir, kontrol_satir = satirlar

    # İkisi de eşiğin üzerinde yük üretmediyse ya da kontrol uyarı vermediyse
    # karşılaştırma anlamsızdır.
    gecerli = (
        kontrol_satir["uyari_sayisi"] > 0
        and all((s["ortalama_cpu_yuzde"] or 0) > esik for s in satirlar)
        and not ortak.servis_degisti_mi(servis_pid)
    )
    kontroller = [ortak.kontrol(
        "Beyaz liste: listedeki süreç uyarı vermez", "0 uyarı (kontrol süreci uyarı verir)",
        f"{ad}: {beyaz_satir['uyari_sayisi']} uyarı "
        f"(ort. CPU %{beyaz_satir['ortalama_cpu_yuzde']}); "
        f"{KONTROL_ADI}: {kontrol_satir['uyari_sayisi']} uyarı "
        f"(ort. CPU %{kontrol_satir['ortalama_cpu_yuzde']})",
        ortak.durum(beyaz_satir["uyari_sayisi"] == 0) if gecerli else ortak.GECERSIZ,
    )]
    ortak.kaydet("beyaz_liste", ayarlar, kontroller, {"": satirlar})


if __name__ == "__main__":
    main()

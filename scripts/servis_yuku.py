"""Servis yükü testi: PKB boştayken ne kadar CPU ve bellek kullanıyor?

Çalışan servisin kendisi ölçülür (/proc/<PID>/stat ve /proc/<PID>/status).
Ölçüm sırasında sistem boşta kalmalı; açık programları kapatın ve bekleyin.

Çalıştırma: python3 scripts/servis_yuku.py [--sure 300]
"""

import argparse
import time

import ortak

CPU_SINIRI = 1.0      # %, bir çekirdeğe göre (top ölçeği)
BELLEK_SINIRI_MB = 30
BOSTA_SINIRI = 10.0   # sistem geneli CPU % ortalaması bunun altındaysa "boşta"


def main():
    parser = argparse.ArgumentParser(description="Servis yükü testi")
    parser.add_argument("--sure", type=int, default=300,
                        help="ölçüm süresi, saniye (varsayılan: 300)")
    args = parser.parse_args()
    if args.sure < 10:
        parser.error("--sure en az 10 olmalı")

    ayarlar, pid = ortak.hazirlik()
    print(f"Servis (PID {pid}) {args.sure} sn ölçülecek. Bu sırada bilgisayarı kullanmayın.",
          flush=True)
    time.sleep(5)  # komutu başlatmanın yarattığı yük geçsin

    t0 = time.monotonic()
    bilgi = ortak.surec_oku(pid)
    if bilgi is None:
        ortak.hata("servis süreci bulunamadı")
    cpu0 = onceki_cpu = bilgi[2]
    sistem0 = ortak.sistem_cpu()
    onceki_zaman = t0
    satirlar = []
    while time.monotonic() - t0 < args.sure:
        time.sleep(5)
        bilgi, rss = ortak.surec_oku(pid), ortak.rss_mb(pid)
        if bilgi is None or rss is None or ortak.servis_degisti_mi(pid):
            ortak.hata("servis ölçüm sırasında durdu ya da yeniden başladı")
        simdi = time.monotonic()
        satirlar.append({
            "zaman_s": round(simdi - t0, 1),
            "cpu_yuzde": round(100 * (bilgi[2] - onceki_cpu) / (simdi - onceki_zaman), 3),
            "rss_mb": round(rss, 2),
        })
        onceki_cpu, onceki_zaman = bilgi[2], simdi

    sistem1 = ortak.sistem_cpu()
    toplam = sistem1[0] - sistem0[0]
    sistem_yuzde = 100 * (toplam - (sistem1[1] - sistem0[1])) / toplam
    cpu = 100 * (onceki_cpu - cpu0) / (onceki_zaman - t0)
    en_yuksek_rss = max(s["rss_mb"] for s in satirlar)

    bosta = sistem_yuzde < BOSTA_SINIRI
    kontroller = [
        ortak.kontrol("Servis yükü: CPU (boşta)", f"%{CPU_SINIRI:g}'in altında",
                      f"ortalama %{cpu:.2f}",
                      ortak.durum(cpu < CPU_SINIRI) if bosta else ortak.GECERSIZ),
        ortak.kontrol("Servis yükü: bellek (RSS)", f"{BELLEK_SINIRI_MB} MB'ın altında",
                      f"en yüksek {en_yuksek_rss:.1f} MB",
                      ortak.durum(en_yuksek_rss < BELLEK_SINIRI_MB) if bosta else ortak.GECERSIZ),
    ]
    notlar = [
        f"Süre: {args.sure} sn. Sistem geneli CPU ortalaması: %{sistem_yuzde:.1f} "
        f"(boşta sayılması için %{BOSTA_SINIRI:g}'un altında olmalı; bu sınır öneride yok, "
        "test için seçildi).",
        "PKB'nin CPU yüzdesi bir çekirdeğe göredir (top ile aynı ölçek). "
        "MB = 1024 × 1024 bayt.",
    ]
    if not bosta:
        notlar.append("Sistem boşta değildi; testi tekrarlayın.")
    ortak.kaydet("servis_yuku", ayarlar, kontroller, {"": satirlar}, notlar)


if __name__ == "__main__":
    main()

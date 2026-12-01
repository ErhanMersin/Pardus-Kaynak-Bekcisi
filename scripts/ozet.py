"""sonuclar/ klasöründeki test özetlerinden docs/test-sonuclari.md dosyasını üretir.

Yalnızca iyi sonuçlar seçilmesin diye her testin bütün çalıştırmaları, geçersiz
olanlar dahil, tarih sırasıyla listelenir. Sonradan anlaşılan durumlar ham
verileri değiştirmeden scripts/duzeltmeler.json'a yazılır ve sonucun üstünde
gösterilir.

Çalıştırma: python3 scripts/ozet.py
"""

import json
from pathlib import Path

import ortak

CIKTI = Path(__file__).resolve().parent.parent / "docs" / "test-sonuclari.md"
DUZELTMELER = Path(__file__).resolve().parent / "duzeltmeler.json"

BASLIKLAR = {
    "cpu_tespit": "CPU tespiti",
    "bellek_tespit": "Bellek tespiti",
    "beyaz_liste": "Beyaz liste",
    "yanlis_alarm": "Yanlış alarm",
    "servis_yuku": "Servis yükü",
    "oncelik_etkisi": "Öncelik etkisi (ek işlev)",
}


def hucre(metin):
    """Tablo bozulmasın diye | ve satır sonlarını etkisizleştirir."""
    return str(metin).replace("|", "\\|").replace("\n", " ")


def ortam_metni(ortam):
    return (
        f"{ortam['isletim_sistemi']}, çekirdek {ortam['cekirdek']}, "
        f"{ortam['islemci_sayisi']} işlemci, {ortam['bellek_mb']} MB RAM, "
        f"sanallaştırma: {ortam['sanallastirma'] or 'bilinmiyor'}, "
        f"Python {ortam['python']}, pkb paketi {ortam['pkb_paketi'] or 'kurulu değil'}, "
        f"{ortam['stress_ng'] or 'stress-ng yok'}"
    )


def ayar_metni(a):
    return (
        f"ölçüm aralığı {a['interval_s']:g} sn; "
        f"CPU %{a['cpu']['threshold_percent']:g} / {a['cpu']['duration_s']:g} sn; "
        f"bellek {a['memory']['min_available_mb']:g} MB / {a['memory']['duration_s']:g} sn; "
        f"cooldown {a['cooldown_s']:g} sn"
    )


def rapor(ozetler):
    satirlar = [
        "# Test sonuçları",
        "",
        "Bu dosyayı `python3 scripts/ozet.py` üretir; elle değiştirmeyin. Testlerin nasıl "
        "yapıldığı [scripts/README.md](../scripts/README.md) dosyasında, ham veriler "
        "`sonuclar/` klasöründedir. Her testin bütün çalıştırmaları tarih sırasıyla listelenir.",
    ]
    for test, baslik in BASLIKLAR.items():
        satirlar += ["", f"## {baslik}"]
        calistirmalar = sorted((o for o in ozetler if o["test"] == test),
                               key=lambda o: o["tarih"])
        if not calistirmalar:
            satirlar += ["", "Henüz çalıştırılmadı."]
        for o in calistirmalar:
            satirlar += [
                "",
                f"### {o['tarih'].replace('T', ' ')}",
                "",
            ]
            for d in o.get("duzeltmeler", ()):
                satirlar += [f"> **Sonradan eklenen not:** {d}", ""]
            satirlar += [
                "| Kontrol | Hedef | Ölçülen | Durum |",
                "|---|---|---|---|",
            ]
            satirlar += [
                f"| {hucre(k['ad'])} | {hucre(k['hedef'])} | {hucre(k['olculen'])} "
                f"| {hucre(k['durum'])} |"
                for k in o["kontroller"]
            ]
            satirlar.append("")
            satirlar += [f"- {n}" for n in o["notlar"]]
            satirlar.append(f"- Ortam: {ortam_metni(o['ortam'])}")
            satirlar.append(f"- Ayarlar: {ayar_metni(o['ayarlar'])}")
            ham = ", ".join(f"`sonuclar/{d}`" for d in o["ham_veri"]) or "yok"
            satirlar.append(f"- Ham veri: {ham}")
    return "\n".join(satirlar) + "\n"


def main():
    dosyalar = sorted(ortak.SONUC_DIZINI.glob("*.json"))
    if not dosyalar:
        ortak.hata(f"{ortak.SONUC_DIZINI} içinde sonuç yok. Önce testleri çalıştırın.")
    duzeltmeler = json.loads(DUZELTMELER.read_text(encoding="utf-8"))
    ozetler = []
    for d in dosyalar:
        ozet = json.loads(d.read_text(encoding="utf-8"))
        ozet["duzeltmeler"] = duzeltmeler.pop(d.stem, [])
        ozetler.append(ozet)
    if duzeltmeler:
        ortak.hata(f"duzeltmeler.json'daki sonuçlar bulunamadı: {', '.join(duzeltmeler)}")
    CIKTI.write_text(rapor(ozetler), encoding="utf-8")
    print(f"{len(ozetler)} sonuç yazıldı: {CIKTI}")


if __name__ == "__main__":
    main()

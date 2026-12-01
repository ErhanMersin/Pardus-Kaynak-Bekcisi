"""Öncelik etkisi testi (ek işlev): öncelik düşürmek ön plandaki işi hızlandırıyor mu?

Referans iş, sabit miktarda hesap yapan tek iş parçacıklı bir işlemdir
(PBKDF2-SHA256). Süresi üç durumda ölçülür:
  - yuksuz : arka plan yükü yok (karşılaştırma için)
  - normal : her çekirdekte bir stress-ng işçisi, öncelikleri normal
  - dusuk  : aynı yük, işçilerin önceliği PKB'nin eylem koduyla düşürülmüş

Servisin ayarını değiştirmemek için pkb.actions.apply() doğrudan çağrılır. Yani
eylemin etkisi ölçülür; uyarıdan eyleme kadar bütün akış ayrıca gösterilmelidir.

Linux'ta autogroup nice'ın oturumlar arasındaki etkisini değiştirebilir; sonuç
cgroup düzenine de bağlıdır. Varsayılan olarak yük ve referans iş aynı oturumda çalışır;
--ayri-oturum ile yük ayrı bir oturumda başlatılır.

Çalıştırma: python3 scripts/oncelik_etkisi.py [--tekrar 5] [--ayri-oturum]
"""

import argparse
import hashlib
import logging
import os
import statistics
import time

import ortak

ISCI_ADI = "stress-ng-cpu"
HEDEF_SURE_S = 4.0  # referans işin yüksüz yaklaşık süresi


def referans_is(tur_sayisi):
    t0 = time.perf_counter()
    hashlib.pbkdf2_hmac("sha256", b"pkb", b"referans", tur_sayisi)
    return time.perf_counter() - t0


def autogroup():
    try:
        with open("/proc/sys/kernel/sched_autogroup_enabled", encoding="utf-8") as f:
            return f.read().strip() == "1"
    except OSError:
        return None  # çekirdekte autogroup yok


def isciler_hazir(kok, sayi):
    """Bütün stress-ng işçileri başlayana kadar (en fazla 10 sn) bekler."""
    son = time.monotonic() + 10
    while time.monotonic() < son:
        isciler = ortak.isci_bul(kok, ISCI_ADI)
        if len(isciler) == sayi:
            return isciler
        time.sleep(0.1)
    ortak.hata(f"{sayi} stress-ng işçisi başlamadı")


def yuk_altinda(durum, tur_sayisi, isci_sayisi, eylem, ayri_oturum):
    komut = ["stress-ng", "--cpu", str(isci_sayisi), "--timeout", "120s"]
    with ortak.Yuk(komut, ayri_oturum) as yuk:
        isciler = isciler_hazir(yuk.pid, isci_sayisi)
        if durum == "dusuk":
            for pid in isciler:
                eylem(pid)
        nice = sorted({os.getpriority(os.PRIO_PROCESS, pid) for pid in isciler})
        time.sleep(1)
        sure = referans_is(tur_sayisi)
        if yuk.bitti_mi():
            ortak.hata("yük, referans iş bitmeden sona erdi; ölçüm geçersiz")
    return sure, nice


def main():
    parser = argparse.ArgumentParser(description="Öncelik etkisi testi")
    parser.add_argument("--tekrar", type=int, default=5, help="deneme sayısı (varsayılan: 5)")
    parser.add_argument("--ayri-oturum", action="store_true",
                        help="yükü ayrı bir oturumda çalıştır")
    args = parser.parse_args()
    if args.tekrar < 3:
        parser.error("--tekrar en az 3 olmalı")

    ayarlar, servis_pid = ortak.hazirlik("stress-ng")
    if ayarlar["actions"]["enabled"] and not ayarlar["actions"]["dry_run"]:
        ortak.hata("Serviste öncelik düşürme açık; \"normal\" ölçümü etkileyebilir. "
                   "Önce actions.enabled: false yapıp servisi yeniden başlatın.")
    if os.getpriority(os.PRIO_PROCESS, 0) != 0:
        ortak.hata("Betik normal öncelikle (nice 0) çalıştırılmalı.")
    hedef_nice = ayarlar["actions"]["nice_value"]
    if hedef_nice == 0:
        ortak.hata("actions.nice_value 0; öncelik değişmez.")

    # hazirlik() PKB kodunun yolunu ekledikten sonra yüklenebilir.
    from pkb import actions
    from pkb.rules import Alert

    # Her işçi için yazılan "önceliği değişti" satırları ölçüm çıktısını kalabalıklaştırmasın.
    # Başarısızlık, aşağıda apply()'ın döndürdüğü sayıdan anlaşılır.
    logging.getLogger("pkb.actions").setLevel(logging.ERROR)

    def eylem(pid):
        esik = ayarlar["cpu"]["threshold_percent"]
        simdi = time.monotonic()
        uyari = Alert("cpu", pid, ISCI_ADI, 100.0, esik, simdi, simdi)
        eylem_ayari = {"enabled": True, "dry_run": False, "nice_value": hedef_nice}
        if actions.apply(uyari, eylem_ayari) < 1:
            ortak.hata(f"PID {pid} önceliği düşürülemedi")

    isci_sayisi = os.cpu_count() or 1
    deneme = 200_000
    tur_sayisi = max(1, int(deneme * HEDEF_SURE_S / referans_is(deneme)))

    satirlar = []
    for no in range(1, args.tekrar + 1):
        # Isınma gibi zamanla değişen etkiler tek bir duruma yüklenmesin diye
        # "normal" ve "dusuk" sırası her turda değişir.
        sira = ["normal", "dusuk"] if no % 2 else ["dusuk", "normal"]
        for durum in ["yuksuz"] + sira:
            time.sleep(1)
            if durum == "yuksuz":
                sure, nice = referans_is(tur_sayisi), []
            else:
                sure, nice = yuk_altinda(durum, tur_sayisi, isci_sayisi, eylem,
                                         args.ayri_oturum)
            satirlar.append({
                "tekrar": no, "durum": durum, "sure_s": round(sure, 3),
                "isci_nice": " ".join(map(str, nice)),
            })
            print(f"{no}/{args.tekrar} {durum}: {sure:.2f} sn", flush=True)

    sureler = {d: [s["sure_s"] for s in satirlar if s["durum"] == d]
               for d in ("yuksuz", "normal", "dusuk")}
    ortanca = {d: statistics.median(v) for d, v in sureler.items()}
    kisalma = 100 * (ortanca["normal"] - ortanca["dusuk"]) / ortanca["normal"]
    # Ölçümler birbirine karışıyorsa fark gürültüden ayırt edilemez.
    belirgin = max(sureler["dusuk"]) < min(sureler["normal"])

    oturum = "ayrı oturum" if args.ayri_oturum else "aynı oturum"
    kontroller = [ortak.kontrol(
        f"Öncelik etkisi ({oturum})",
        "ölçülebilir iyileşme (düşük öncelikteki en uzun süre, normaldeki en kısadan az)",
        f"ortanca {ortanca['normal']:.2f} → {ortanca['dusuk']:.2f} sn "
        f"(değişim %{-kisalma:+.0f}); yüksüz {ortanca['yuksuz']:.2f} sn",
        ortak.GECERSIZ if ortak.servis_degisti_mi(servis_pid) else ortak.durum(belirgin),
    )]
    ag = {True: "açık", False: "kapalı", None: "çekirdekte yok"}[autogroup()]
    notlar = [
        f"Normal öncelik: {ortak.aralik(sureler['normal'])}. "
        f"Düşük öncelik (nice {hedef_nice}): {ortak.aralik(sureler['dusuk'])}.",
        f"Arka plan yükü: {isci_sayisi} stress-ng işçisi, {oturum}. Autogroup: {ag}.",
        "Öncelik, kurulu paketteki pkb.actions.apply() ile düşürüldü; servisin uyarıdan "
        "eyleme kadar bütün akışı bu testte ölçülmez.",
    ]
    ortak.kaydet("oncelik_etkisi", ayarlar, kontroller, {"": satirlar}, notlar)


if __name__ == "__main__":
    main()

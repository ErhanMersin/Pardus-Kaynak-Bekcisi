"""Ölçüm betiklerinin ortak yardımcıları.

Betikler, çalışan "systemctl --user" PKB servisini dışarıdan ölçer. Uyarılar
journald'dan okunur. journald'ın monoton zaman damgası ile Python'un
time.monotonic() saati Linux'ta aynı saattir (CLOCK_MONOTONIC); bu yüzden
süreler, sistem saati değişse bile doğru hesaplanır.

CPU ve bellek değerleri bilerek PKB'nin toplayıcısıyla değil, buradaki ayrı
/proc okumalarıyla ölçülür; PKB kendi koduyla doğrulanmamış olur.
"""

import csv
import json
import os
import platform
import re
import shutil
import signal
import statistics
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

# Paketin kurduğu yerler. Geliştirme denemeleri için ortam değişkeniyle değiştirilebilir.
KOD_DIZINI = os.environ.get("PKB_KOD", "/usr/share/pkb")
AYAR_DOSYASI = os.environ.get("PKB_AYAR", "/etc/pkb/pkb.yaml")
SONUC_DIZINI = Path(
    os.environ.get("PKB_SONUC", Path(__file__).resolve().parent.parent / "sonuclar")
)

# Öneri: "tespit gecikmesi yapılandırılan süre + 2 sn içinde"
GECIKME_PAYI_S = 2
# Yük altında uyarı için beklenecek ek süre (duration_s'ye eklenir)
BEKLEME_PAYI_S = 45

SAGLANDI = "SAĞLANDI"
SAGLANMADI = "SAĞLANMADI"
GECERSIZ = "GEÇERSİZ"


def hata(mesaj):
    sys.exit(f"HATA: {mesaj}")


def durum(kosul):
    return SAGLANDI if kosul else SAGLANMADI


def kontrol(ad, hedef, olculen, sonuc):
    """Özet tablosunun bir satırı."""
    return {"ad": ad, "hedef": hedef, "olculen": olculen, "durum": sonuc}


# --- PKB servisi ve ayarları -------------------------------------------------


def servis_bilgisi():
    cikti = subprocess.run(
        ["systemctl", "--user", "show", "pkb", "-p", "MainPID", "-p", "ActiveState",
         "-p", "ActiveEnterTimestampMonotonic"],
        capture_output=True, text=True,
    ).stdout
    return dict(satir.split("=", 1) for satir in cikti.splitlines() if "=" in satir)


def degisen_dosyalar(dosyalar, baslangic):
    """baslangic anından (time.time() ölçeğinde) sonra değişen dosyalar.

    ctime'a bakılır: paketten kurulan dosyaların mtime'ı kurulum zamanı değildir.
    """
    return [d for d in dosyalar if os.stat(d).st_ctime > baslangic]


def hazirlik(*programlar):
    """Servisi ve gerekli programları denetler; (ayarlar, servis PID'i) döndürür."""
    for program in programlar:
        if shutil.which(program) is None:
            hata(f"{program} bulunamadı. Kurmak için: sudo apt install {program}")

    bilgi = servis_bilgisi()
    if bilgi.get("ActiveState") != "active":
        hata("PKB servisi çalışmıyor. Başlatmak için: systemctl --user start pkb")

    sys.path.insert(0, KOD_DIZINI)
    try:
        from pkb.config import ConfigError, load_config
    except ImportError as e:
        hata(f"PKB kodu yüklenemedi ({KOD_DIZINI}): {e}. pkb paketi kurulu mu?")
    try:
        ayarlar = load_config(AYAR_DOSYASI)
    except ConfigError as e:
        hata(str(e))

    # Kod ya da ayar dosyası servis başladıktan sonra değiştiyse (ör. paket güncellendi)
    # servis hâlâ eskisini kullanıyordur; sonuç yanlış sürüme yazılmasın.
    calisma_suresi = time.monotonic() - int(bilgi["ActiveEnterTimestampMonotonic"]) / 1e6
    dosyalar = [AYAR_DOSYASI, *sorted(Path(KOD_DIZINI, "pkb").glob("*.py"))]
    degisen = degisen_dosyalar(dosyalar, time.time() - calisma_suresi)
    if degisen:
        hata(f"Servis başladıktan sonra değişen dosya var ({degisen[0]}). Servis eski kodu "
             "ya da ayarları kullanıyor. Önce: "
             "systemctl --user daemon-reload; systemctl --user restart pkb")
    return ayarlar, int(bilgi["MainPID"])


def servis_degisti_mi(pid):
    """Servis ölçüm sırasında durdu ya da yeniden başladı mı?"""
    bilgi = servis_bilgisi()
    return bilgi.get("ActiveState") != "active" or int(bilgi.get("MainPID", 0)) != pid


# --- journald ----------------------------------------------------------------

_CPU_UYARISI = re.compile(
    r"PKB: Yüksek CPU: (?P<ad>.+) \(PID (?P<pid>\d+)\) (?P<sure>\d+) sn'dir "
    r"%(?P<deger>\d+) CPU kullanıyor"
)
_BELLEK_UYARISI = re.compile(
    r"PKB: Bellek azaldı: Kullanılabilir bellek (?P<deger>\d+) MB, (?P<sure>\d+) sn'dir "
    r"eşiğin \([^)]*\) altında"
    r"(?:\. En çok kullanan: (?P<ad>.+?) \(PID (?P<pid>\d+)\) "
    r"(?P<rss>[\d.]+) (?P<birim>MB|GB))?"
)


def uyari_coz(mesaj):
    """Günlük satırı bir PKB uyarısıysa alanlarını, değilse None döndürür."""
    for tur, desen in (("cpu", _CPU_UYARISI), ("bellek", _BELLEK_UYARISI)):
        m = desen.search(mesaj)
        if m is None:
            continue
        alan = m.groupdict()
        rss = alan.get("rss")
        if rss is not None:
            rss = float(rss) * (1024 if alan["birim"] == "GB" else 1)
        return {
            "tur": tur,
            "ad": alan["ad"],
            "pid": int(alan["pid"]) if alan["pid"] else None,
            "sure": int(alan["sure"]),
            "deger": int(alan["deger"]),
            "rss_mb": rss,
        }
    return None


def uyarilar(baslangic=0.0, satir=None):
    """Bu açılıştaki uyarıları (monoton zamanı >= baslangic) sırayla döndürür."""
    komut = ["journalctl", "--user", "-u", "pkb", "-b", "-o", "json",
             "--output-fields=MESSAGE", "--no-pager"]
    if satir is not None:
        komut += ["-n", str(satir)]
    sonuc = subprocess.run(komut, capture_output=True, text=True)
    if sonuc.returncode != 0:
        hata(f"journalctl okunamadı: {sonuc.stderr.strip()}")

    bulunan = []
    for ham in sonuc.stdout.splitlines():
        kayit = json.loads(ham)
        zaman = int(kayit["__MONOTONIC_TIMESTAMP"]) / 1e6
        mesaj = kayit.get("MESSAGE")
        if isinstance(mesaj, list):  # journald bazı metinleri bayt listesi olarak verir
            mesaj = bytes(mesaj).decode("utf-8", "replace")
        if zaman < baslangic or not mesaj:
            continue
        uyari = uyari_coz(mesaj)
        if uyari is not None:
            uyari["zaman"] = zaman
            bulunan.append(uyari)
    return bulunan


# --- /proc -------------------------------------------------------------------


def surec_oku(pid):
    """(ad, ppid, CPU saniyesi) döndürür; süreç yoksa None."""
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as f:
            metin = f.read()
    except OSError:
        return None
    if ")" not in metin:
        return None
    # Ad boşluk ve parantez içerebilir: ilk "(" ile son ")" arasıdır.
    ad = metin[metin.index("(") + 1:metin.rindex(")")]
    alanlar = metin[metin.rindex(")") + 1:].split()
    cpu = (int(alanlar[11]) + int(alanlar[12])) / os.sysconf("SC_CLK_TCK")
    return ad, int(alanlar[1]), cpu


def alt_surecler(kok):
    """kok sürecinin bütün alt süreçlerini {pid: ad} olarak döndürür."""
    hepsi = {}
    for giris in os.listdir("/proc"):
        if giris.isdigit():
            bilgi = surec_oku(int(giris))
            if bilgi is not None:
                hepsi[int(giris)] = bilgi
    bulunan, sirada = {}, [kok]
    while sirada:
        ust = sirada.pop()
        for pid, (ad, ppid, _) in hepsi.items():
            if ppid == ust and pid not in bulunan:
                bulunan[pid] = ad
                sirada.append(pid)
    return bulunan


def isci_bul(kok, ad):
    """kok'un altında verilen addaki süreçlerin PID'leri."""
    return sorted(pid for pid, surec_adi in alt_surecler(kok).items() if surec_adi == ad)


def bellek_mb(alan="MemAvailable"):
    with open("/proc/meminfo", encoding="utf-8") as f:
        for satir in f:
            if satir.startswith(alan + ":"):
                return int(satir.split()[1]) / 1024
    hata(f"/proc/meminfo içinde {alan} yok")


def rss_mb(pid):
    """Sürecin RSS'i (MB); süreç yoksa None."""
    try:
        with open(f"/proc/{pid}/status", encoding="utf-8") as f:
            for satir in f:
                if satir.startswith("VmRSS:"):
                    return int(satir.split()[1]) / 1024
    except OSError:
        pass
    return None


def sistem_cpu():
    """(toplam, boşta) saat tıkı; /proc/stat'taki ilk satırdan."""
    with open("/proc/stat", encoding="utf-8") as f:
        sayilar = [int(x) for x in f.readline().split()[1:9]]
    return sum(sayilar), sayilar[3] + sayilar[4]


def en_dusuk_cpu(ornekler, pencere):
    """(zaman, CPU saniyesi) örneklerindeki "pencere" saniyelik aralıkların en düşük CPU %'si.

    PKB de CPU'yu iki ölçüm arasındaki farktan hesaplar. Yük sırasında bu değer
    eşiğe ya da altına iniyorsa PKB'nin süreklilik sayacı sıfırlanmış olabilir.
    Yeterli örnek yoksa None döner.
    """
    en_dusuk = None
    j = 0
    for zaman, cpu in ornekler:
        while j < len(ornekler) and ornekler[j][0] - zaman < pencere:
            j += 1
        if j == len(ornekler):
            break
        yuzde = 100 * (ornekler[j][1] - cpu) / (ornekler[j][0] - zaman)
        en_dusuk = yuzde if en_dusuk is None else min(en_dusuk, yuzde)
    return en_dusuk


class Yuk:
    """Arka planda bir yük komutu çalıştırır; "with" bloğu bitince mutlaka durdurur."""

    def __init__(self, komut, ayri_oturum=False):
        self.komut = komut
        self.ayri_oturum = ayri_oturum

    def __enter__(self):
        self.surec = subprocess.Popen(
            self.komut, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=self.ayri_oturum,
        )
        return self

    @property
    def pid(self):
        return self.surec.pid

    def bitti_mi(self):
        return self.surec.poll() is not None

    def __exit__(self, *_):
        kalanlar = {}
        if not self.bitti_mi():
            kalanlar = alt_surecler(self.pid)
            self.surec.send_signal(signal.SIGTERM)
        try:
            self.surec.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.surec.kill()
            self.surec.wait()
        for pid, ad in kalanlar.items():
            bilgi = surec_oku(pid)
            # Ad denetimi: PID bu arada başka bir sürece verilmiş olabilir.
            if bilgi is not None and bilgi[0] == ad:
                try:
                    os.kill(pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass


# --- sonuçlar ----------------------------------------------------------------


def aralik(degerler, birim="sn"):
    """"en düşük, ortanca, en yüksek" metni."""
    if not degerler:
        return "ölçüm yok"
    return (f"en düşük {min(degerler):.2f}, ortanca {statistics.median(degerler):.2f}, "
            f"en yüksek {max(degerler):.2f} {birim}")


def _komut_ciktisi(*komut):
    try:
        sonuc = subprocess.run(komut, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    satirlar = sonuc.stdout.strip().splitlines()
    return satirlar[0] if satirlar else None


def ortam_bilgisi():
    """Sonuçların hangi ortamda alındığı (makine ve kullanıcı adı yazılmaz)."""
    try:
        isletim_sistemi = platform.freedesktop_os_release().get("PRETTY_NAME")
    except OSError:
        isletim_sistemi = None
    return {
        "isletim_sistemi": isletim_sistemi,
        "cekirdek": platform.release(),
        "islemci_sayisi": os.cpu_count(),
        "bellek_mb": round(bellek_mb("MemTotal")),
        "sanallastirma": _komut_ciktisi("systemd-detect-virt"),
        "python": platform.python_version(),
        "pkb_paketi": _komut_ciktisi("dpkg-query", "-W", "-f=${Version}", "pkb"),
        "stress_ng": _komut_ciktisi("stress-ng", "--version"),
    }


def _csv_yaz(yol, satirlar):
    with open(yol, "w", newline="", encoding="utf-8") as f:
        yazici = csv.DictWriter(f, fieldnames=list(satirlar[0]), lineterminator="\n")
        yazici.writeheader()
        yazici.writerows(satirlar)


def kaydet(test, ayarlar, kontroller, ham, notlar=()):
    """Ham verileri CSV'ye, özeti JSON'a yazar ve özeti ekranda gösterir.

    ham: {ek ad: satır listesi}; ör. {"": [...], "ornekler": [...]}
    """
    SONUC_DIZINI.mkdir(parents=True, exist_ok=True)
    an = datetime.now()
    kok = f"{test}_{an:%Y%m%d-%H%M%S}"
    dosyalar = []
    for ek, satirlar in ham.items():
        if satirlar:
            ad = f"{kok}_{ek}.csv" if ek else f"{kok}.csv"
            _csv_yaz(SONUC_DIZINI / ad, satirlar)
            dosyalar.append(ad)

    ozet = {
        "test": test,
        "tarih": an.isoformat(timespec="seconds"),
        "kontroller": kontroller,
        "notlar": list(notlar),
        "ham_veri": dosyalar,
        "ortam": ortam_bilgisi(),
        "ayarlar": ayarlar,
    }
    json_yolu = SONUC_DIZINI / f"{kok}.json"
    with open(json_yolu, "w", encoding="utf-8") as f:
        json.dump(ozet, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print("\n=== SONUÇ ===")
    for k in kontroller:
        print(f"[{k['durum']}] {k['ad']}: {k['olculen']} (hedef: {k['hedef']})")
    for n in notlar:
        print(f"Not: {n}")
    print(f"Kaydedildi: {json_yolu}")

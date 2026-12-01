"""Ölçüm betiklerinin (scripts/) yardımcı fonksiyonlarının testleri."""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import ortak  # noqa: E402
import ozet  # noqa: E402

from pkb.notifier import format_message  # noqa: E402
from pkb.rules import Alert  # noqa: E402


def gunluk_satiri(alert):
    """notifier'ın journald'a yazdığı satır (main.py'deki günlük biçimiyle)."""
    title, body = format_message(alert)
    return f"pkb.notifier: {title}: {body}"


# --- uyarı metni: betikler notifier'ın gerçek çıktısını okuyabilmeli ---

def test_cpu_alert_is_parsed():
    alert = Alert("cpu", 2006, "stress-ng-cpu", 99.6, 90, 100.0, 116.0)
    assert ortak.uyari_coz(gunluk_satiri(alert)) == {
        "tur": "cpu", "ad": "stress-ng-cpu", "pid": 2006, "sure": 16, "deger": 100,
        "rss_mb": None,
    }


def test_cpu_alert_name_with_parens_and_spaces():
    alert = Alert("cpu", 7, "a) (PID 3) b", 95.0, 90, 0.0, 15.0)
    sonuc = ortak.uyari_coz(gunluk_satiri(alert))
    assert (sonuc["ad"], sonuc["pid"]) == ("a) (PID 3) b", 7)


@pytest.mark.parametrize("rss, beklenen", [(512.0, 512.0), (1536.0, 1536.0)])
@pytest.mark.parametrize("count", [1, 3])
def test_memory_alert_with_process_is_parsed(rss, beklenen, count):
    alert = Alert("memory", 1881, "stress-ng-vm", 312, 400, 0.0, 16.0, rss, count, rss * count)
    sonuc = ortak.uyari_coz(gunluk_satiri(alert))
    assert sonuc == {
        "tur": "bellek", "ad": "stress-ng-vm", "pid": 1881, "sure": 16, "deger": 312,
        "rss_mb": beklenen,
    }


def test_memory_alert_without_process_is_parsed():
    alert = Alert("memory", None, None, 312, 400.5, 0.0, 16.0)
    sonuc = ortak.uyari_coz(gunluk_satiri(alert))
    assert (sonuc["tur"], sonuc["deger"], sonuc["ad"], sonuc["pid"]) == ("bellek", 312, None, None)


def test_other_log_lines_are_ignored():
    assert ortak.uyari_coz("pkb.main: PKB başladı (yapılandırma: x, aralık: 2 sn)") is None


# --- servis başladıktan sonra değişen dosyalar ---

def test_degisen_dosyalar(tmp_path):
    dosya = tmp_path / "rules.py"
    dosya.write_text("")
    # Paket dosyaları gibi: mtime eski, ctime yeni.
    os.utime(dosya, (1, 1))
    degisme = dosya.stat().st_ctime
    assert ortak.degisen_dosyalar([dosya], degisme - 10) == [dosya]
    assert ortak.degisen_dosyalar([dosya], degisme + 10) == []


# --- en_dusuk_cpu ---

def test_en_dusuk_cpu_full_load():
    ornekler = [(t / 10, t / 10) for t in range(50)]
    assert ortak.en_dusuk_cpu(ornekler, 2) == pytest.approx(100)


def test_en_dusuk_cpu_finds_dip():
    # 2. ve 3. saniye arasında süreç hiç çalışmıyor: 2 sn'lik aralıkta en düşük %50.
    ornekler = [(t / 10, t / 10 if t <= 20 else max(2.0, t / 10 - 1)) for t in range(61)]
    assert ortak.en_dusuk_cpu(ornekler, 2) == pytest.approx(50, abs=1)


def test_en_dusuk_cpu_too_few_samples():
    assert ortak.en_dusuk_cpu([], 2) is None
    assert ortak.en_dusuk_cpu([(0.0, 0.0), (1.0, 1.0)], 2) is None


# --- özet tablosu ---

def test_rapor_lists_every_run_including_invalid():
    def ozet_kaydi(tarih, sonuc):
        return {
            "test": "servis_yuku", "tarih": tarih, "notlar": ["not"], "ham_veri": ["x.csv"],
            "kontroller": [ortak.kontrol("CPU", "a|b", "%0.40", sonuc)],
            "ortam": {"isletim_sistemi": "Pardus", "cekirdek": "6", "islemci_sayisi": 4,
                      "bellek_mb": 3921, "sanallastirma": "oracle", "python": "3.13",
                      "pkb_paketi": "0.1.1", "stress_ng": None},
            "ayarlar": {"interval_s": 2, "cooldown_s": 60,
                        "cpu": {"threshold_percent": 90, "duration_s": 15},
                        "memory": {"min_available_mb": 400, "duration_s": 15}},
        }

    metin = ozet.rapor([
        ozet_kaydi("2026-12-02T10:00:00", ortak.SAGLANDI),
        {**ozet_kaydi("2026-12-01T10:00:00", ortak.GECERSIZ), "duzeltmeler": ["eski kod"]},
    ])
    assert metin.count("> **Sonradan eklenen not:** eski kod") == 1
    assert metin.index("2026-12-01 10:00:00") < metin.index("2026-12-02 10:00:00")
    assert ortak.GECERSIZ in metin and ortak.SAGLANDI in metin
    assert "a\\|b" in metin  # tablo sütunları bozulmamalı
    assert "Henüz çalıştırılmadı." in metin  # diğer testler

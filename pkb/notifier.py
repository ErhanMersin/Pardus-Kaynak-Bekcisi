"""PKB bildirim modülü.

Kural motorunun ürettiği alarmları günlüğe (journald) yazar ve notify-send ile
masaüstü bildirimi gönderir. Bildirim gönderilemezse çökmez, yalnızca günlüğe
yazar.

PKB bir systemd kullanıcı servisi (systemctl --user) olarak çalışır; bu yüzden
notify-send kullanıcının masaüstü oturumuna doğrudan ulaşabilir. Servisin
stdout/stderr çıktısını systemd journald'a iletir; günlük biçimi main.py'de
ayarlanır.
"""

import logging
import subprocess

logger = logging.getLogger(__name__)

NOTIFY_TIMEOUT_S = 5


def format_message(alert):
    """Alarmdan (başlık, metin) üretir."""
    duration = round(alert.time - alert.since)
    if alert.kind == "cpu":
        title = "PKB: Yüksek CPU"
        body = (
            f"{alert.name} (PID {alert.pid}) {duration} sn'dir "
            f"%{alert.value:.0f} CPU kullanıyor (eşik %{alert.threshold:g})"
        )
    elif alert.kind == "memory":
        title = "PKB: Bellek azaldı"
        body = (
            f"Kullanılabilir bellek {alert.value:.0f} MB, {duration} sn'dir "
            f"eşiğin ({alert.threshold:g} MB) altında"
        )
        if alert.name is not None:
            body += f". En çok kullanan: {alert.name} (PID {alert.pid}) {_format_mb(alert.rss_mb)}"
            if alert.count > 1:
                body += f"; aynı adlı {alert.count} süreç toplam {_format_mb(alert.group_rss_mb)}"
    else:
        raise ValueError(f"bilinmeyen alarm türü: {alert.kind!r}")
    return title, body


def _format_mb(mb):
    """3172 -> "3.1 GB", 512 -> "512 MB"."""
    if mb >= 1024:
        return f"{mb / 1024:.1f} GB"
    return f"{mb:.0f} MB"


def notify(alert):
    """Alarmı günlüğe yazar ve masaüstü bildirimi gönderir.

    Bildirim gönderildiyse True, gönderilemediyse False döndürür; hiçbir
    durumda hata fırlatmaz.
    """
    title, body = format_message(alert)
    logger.warning("%s: %s", title, body)
    return _send_desktop(title, body)


def _send_desktop(title, body):
    # Liste biçimi + shell=False: süreç adı kabuk komutu olarak yorumlanamaz.
    # "--": metin "-" ile başlasa bile (ör. "-x" adlı süreç) seçenek sanılmaz.
    cmd = ["notify-send", "--app-name=PKB", "--urgency=critical", "--", title, body]
    try:
        subprocess.run(cmd, check=True, timeout=NOTIFY_TIMEOUT_S, capture_output=True, text=True)
    except FileNotFoundError:
        logger.error("notify-send bulunamadı; libnotify-bin paketi kurulu mu?")
    except subprocess.TimeoutExpired:
        logger.error("notify-send %d sn içinde yanıt vermedi", NOTIFY_TIMEOUT_S)
    except subprocess.CalledProcessError as e:
        logger.error("notify-send %d koduyla çıktı: %s", e.returncode, (e.stderr or "").strip())
    except OSError as e:
        logger.error("notify-send çalıştırılamadı: %s", e)
    else:
        return True
    return False

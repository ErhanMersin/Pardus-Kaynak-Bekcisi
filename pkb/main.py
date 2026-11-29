"""PKB ana döngüsü.

Modülleri birbirine bağlar: yapılandırmayı okur, toplayıcıdan her turda
snapshot alır, kural motoruna verir ve oluşan her alarm için bildirim
gönderip (açıksa) öncelik düşürür. SIGTERM/SIGINT gelince düzgünce kapanır.

Çalıştırma:  python3 -m pkb.main [--config YOL] [--verbose]
Çıkış kodu:  0 normal kapanış, 1 yapılandırma hatası.
"""

import argparse
import logging
import os
import signal
import sys
import threading

from pkb import actions, notifier
from pkb.collector import Collector, to_rules_snapshot
from pkb.config import ConfigError, load_config
from pkb.rules import RuleEngine

DEFAULT_CONFIG_PATH = "/etc/pkb/pkb.yaml"

logger = logging.getLogger("pkb.main")


# --- Günlük ayarı ------------------------------------------------------------

def _syslog_priority(levelno):
    """Python günlük seviyesini syslog önceliğine çevirir (3 hata, 4 uyarı ...)."""
    if levelno >= logging.CRITICAL:
        return 2
    if levelno >= logging.ERROR:
        return 3
    if levelno >= logging.WARNING:
        return 4
    if levelno >= logging.INFO:
        return 6
    return 7


class JournalPrefixFormatter(logging.Formatter):
    """Her satırın başına <öncelik> ekler; journald bunu kaydın önceliği yapar.

    Böylece `journalctl -p warning` yalnızca uyarı ve hataları gösterir.
    """

    def format(self, record):
        return f"<{_syslog_priority(record.levelno)}>{super().format(record)}"


def _stderr_is_journal():
    """stderr doğrudan journald'a mı bağlı?

    systemd, servisin çıktısını journald'a bağladığında JOURNAL_STREAM
    ortam değişkenine o akışın "aygıt:inode" bilgisini yazar. Değişken
    terminalden başlatılan süreçlere de miras kalabildiği için yalnızca
    varlığına değil, stderr'in gerçekten o akış olup olmadığına bakılır.
    """
    dev, sep, ino = os.environ.get("JOURNAL_STREAM", "").partition(":")
    if not sep:
        return False
    try:
        st = os.fstat(sys.stderr.fileno())
        return st.st_dev == int(dev) and st.st_ino == int(ino)
    except (OSError, ValueError, AttributeError):
        return False


def setup_logging(verbose=False):
    handler = logging.StreamHandler(sys.stderr)
    if _stderr_is_journal():
        # journald her kayda zaman damgası ve seviye rengi ekler.
        handler.setFormatter(JournalPrefixFormatter("%(name)s: %(message)s"))
    else:
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    # basicConfig, kök logger'da zaten handler varsa (ör. testlerde) hiçbir şey yapmaz.
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO, handlers=[handler])


# --- Ana döngü ---------------------------------------------------------------

def handle_snapshot(snapshot, engine, actions_cfg):
    """Bir snapshot'ı değerlendirir; her alarm için bildirim ve eylem çalıştırır."""
    alerts = engine.evaluate(snapshot)
    for alert in alerts:
        notifier.notify(alert)
        actions.apply(alert, actions_cfg)
    return alerts


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="python3 -m pkb.main",
        description="Pardus Kaynak Bekçisi: CPU/bellek izleme servisi",
    )
    parser.add_argument(
        "--config", default=DEFAULT_CONFIG_PATH,
        help=f"yapılandırma dosyası (varsayılan: {DEFAULT_CONFIG_PATH})",
    )
    parser.add_argument("--verbose", action="store_true", help="hata ayıklama kayıtlarını da göster")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    setup_logging(args.verbose)

    try:
        cfg = load_config(args.config)
    except ConfigError as e:
        logger.error("yapılandırma hatası: %s", e)
        return 1

    engine = RuleEngine(cfg)
    collector = Collector()
    stop = threading.Event()

    def on_signal(signum, frame):
        # Sinyal işleyicisinde yalnızca bayrak kaldırılır; asıl kapanış döngü
        # bitince yapılır. Toplayıcı stop'u beklediği için bekleme hemen kesilir.
        stop.set()

    signal.signal(signal.SIGTERM, on_signal)  # systemctl stop
    signal.signal(signal.SIGINT, on_signal)   # terminalde Ctrl+C

    def on_report(report):
        handle_snapshot(to_rules_snapshot(report), engine, cfg["actions"])

    logger.info("PKB başladı (yapılandırma: %s, aralık: %s sn)", args.config, cfg["interval_s"])
    collector.run(cfg["interval_s"], on_report, stop)
    logger.info("PKB durduruldu")
    return 0


if __name__ == "__main__":
    sys.exit(main())

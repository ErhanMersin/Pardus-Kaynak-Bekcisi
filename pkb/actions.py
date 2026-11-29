"""PKB eylem modülü: öncelik düşürme.

CPU alarmı veren sürecin nice değerini artırarak önceliğini düşürür; süreç
öldürülmez, yalnızca işlemciyi diğer süreçlere daha çok bırakır.
Varsayılan olarak kapalıdır (enabled: false); açıkken de varsayılan olarak
yalnızca günlüğe yazar (dry_run: true).

Linux'ta nice değeri thread başınadır: setpriority(PRIO_PROCESS, pid) yalnızca
ana thread'i etkiler. Bu yüzden /proc/[pid]/task altındaki her thread'e ayrı
ayrı uygulanır.
"""

import logging
import os

logger = logging.getLogger(__name__)


def apply(alert, actions_cfg, proc_root="/proc"):
    """Alarm veren sürecin önceliğini düşürür.

    Önceliği değiştirilen thread sayısını döndürür (dry-run'da 0).
    Hiçbir durumda hata fırlatmaz.
    """
    if not actions_cfg["enabled"]:
        return 0
    if alert.kind != "cpu":
        # Bellek alarmının PID'i yok; öncelik düşürmek belleği de azaltmaz.
        return 0

    pid, name = alert.pid, alert.name
    nice = actions_cfg["nice_value"]

    try:
        # PID yeniden kullanılmış olabilir: süreç hâlâ aynı süreç mi?
        if _read_comm(proc_root, pid) != name:
            logger.info("PID %d artık %s değil, öncelik değiştirilmedi", pid, name)
            return 0
        tids = _list_threads(proc_root, pid)
    except FileNotFoundError:
        logger.info("%s (PID %d) kapanmış, öncelik değiştirilmedi", name, pid)
        return 0
    except OSError as e:
        logger.error("%s (PID %d) bilgisi okunamadı: %s", name, pid, e)
        return 0

    if actions_cfg["dry_run"]:
        logger.info(
            "[dry-run] %s (PID %d, %d thread) önceliği %d yapılırdı",
            name, pid, len(tids), nice,
        )
        return 0

    changed = 0
    for tid in tids:
        try:
            # Öncelik asla yükseltilmez: nice zaten bu değerde veya üstündeyse dokunma.
            if os.getpriority(os.PRIO_PROCESS, tid) >= nice:
                continue
            os.setpriority(os.PRIO_PROCESS, tid, nice)
            changed += 1
        except ProcessLookupError:
            continue  # bu thread bu arada bitti; diğerleriyle devam
        except PermissionError:
            logger.warning(
                "%s (PID %d) önceliği değiştirilemedi: izin yok (başka kullanıcının süreci)",
                name, pid,
            )
            break  # diğer thread'ler de aynı sürece ait, onlar da reddedilir
        except OSError as e:
            logger.error("%s (PID %d) önceliği değiştirilemedi: %s", name, pid, e)
            break

    if changed:
        logger.warning("%s (PID %d): %d thread'in önceliği %d yapıldı", name, pid, changed, nice)
    return changed


def _read_comm(proc_root, pid):
    with open(f"{proc_root}/{pid}/comm", encoding="utf-8", errors="replace") as f:
        return f.read().rstrip("\n")


def _list_threads(proc_root, pid):
    return [int(tid) for tid in os.listdir(f"{proc_root}/{pid}/task")]

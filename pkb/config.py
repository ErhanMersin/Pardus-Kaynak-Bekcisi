"""PKB yapılandırma modülü.

config/pkb.yaml dosyasını okur, eksik alanları varsayılanlarla tamamlar ve
değerleri doğrular. Diğer modüller buradan dönen sözlüğe güvenerek çalışır;
değerleri tekrar kontrol etmeleri gerekmez.
"""

import copy
import math

import yaml

# Çekirdek /proc/[pid]/stat içindeki comm alanını 15 karaktere keser.
MAX_PROCESS_NAME_LEN = 15

DEFAULTS = {
    "interval_s": 1,
    "cpu": {
        "threshold_percent": 90,
        "duration_s": 15,
    },
    "memory": {
        "min_available_mb": 400,
        "duration_s": 15,
    },
    "cooldown_s": 60,
    "whitelist": [
        "systemd",
        "Xorg",
        "xfwm4",
        "xfce4-panel",
        "xfdesktop",
        "lightdm",
        "pipewire",
        "pulseaudio",
    ],
    "actions": {
        "enabled": False,
        "dry_run": True,
        "nice_value": 10,
    },
}


class ConfigError(Exception):
    """Yapılandırma dosyası okunamadığında veya geçersiz olduğunda fırlatılır."""


def load_config(path):
    """Yapılandırmayı okur, varsayılanlarla birleştirir, doğrular ve döndürür."""
    try:
        with open(path, encoding="utf-8") as f:
            raw = yaml.safe_load(f)
    except FileNotFoundError:
        raise ConfigError(f"yapılandırma dosyası bulunamadı: {path}") from None
    except OSError as e:
        raise ConfigError(f"yapılandırma dosyası okunamadı: {path} ({e})") from None
    except yaml.YAMLError as e:
        raise ConfigError(f"YAML sözdizimi hatalı: {path}\n{e}") from None

    # Boş dosyada safe_load None döndürür: tüm varsayılanlar kullanılır.
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ConfigError("yapılandırma dosyası 'anahtar: değer' çiftlerinden oluşmalı")

    cfg = _merge(DEFAULTS, raw)
    _validate(cfg)
    return cfg


def _merge(defaults, user):
    """Kullanıcı değerlerini varsayılanların bir kopyasının üzerine yazar."""
    # deepcopy: DEFAULTS'un kendisi (ve içindeki liste/sözlükler) asla değişmesin.
    result = copy.deepcopy(defaults)
    for key, value in user.items():
        if key not in defaults:
            raise ConfigError(f"bilinmeyen anahtar: {key}")
        if isinstance(defaults[key], dict):
            # Bölüm (cpu, memory, actions): alt anahtarlar tek tek birleştirilir,
            # böylece yazılmayan alt anahtarlar varsayılan değerinde kalır.
            if not isinstance(value, dict):
                raise ConfigError(f"{key} bir bölüm olmalı (alt anahtarlar içermeli)")
            for sub_key, sub_value in value.items():
                if sub_key not in defaults[key]:
                    raise ConfigError(f"bilinmeyen anahtar: {key}.{sub_key}")
                result[key][sub_key] = sub_value
        else:
            result[key] = value
    return result


def _is_number(value):
    """int veya float mı? bool hariç (Python'da True bir int'tir), nan/inf hariç."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value)


def _check_positive_number(value, name):
    if not _is_number(value) or value <= 0:
        raise ConfigError(f"{name} pozitif bir sayı olmalı (verilen: {value!r})")


def _validate(cfg):
    """Birleştirilmiş yapılandırmadaki her değerin türünü ve aralığını denetler."""
    _check_positive_number(cfg["interval_s"], "interval_s")
    _check_positive_number(cfg["cpu"]["threshold_percent"], "cpu.threshold_percent")
    _check_positive_number(cfg["cpu"]["duration_s"], "cpu.duration_s")
    _check_positive_number(cfg["memory"]["min_available_mb"], "memory.min_available_mb")
    _check_positive_number(cfg["memory"]["duration_s"], "memory.duration_s")

    # cooldown_s = 0 geçerli: "her seferinde uyar" anlamına gelir.
    cooldown = cfg["cooldown_s"]
    if not _is_number(cooldown) or cooldown < 0:
        raise ConfigError(
            f"cooldown_s sıfır veya pozitif bir sayı olmalı (verilen: {cooldown!r})"
        )

    for key in ("enabled", "dry_run"):
        value = cfg["actions"][key]
        if not isinstance(value, bool):
            raise ConfigError(f"actions.{key} true veya false olmalı (verilen: {value!r})")

    nice = cfg["actions"]["nice_value"]
    if isinstance(nice, bool) or not isinstance(nice, int) or not 0 <= nice <= 19:
        raise ConfigError(
            f"actions.nice_value 0 ile 19 arasında bir tam sayı olmalı (verilen: {nice!r})"
        )

    whitelist = cfg["whitelist"]
    if not isinstance(whitelist, list):
        raise ConfigError(
            f"whitelist bir liste olmalı; boş liste için 'whitelist: []' yazın "
            f"(verilen: {whitelist!r})"
        )
    for name in whitelist:
        if not isinstance(name, str) or not name:
            raise ConfigError(f"whitelist öğeleri boş olmayan metin olmalı (verilen: {name!r})")
        if len(name) > MAX_PROCESS_NAME_LEN:
            raise ConfigError(
                f"whitelist adı en fazla {MAX_PROCESS_NAME_LEN} karakter olabilir, "
                f"çekirdek comm alanını keser (verilen: {name!r}, {len(name)} karakter)"
            )

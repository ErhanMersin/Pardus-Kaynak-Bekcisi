import re
from pathlib import Path

import pytest

from pkb.config import DEFAULTS, ConfigError, load_config

PROJECT_CONFIG = Path(__file__).resolve().parent.parent / "config" / "pkb.yaml"


def write(tmp_path, text):
    """Geçici bir pkb.yaml yazar ve yolunu döndürür."""
    path = tmp_path / "pkb.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_project_config_is_valid():
    cfg = load_config(PROJECT_CONFIG)
    assert cfg["cpu"]["threshold_percent"] == 90
    assert cfg["actions"]["enabled"] is False
    assert cfg["actions"]["dry_run"] is True


def test_empty_file_gives_defaults(tmp_path):
    assert load_config(write(tmp_path, "")) == DEFAULTS


def test_missing_file_raises(tmp_path):
    with pytest.raises(ConfigError, match="bulunamadı"):
        load_config(tmp_path / "yok.yaml")


def test_partial_section_keeps_other_defaults(tmp_path):
    cfg = load_config(write(tmp_path, "cpu:\n  threshold_percent: 50\n"))
    assert cfg["cpu"]["threshold_percent"] == 50
    assert cfg["cpu"]["duration_s"] == DEFAULTS["cpu"]["duration_s"]


def test_defaults_are_not_modified(tmp_path):
    cfg = load_config(write(tmp_path, ""))
    cfg["whitelist"].append("firefox")
    cfg["cpu"]["threshold_percent"] = 1
    assert "firefox" not in DEFAULTS["whitelist"]
    assert DEFAULTS["cpu"]["threshold_percent"] == 90


def test_zero_cooldown_is_allowed(tmp_path):
    assert load_config(write(tmp_path, "cooldown_s: 0\n"))["cooldown_s"] == 0


def test_whitelist_name_of_15_chars_is_allowed(tmp_path):
    cfg = load_config(write(tmp_path, "whitelist:\n  - abcdefghijklmno\n"))
    assert cfg["whitelist"] == ["abcdefghijklmno"]


@pytest.mark.parametrize(
    "text, message",
    [
        ("cpu: [1, 2\n", "YAML sözdizimi"),
        ("- a\n- b\n", "anahtar: değer"),
        ("threshold: 5\n", "bilinmeyen anahtar: threshold"),
        ("cpu:\n  threshold_percnet: 5\n", "bilinmeyen anahtar: cpu.threshold_percnet"),
        ("cpu: 5\n", "cpu bir bölüm olmalı"),
    ],
)
def test_structural_errors(tmp_path, text, message):
    with pytest.raises(ConfigError, match=re.escape(message)):
        load_config(write(tmp_path, text))


@pytest.mark.parametrize(
    "text, key",
    [
        ("interval_s: 0\n", "interval_s"),
        ("cpu:\n  threshold_percent: -5\n", "cpu.threshold_percent"),
        ("cpu:\n  threshold_percent: true\n", "cpu.threshold_percent"),  # bool tuzağı
        ("cpu:\n  duration_s: .nan\n", "cpu.duration_s"),
        ('memory:\n  min_available_mb: "400"\n', "memory.min_available_mb"),
        ("memory:\n  duration_s: 0\n", "memory.duration_s"),
        ("cooldown_s: -1\n", "cooldown_s"),
        ("actions:\n  nice_value: 20\n", "actions.nice_value"),
        ("actions:\n  nice_value: 5.5\n", "actions.nice_value"),
        ('actions:\n  enabled: "evet"\n', "actions.enabled"),
        ("actions:\n  dry_run: 1\n", "actions.dry_run"),
        ("whitelist: firefox\n", "whitelist"),
        ("whitelist:\n", "whitelist"),
        ('whitelist:\n  - ""\n', "whitelist"),
        ("whitelist:\n  - abcdefghijklmnop\n", "whitelist"),  # 16 karakter
    ],
)
def test_invalid_values(tmp_path, text, key):
    with pytest.raises(ConfigError, match=re.escape(key)):
        load_config(write(tmp_path, text))

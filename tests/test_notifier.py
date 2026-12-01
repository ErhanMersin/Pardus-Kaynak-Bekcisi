import logging
import subprocess

import pytest

from pkb import notifier
from pkb.notifier import format_message, notify
from pkb.rules import Alert

CPU_ALERT = Alert("cpu", 1234, "firefox", 95.4, 90, 0.0, 16.0)
MEM_ALERT = Alert("memory", None, None, 300, 400, 2.0, 18.0)


@pytest.fixture
def calls(monkeypatch):
    """subprocess.run'ı sahtesiyle değiştirir; çağrılan komutları kaydeder."""
    recorded = []

    def fake_run(cmd, **kwargs):
        recorded.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(notifier.subprocess, "run", fake_run)
    return recorded


def failing_run(exc):
    def fake_run(cmd, **kwargs):
        raise exc
    return fake_run


# --- format_message ---

def test_format_cpu():
    assert format_message(CPU_ALERT) == (
        "PKB: Yüksek CPU",
        "firefox (PID 1234) 16 sn'dir %95 CPU kullanıyor (eşik %90)",
    )


def test_format_memory():
    assert format_message(MEM_ALERT) == (
        "PKB: Bellek azaldı",
        "Kullanılabilir bellek 300 MB, 16 sn'dir eşiğin (400 MB) altında",
    )


def test_format_memory_single_process():
    alert = Alert("memory", 1234, "stress-ng-vm", 300, 400, 2.0, 18.0, 3172.0, 1, 3172.0)
    assert format_message(alert)[1] == (
        "Kullanılabilir bellek 300 MB, 16 sn'dir eşiğin (400 MB) altında. "
        "En çok kullanan: stress-ng-vm (PID 1234) 3.1 GB"
    )


def test_format_memory_with_same_name_group():
    alert = Alert("memory", 1234, "firefox", 300, 400, 2.0, 18.0, 650.0, 8, 2662.0)
    assert format_message(alert)[1].endswith(
        "En çok kullanan: firefox (PID 1234) 650 MB; aynı adlı 8 süreç toplam 2.6 GB"
    )


def test_format_unknown_kind():
    with pytest.raises(ValueError):
        format_message(Alert("disk", None, None, 1, 1, 0.0, 0.0))


# --- notify ---

def test_notify_sends_desktop_notification(calls):
    assert notify(CPU_ALERT) is True
    title, body = format_message(CPU_ALERT)
    assert calls == [
        ["notify-send", "--app-name=PKB", "--urgency=critical", "--", title, body]
    ]


def test_notify_always_logs(calls, caplog):
    with caplog.at_level(logging.WARNING, logger="pkb.notifier"):
        notify(MEM_ALERT)
    assert "Bellek azaldı" in caplog.text


def test_dangerous_process_name_is_passed_as_plain_text(calls):
    alert = Alert("cpu", 1, "-x; rm -rf ~", 99, 90, 0.0, 16.0)
    notify(alert)
    # Ad, tek bir liste öğesinin içinde düz metin olarak durur; "--"dan sonra gelir.
    cmd = calls[0]
    assert cmd.index("--") < len(cmd) - 1
    assert cmd[-1].startswith("-x; rm -rf ~ (PID 1)")


@pytest.mark.parametrize(
    "exc, message",
    [
        (FileNotFoundError(), "bulunamadı"),
        (subprocess.TimeoutExpired("notify-send", 5), "yanıt vermedi"),
        (subprocess.CalledProcessError(1, "notify-send", stderr="dbus hatası\n"), "dbus hatası"),
        (PermissionError("izin yok"), "çalıştırılamadı"),
    ],
)
def test_notify_failure_does_not_crash(monkeypatch, caplog, exc, message):
    monkeypatch.setattr(notifier.subprocess, "run", failing_run(exc))
    with caplog.at_level(logging.WARNING, logger="pkb.notifier"):
        assert notify(CPU_ALERT) is False
    # Alarm yine de günlüğe yazılmış olmalı, ardından hata kaydı gelmeli.
    assert "Yüksek CPU" in caplog.text
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(errors) == 1 and message in errors[0].getMessage()

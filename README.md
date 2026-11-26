# Pardus Kaynak Bekçisi (PKB)
BIL461 İşletim Sistemleri projesi.

## Klasör yapısı
- `pkb/collector.py` – /proc toplayıcı (Delfin)
- `pkb/config.py`, `pkb/rules.py`, `pkb/notifier.py`, `pkb/actions.py` – yapılandırma, kural motoru, uyarı, eylem (Zeynep)
- `pkb/main.py` – ana döngü
- `config/pkb.yaml` – eşikler ve beyaz liste
- `systemd/`, `debian/`, `scripts/` – servis, paketleme, test betikleri (Erhan)
- `tests/` – pytest testleri
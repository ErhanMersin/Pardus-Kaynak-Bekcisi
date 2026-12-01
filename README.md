# Pardus Kaynak Bekçisi (PKB)
BIL461 İşletim Sistemleri projesi.

## Klasör yapısı
- `pkb/collector.py` – /proc toplayıcı (Delfin)
- `pkb/config.py`, `pkb/rules.py`, `pkb/notifier.py`, `pkb/actions.py` – yapılandırma, kural motoru, uyarı, eylem (Zeynep)
- `pkb/main.py` – ana döngü
- `config/pkb.yaml` – eşikler ve beyaz liste
- `systemd/`, `debian/`, `scripts/` – servis, paketleme, test betikleri (Erhan)
- `tests/` – pytest testleri

## Kurulum
Paketi derleme, kurma, çalıştırma ve kaldırma adımları: [docs/kurulum.md](docs/kurulum.md)

## Testler ve ölçümler
Birim testleri: `python3 -m pytest -q tests`. Pardus üzerindeki ölçüm betikleri: [scripts/README.md](scripts/README.md), sonuçlar: [docs/test-sonuclari.md](docs/test-sonuclari.md)

- Test raporu: [docs/test-raporu.md](docs/test-raporu.md)
- Servis, paketleme ve test kısmının açıklaması (Erhan): [docs/servis-paketleme-test.md](docs/servis-paketleme-test.md)

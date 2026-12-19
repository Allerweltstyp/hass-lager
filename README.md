# Lager – Inventar für zu Hause

Home-Assistant-App (früher „Add-on“), um Gegenstände wiederzufinden: verschachtelte Orte
(Haus › Keller › Regal 2 › Kiste), Tags, Fotos, Mengen und eine schnelle Suche.
Läuft vollständig lokal auf dem Home-Assistant-Server und ist nur über die
Home-Assistant-Anmeldung (Ingress) erreichbar.

📖 **[Anleitung mit Bildern und Anwendungsfällen](docs/anleitung.md)** · [Installation & technische Details](lager/DOCS.md)

## Stand / Fahrplan

- [x] **Phase 1 – Kern:** Orte, Gegenstände, Tags, Fotos & Belege, Mengen mit
      Mindestbestand, Verleih, Volltextsuche, Verlauf, mobile Oberfläche
- [x] **Phase 2 – Scannen:** Barcode/QR-Scan mit der Handykamera (Abgleich nur mit dem eigenen Bestand),
      QR-Etiketten für A4-Bögen, Kisten-Modus
- [x] **Phase 3 – Home Assistant:** Assist („Wo ist …?“), Sensoren, Einkaufsliste,
      Erinnerungen für Verleih und Garantie
- [x] **Phase 4a – NFC, Import/Export, Erinnerungen:** NFC-Tags mit Benachrichtigung, CSV/ZIP-Export,
      CSV-Import mit Vorschau, Wiederherstellen, eigene (wiederkehrende) Erinnerungen
- [ ] **Phase 4b – KI:** Foto-Erkennung per KI (mit Kostenlimit)

## Installation

Siehe [lager/DOCS.md](lager/DOCS.md).

## Entwicklung

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r lager/requirements.txt pytest httpx
pytest tests
# Integration mit echtem Home Assistant testen:
pip install pytest-homeassistant-custom-component hassil home-assistant-intents
pytest -c tests_ha/pytest.ini tests_ha
# lokal starten (ohne Home Assistant):
cd lager && LAGER_DATA_DIR=/tmp/lager LAGER_TRUSTED='*' uvicorn app.main:app --port 8099
```

Datenbank-Änderungen nur als **neue** Einträge am Ende von `MIGRATIONS` in
`lager/app/db.py`; vor jeder Migration wird automatisch ein Backup angelegt.

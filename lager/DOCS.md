# Lager

## Installation

1. In Home Assistant: **Einstellungen → Apps → App-Store → ⋮ → Repositories**
   (nicht im Marketplace, der installiert keine Apps).
2. `https://github.com/Allerweltstyp/lager` eintragen und **Hinzufügen**.
3. Die App **Lager** auswählen → **Installieren** (der erste Bau dauert auf kleinen
   Geräten einige Minuten) → **Starten**. „In der Seitenleiste anzeigen“ aktivieren.

## Nutzung

- **Orte**: Lege eine Struktur an, beliebig tief, z. B. Haus › Keller › Regal 2 › Kiste Elektro.
- **Neu**: Gegenstand mit Ort, Tags, Fotos und optional Menge erfassen.
  „Speichern & nächster am selben Ort“ beschleunigt das Erfassen ganzer Kisten.
- **Suchen**: findet Namen, Wortteile („maschine“ → „Bohrmaschine“), Tags, Ortsnamen,
  Notizen und Barcodes.
- **Menge zählen**: Mit Mindestbestand erscheint der Gegenstand unter „nachkaufen“.

Alle Benutzer von Home Assistant können die App nutzen, auch ohne Admin-Rechte;
Änderungen werden mit ihrem Namen im Verlauf gespeichert. Erscheint „Lager“ bei
jemandem nicht in der Seitenleiste: im eigenen Profil unter „Seitenleiste ändern“ einblenden.
Hinweis: Jeder Nutzer kann alles im Lager anlegen, ändern und löschen. Die
App-Einstellungen bleiben Admins vorbehalten.

## Scannen

- **Scannen** (links in der Leiste; in der Mitte sitzt die Suche): Lager-Etikett → öffnet den Ort/Gegenstand; Produkt-Barcode →
  zeigt vorhandene Gegenstände oder bietet an, das Produkt mit Name und Bild anzulegen.
- Erlaubt das Handy bzw. die Home-Assistant-App die Live-Kamera nicht, nutze **„Foto aufnehmen“**
  (Code möglichst groß und scharf fotografieren) oder **„Eintippen“**.
- **Kisten-Modus** (auf jeder Ortsseite): nacheinander scannen, was in die Kiste kommt.
  Bekanntes wird hierher verschoben (gezählte Dinge: Menge +1), Unbekanntes direkt angelegt.

## Etiketten

1. Bei Orten/Gegenständen **🏷 Etikett** antippen (bei Orten auch „inkl. Unterorte“).
2. **Tags → 🏷 Etiketten drucken**: Bogen wählen, ggf. bereits benutzte Etiketten überspringen.
3. **Vorschau & Drucken** (am Computer Vorschau, am Handy Teilen-Menü) und mit „Tatsächliche Größe / 100 %“ drucken – am besten vom PC aus.
   Vorher einmal mit „Rahmen drucken“ auf Normalpapier testen.

## Sicherheit & Daten

- Kein offener Port: Zugriff ausschließlich über Home Assistant (Ingress, inkl. Anmeldung).
  Von unterwegs funktioniert es überall dort, wo du Home Assistant erreichst.
- Daten liegen in `/data` der App (Datenbank `lager.db` + Ordner `photos`) und sind
  in den normalen **Home-Assistant-Backups** enthalten. Tipp: Backups zusätzlich auf
  ein NAS legen (Einstellungen → System → Speicher → Netzwerkspeicher).
- Produktdaten-Abfragen senden nur den Barcode an die Datenbanken; abschaltbar unter
  *Konfiguration → Produktdaten nachschlagen*. Produktbilder werden nur von öffentlichen
  Servern geladen (kein Zugriff auf Geräte im Heimnetz).
- Fotos werden auf max. 1600 px verkleinert (≈ 150–300 KB), um den Speicher
  kleiner Geräte zu schonen.
- Vor jeder Datenbank-Änderung durch ein Update wird automatisch eine Sicherung
  angelegt (die letzten 10 bleiben erhalten).

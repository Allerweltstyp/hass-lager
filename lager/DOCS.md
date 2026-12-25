# Lager

Ausführliche Anleitung mit Bildern und Anwendungsfällen:
https://github.com/Allerweltstyp/lager/blob/main/docs/anleitung.md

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
  zeigt die Gegenstände mit diesem Barcode oder bietet an, einen neuen damit anzulegen.
- Erlaubt das Handy bzw. die Home-Assistant-App die Live-Kamera nicht, nutze **„Foto aufnehmen“**
  (Code möglichst groß und scharf fotografieren) oder **„Eintippen“**.
- **Kisten-Modus** (auf jeder Ortsseite): nacheinander scannen, was in die Kiste kommt.
  Bekanntes wird hierher verschoben (gezählte Dinge: Menge +1), Unbekanntes direkt angelegt.

## Etiketten

1. Bei Orten/Gegenständen **🏷 Etikett** antippen (bei Orten auch „inkl. Unterorte“).
2. **Tags → 🏷 Etiketten drucken**: Bogen wählen, ggf. bereits benutzte Etiketten überspringen.
3. **Vorschau & Drucken** (am Computer Vorschau, am Handy Teilen-Menü) und mit „Tatsächliche Größe / 100 %“ drucken – am besten vom PC aus.
   Vorher einmal mit „Rahmen drucken“ auf Normalpapier testen.

## Home Assistant: Sensoren, Assist, Einkaufsliste, Erinnerungen

Die App bringt eine kleine Home-Assistant-Integration mit und legt sie beim Start in
`custom_components/lager` ab (abschaltbar in der App-Konfiguration).

1. Nach dem ersten Start bzw. einem Update der App **Home Assistant neu starten**
   (Einstellungen → System → Neustart). Das App-Protokoll weist darauf hin.
2. **Einstellungen → Geräte & Dienste → Integration hinzufügen → „Lager“**. Die App wird
   automatisch gefunden – nur bestätigen.
3. Unter **Lager → Konfigurieren** einstellen:
   - **Einkaufsliste**, z. B. `todo.einkaufsliste`: Gegenstände unter Mindestbestand landen dort
     automatisch (einmal pro Unterschreiten).
   - **Erinnerung bei Verleih** nach X Tagen und **Garantie-Erinnerung** X Tage vorher
     (täglich um 10 Uhr, jede Erinnerung nur einmal).
   - Optional zusätzlich an einen **Benachrichtigungsdienst** wie `notify.mobile_app_mein_handy`.

**Sensoren:** Gegenstände, Orte, Verliehen, Nachkaufen, Garantie läuft ab – die Listen stehen
in den Attributen (`gegenstaende`) und lassen sich z. B. in einer Markdown-Karte anzeigen.

**Dienste** (für Automationen/Skripte):
- `lager.find` – Suche; liefert Treffer und einen fertigen Antworttext (`speech`).
- `lager.change_quantity` – Menge ändern per Lager-Code oder Barcode, z. B. ein NFC-Tag an der
  Batteriekiste: beim Scannen `delta: -1`.

**Ereignis** `lager_reminder` – für eigene Benachrichtigungen (enthält `type`, `name`, `text`).

### Assist: „Wo ist …?“

**Einstellungen → Automationen & Szenen → Blueprints → „Lager – Wo ist …?“ → Automation
erstellen → Speichern.** Danach versteht Assist (auch per Sprache) z. B.:

- „Wo ist der Akkuschrauber?“ · „Wo sind die Batterien?“
- „Wo finde ich die Heißklebepistole?“ · „Wo habe ich den Zollstock hingelegt?“
- „Wo liegt das Ladekabel?“ · „Haben wir noch Glühbirnen?“

Hinweis: Diese Sätze haben Vorrang vor den eingebauten Assist-Sätzen. „Wo ist Papa?“ würde
also ebenfalls im Lager gesucht. Wer das nicht möchte, kann die Automation anpassen.

## Erinnerungen am Gegenstand

Gegenstand öffnen → **🔔 Erinnerung hinzufügen**: Text (z. B. „Batterie wechseln“), Datum und
optional eine Wiederholung (wöchentlich bis jährlich). Am Stichtag kommt die Erinnerung über die
Lager-Integration – zusammen mit den Verleih- und Garantie-Erinnerungen (täglich um 10 Uhr,
an die eingestellten Benachrichtigungen). **✓ Erledigt** schiebt eine wiederkehrende Erinnerung
auf den nächsten Termin, eine einmalige verschwindet. Fällige und bald fällige Erinnerungen
zeigt die Startseite als „🔔 Erinnerungen“.

## Archiv

Für Dinge, die du nicht mehr hast: Gegenstand öffnen → ganz unten **🗄 Archivieren** und einen Grund
wählen (verbraucht, verkauft, verschenkt …). Archivierte Dinge zählen nirgends mehr mit – nicht in
Orten, Suche, Nachkaufen, Erinnerungen und Home Assistant –, bleiben aber mit Fotos, Barcode und Verlauf
erhalten. Das Archiv steht unter **Tags → 🗄 Archiv**; die Suche weist auf Treffer im Archiv hin.

**↩ Aus dem Archiv holen** schlägt den früheren Ort vor und fragt bei gezählten Dingen nach der neuen
Menge. Praktisch für Verbrauchsmaterial: Barcode scannen → der archivierte Eintrag erscheint → zurückholen.
Im Kisten-Modus kommt ein gescannter archivierter Gegenstand direkt in die Kiste.

## NFC-Tags

Für Kisten, Schränke oder Gegenstände: Handy an den Tag halten → der Inhalt kommt als
Benachrichtigung, ein Tipp darauf öffnet ihn in der Lager-App. Funktioniert auf dem iPhone
auch bei gesperrtem Bildschirm. Voraussetzung: die Lager-Integration ist eingerichtet (siehe oben).

1. In der Lager-App beim Ort oder Gegenstand auf **📶 NFC-Tag** tippen und die Tag-ID
   (z. B. `lager-L-K7QHX2`) kopieren.
2. In der **Home-Assistant-App** am Handy: *Einstellungen → Tags → Tag hinzufügen*, Name eingeben,
   bei **Tag-ID** die kopierte ID einfügen → *Erstellen*.
3. Den Tag öffnen → **Tag schreiben** → Handy an den NFC-Aufkleber halten.

Die Benachrichtigung geht an das Handy, das gescannt hat. Abschaltbar unter
*Lager → Konfigurieren → NFC-Tags*. Für eigene Automationen gibt es das Ereignis
`lager_tag_scanned` (mit `code`, `device_id`, `type`, `name`).

## Import & Export

Unter **Neu → ⇅ Import & Export** (oben rechts):

- **Tabelle exportieren (CSV)** – alle Gegenstände mit Ort, Tags, Menge, Kaufdatum, Preis,
  Garantie und Verleih; öffnet sich in Excel/Numbers (z. B. für die Hausratversicherung).
- **Alles exportieren (ZIP)** – inkl. Fotos und Belegen, als eigene Sicherung.
- **Tabelle einlesen (CSV)** – viele Gegenstände auf einmal anlegen. Erste Zeile mit
  Überschriften, mindestens `Name`; Orte als Pfad wie `Haus › Keller › Regal 2` (auch `>` oder `/`)
  werden bei Bedarf angelegt. Enthält ein neuer Ortsname selbst einen Schrägstrich, trenne mit `›`:
  `Haus › Kabel/Adapter`. Erst Vorschau, dann **Übernehmen** (vorher automatische Sicherung).
  Zeilen mit einem vorhandenen `Code` aus einem Export werden aktualisiert – so kannst du einen
  Export in Excel bearbeiten und wieder einlesen. Dabei leert eine leere Zelle das Feld (z. B. ein
  Kaufdatum löschen); eine Spalte, die in der Datei fehlt, bleibt unverändert. Unter **Vorlage** gibt es eine Beispieldatei.
- **Komplettpaket zurückspielen** – nur in ein leeres Lager (z. B. nach einer Neuinstallation).

## Sicherheit & Daten

- Kein offener Port: Zugriff ausschließlich über Home Assistant (Ingress, inkl. Anmeldung).
  Von unterwegs funktioniert es überall dort, wo du Home Assistant erreichst.
  Die Integration spricht die App im internen Home-Assistant-Netz mit einem geheimen
  Token an; der Token liegt nur in der App und in der (nicht öffentlichen) HA-Konfiguration.
- In der Home-Assistant-Konfiguration kommt die App nur an `custom_components/lager` und
  `blueprints/automation/lager` (dort legt sie Integration und Assist-Vorlage ab). Alles andere, z. B.
  `secrets.yaml` oder Anmeldedaten, sperrt ein AppArmor-Profil (`apparmor.txt`) – auch zum Lesen.
  Das setzt ein System mit AppArmor voraus, wie Home Assistant OS. Die Integration selbst läuft in
  Home Assistant und hat dort dieselben Rechte wie jede andere Integration.
- Daten liegen in `/data` der App (Datenbank `lager.db` + Ordner `photos`) und sind
  in den normalen **Home-Assistant-Backups** enthalten. Tipp: Backups zusätzlich auf
  ein NAS legen (Einstellungen → System → Speicher → Netzwerkspeicher).
- Die App stellt **keine Verbindungen ins Internet** her. Barcodes werden nur mit dem eigenen
  Bestand abgeglichen (die frühere Produktdaten-Abfrage wurde in 0.4.7 entfernt), und die
  Oberfläche lädt ausschließlich eigene Dateien (Content-Security-Policy).
- Fotos werden auf max. 1600 px verkleinert (≈ 150–300 KB), um den Speicher
  kleiner Geräte zu schonen.
- Vor jeder Datenbank-Änderung durch ein Update wird automatisch eine Sicherung
  angelegt (die letzten 10 bleiben erhalten).

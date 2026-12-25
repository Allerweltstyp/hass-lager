# Changelog

## 0.5.4
- **Weniger Rechte in Home Assistant**: Die App kommt in der Home-Assistant-Konfiguration nur noch an
  `custom_components/lager` und `blueprints/automation/lager`. Alles andere darin (z. B. `secrets.yaml`,
  Anmeldedaten, andere Integrationen) ist per AppArmor gesperrt, auch zum Lesen.
- Nach dem Update Home Assistant einmal neu starten, wie bei jeder neuen Version.

## 0.5.3
- Behoben: Beim Einlesen einer Tabelle wurden Ortsnamen mit Trennzeichen zerlegt. Aus „Kabel/Adapter“
  wurde „Kabel › Adapter“, und der Gegenstand landete dort. Vorhandene Orte werden jetzt am ganzen
  Namen erkannt. Steht `›` im Pfad (wie im Export), trennt nur dieses Zeichen.

## 0.5.2
- **Import & Export** ist umgezogen: jetzt unter **Neu** (oben rechts) statt unter Tags.

## 0.5.1
- **Fotos drehen**: Foto antippen → **⟲ Links** / **⟳ Rechts**, oder unter „Fotos verwalten“ mit ⟳.
  Gilt auch für Belege; Vorschaubilder in Listen werden sofort aktualisiert.

## 0.5.0
- **Archiv** für Dinge, die du nicht mehr hast (verbraucht, verkauft, verschenkt, entsorgt, kaputt,
  verloren): Gegenstand öffnen → **🗄 Archivieren**. Er verschwindet aus Orten, Suche, Hinweisen,
  Einkaufsliste und Home Assistant, bleibt aber mit Fotos, Barcode und Verlauf erhalten.
- **Aus dem Archiv holen**: früheren Ort übernehmen oder neuen wählen, bei gezählten Dingen die neue Menge
  eingeben. Ein gescannter Barcode findet auch archivierte Dinge; im Kisten-Modus kommen sie direkt
  zurück in die Kiste.
- Die Suche zeigt „… weitere im Archiv“, das Archiv selbst steht unter **Tags → 🗄 Archiv**.
- Export: neue Spalten „Archiviert am“, „Archiv-Grund“ und „Zuletzt in“.
- Behoben: Wurde ein Auswahlfenster ohne Auswahl geschlossen (z. B. mit Escape), zählte das als
  Klick auf die erste Schaltfläche.

## 0.4.7
- **Produktdaten-Abfrage entfernt** (Open Food Facts, UPCitemdb): Die App stellt keine Verbindungen
  ins Internet mehr her und lädt keine fremden Bilder. Zwischengespeicherte Abfrageergebnisse
  werden gelöscht, die Option „Produktdaten nachschlagen“ entfällt.
- Barcodes scannen und am Gegenstand speichern funktioniert weiter: Ein gescannter Barcode findet
  den passenden Gegenstand im eigenen Bestand.
- Zusätzlicher Schutz der Oberfläche: Sie lädt nur noch eigene Dateien (Content-Security-Policy).
- Neue **Anleitung mit Bildern und Anwendungsfällen** (`docs/anleitung.md` im Repository).

## 0.4.6
- Leere Datumsfelder sind wieder so hoch wie die übrigen Eingabefelder (seit 0.4.5 zu hoch).

## 0.4.5
- Safari am Mac zeigt in leeren Datumsfeldern das heutige Datum an, als wäre es eingetragen.
  Leere Datumsfelder werden jetzt wirklich leer dargestellt, auch direkt nach ✕.

## 0.4.4
- Datum löschen in Safari am Mac: Daten vom Server werden nicht mehr zwischengespeichert. Safari
  zeigte nach dem Speichern teils die alten Werte an.
- Falls der Server ein Datum trotzdem nicht löscht, erscheint statt „Gespeichert“ ein Hinweis.

## 0.4.3
- **Zurück-Schaltflächen** oben links: vom Gegenstand direkt zu seinem Lagerort, vom Ort zum
  übergeordneten Ort, beim Bearbeiten „Abbrechen“.
- Nach Updates lädt der Browser die neue Oberfläche sicher neu (Versionskennung an Skripten).
  Behebt, dass Safari am Mac noch eine alte Version zeigte – u. a. beim Löschen von Datumsfeldern.

## 0.4.2
- Datum löschen mit ✕ funktioniert jetzt auch in Safari (macOS/iOS).

## 0.4.1
- Kaufdatum und „Garantie bis“ lassen sich mit ✕ löschen (auf dem iPhone ging das bisher nicht).
- Import: Spalte „Beschreibung“ in der Vorlage und im Hilfetext; weitere Überschriften erkannt
  („Details“, „Info“). Beim Aktualisieren per Code leert eine leere Zelle das Feld.

## 0.4.0
- **Eigene Erinnerungen am Gegenstand** (z. B. „Batterie wechseln“, jährlich): Am Stichtag kommt die
  Erinnerung über Home Assistant; „✓ Erledigt“ schiebt wiederkehrende auf den nächsten Termin.
  Übersicht unter „🔔 Erinnerungen“ auf der Startseite, neuer Sensor „Erinnerungen fällig“.
  Datenbank-Migration 4 (mit automatischer Sicherung vorher).
- **NFC-Tags**: Tag-ID „lager-<Code>“ mit der Home-Assistant-App auf einen Tag schreiben. Beim Scannen
  kommt der Inhalt als Benachrichtigung aufs Handy; ein Tipp öffnet den Ort/Gegenstand in der App.
  Ereignis `lager_tag_scanned` für eigene Automationen, abschaltbar in den Integrationsoptionen.
- Direktlinks in die App (`/<App>/code/<Code>`), auch für eigene Dashboards und Benachrichtigungen.
- **Export**: Tabelle (CSV für Excel/Numbers) und Komplettpaket (ZIP inkl. Fotos).
- **Import**: Tabelle mit Vorschau; fehlende Orte werden angelegt, vorhandene Codes aktualisiert.
  Komplettpaket in ein leeres Lager zurückspielen. Vor jedem Import automatische Sicherung.

## 0.3.0
- Home-Assistant-Integration „Lager“ (wird von der App mitinstalliert):
  - Sensoren: Gegenstände, Orte, Verliehen, Nachkaufen, Garantie läuft ab
  - Dienste `lager.find` (Suche mit Antworttext) und `lager.change_quantity` (z. B. per NFC-Tag)
  - Gegenstände unter Mindestbestand automatisch auf eine Einkaufsliste
  - Erinnerungen für überfälligen Verleih und ablaufende Garantie (HA-Benachrichtigung,
    optional aufs Handy, Ereignis `lager_reminder` für eigene Automationen)
- Assist-Vorlage (Blueprint) „Lager – Wo ist …?“
- Zugriff der Integration über einen geheimen Token; neue Option „Home-Assistant-Integration installieren“.

## 0.2.6
- Etiketten: Ein Klick auf „Vorschau & Drucken“ genügt. Am Computer öffnet sich eine
  PDF-Vorschau in der App (mit Herunterladen), am Handy direkt das Teilen-Menü mit Drucken.
  Das PDF wird schon im Hintergrund erstellt.

## 0.2.5
- Etiketten-PDF: wird jetzt in der App erstellt und über „Teilen / Drucken“ weitergegeben
  (Drucken, In Dateien sichern …). Vorher öffnete sich ein neues Fenster ohne
  Home-Assistant-Anmeldung (Fehler 401).
- Fotos öffnen sich in einer Großansicht in der App statt in einem neuen Fenster.

## 0.2.4
- Suchen sitzt jetzt groß in der Mitte der unteren Leiste, Scannen ganz links.

## 0.2.3
- Produktdaten: War eine Datenbank kurz nicht erreichbar, merkte sich die App den Barcode
  7 Tage lang als „unbekannt“. Jetzt wird beim nächsten Scan erneut gefragt; solche
  Einträge werden beim Update gelöscht (vorher automatische Sicherung).

## 0.2.2
- Die Lager-Seite ist jetzt auch für Nutzer ohne Admin-Rechte sichtbar.

## 0.2.1
- Behebt den Installationsfehler „pip: not found“ mit aktuellen Home-Assistant-Versionen:
  Das Basis-Image steht jetzt fest im Dockerfile.
- Anleitung an die neuen Begriffe angepasst (Add-ons heißen in Home Assistant jetzt „Apps“).

## 0.2.0
- Scannen mit der Handykamera (Barcodes & QR); wenn die Live-Kamera nicht erlaubt ist,
  per „Foto aufnehmen“ oder Eintippen.
- Produktdaten (Name, Marke, Bild) zu EAN-Barcodes aus offenen Datenbanken, mit Zwischenspeicher;
  abschaltbar in den Add-on-Optionen.
- QR-Etiketten für Orte und Gegenstände als PDF für A4-Bögen (Zweckform/Avery oder eigene Maße),
  angebrochene Bögen weiterverwenden.
- Kisten-Modus: Gegenstände in einen Ort einscannen, mit Rückgängig.
- Datenbank-Migration 2 (Barcode-Zwischenspeicher), mit automatischer Sicherung vorher.

## 0.1.0
- Erste Version: verschachtelte Orte, Gegenstände, Tags, Fotos & Belege, Mengen mit
  Mindestbestand, Verleih-Feld, Volltextsuche (auch Wortteile), Verlauf pro Gegenstand,
  Benutzer aus Home Assistant, mobile Oberfläche.

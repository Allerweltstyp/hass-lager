# Lager – Anleitung

Lager ist ein Inventar für zu Hause. Du hältst fest, **was du hast und wo es liegt**: im Keller, in der
Garage, in welcher Kiste. Später findest du es mit wenigen Tipps oder einer Frage an Home Assistant
wieder. Die App läuft in Home Assistant und ist für das Handy gemacht. Alle im Haushalt können
gleichzeitig damit arbeiten.

> Die Bilder in dieser Anleitung zeigen erfundene Beispieldaten.
> Die technische Kurzfassung (Installation, Integration, Sicherheit) steht in der
> [App-Dokumentation](../lager/DOCS.md).

**Inhalt**

1. [Die App im Überblick](#1-die-app-im-überblick)
2. [Erste Schritte: das eigene Lager einrichten](#2-erste-schritte-das-eigene-lager-einrichten)
3. [Anwendungsfälle aus dem Alltag](#3-anwendungsfälle-aus-dem-alltag)
4. [Alle Funktionen im Detail](#4-alle-funktionen-im-detail)
5. [Home Assistant: Sprache, Benachrichtigungen, Einkaufsliste](#5-home-assistant-sprache-benachrichtigungen-einkaufsliste)
6. [Fragen und Probleme](#6-fragen-und-probleme)

---

## 1. Die App im Überblick

Du öffnest Lager über die Seitenleiste von Home Assistant, in der Handy-App oder im Browser.
Unten ist eine Leiste mit fünf Bereichen:

| Bereich | Wofür |
|---|---|
| **⌖ Scannen** | Etikett, Barcode oder QR-Code mit der Kamera lesen |
| **⌂ Orte** | Die Struktur deines Hauses: Räume, Regale, Kisten |
| **⌕ Suchen** (Mitte) | Startseite: Suche, zuletzt geänderte Dinge und Hinweise |
| **＋ Neu** | Einen Gegenstand erfassen, außerdem **Import & Export** (oben rechts) |
| **# Tags** | Stichwörter verwalten, außerdem **Etiketten drucken** und **Archiv** |

<p>
<img src="bilder/01-suche.png" width="260" alt="Startseite mit Suche und Hinweisen">
<img src="bilder/22-computer.png" width="520" alt="Dieselbe App am Computer">
</p>

**Begriffe**

- **Ort**: ein Platz, an dem Dinge liegen, zum Beispiel *Haus › Keller › Regal 1 › Kiste Elektro*. Orte
  lassen sich beliebig tief verschachteln.
- **Gegenstand**: ein Ding oder eine Sorte Dinge, zum Beispiel *Akkuschrauber* oder *Batterien AA (6 Stück)*.
- **Tag**: ein Stichwort wie *#Werkzeug* oder *#Weihnachten*. Ein Gegenstand kann mehrere Tags haben.
- **Code**: Jeder Ort und jeder Gegenstand bekommt automatisch einen kurzen Code, zum Beispiel
  `L-A5ZAQB` für Orte und `G-FCJBFH` für Gegenstände. Dieser Code steckt im QR-Etikett und im NFC-Tag.

**Oben links** steht auf jeder Unterseite eine Zurück-Schaltfläche. Vom Gegenstand führt sie
zu seinem Ort, vom Ort zum übergeordneten Ort. Über die Pfadzeile darunter
(*Orte › Haus › Keller*) springst du mehrere Ebenen auf einmal.

---

## 2. Erste Schritte: das eigene Lager einrichten

### Schritt 1: Orte anlegen

Überlege dir eine grobe Struktur. Sie muss nicht perfekt sein, du kannst Orte jederzeit umbenennen
und verschieben.

1. **Orte → ＋ Ort anlegen**, zum Beispiel *Haus* und *Garage*.
2. Einen Ort öffnen → **＋ Unterort**, zum Beispiel *Keller* in *Haus*, *Regal 1* im *Keller*.
3. Kisten, Schubladen und Fächer sind ebenfalls Orte, zum Beispiel *Kiste Elektro* in *Regal 1*.

<p>
<img src="bilder/04-orte.png" width="260" alt="Liste der obersten Orte">
<img src="bilder/05-ort-keller.png" width="260" alt="Ort Keller mit Unterorten">
<img src="bilder/06-ort-kiste.png" width="260" alt="Kiste mit Inhalt">
</p>

> **Tipp:** Lege so fein an, wie du später suchen willst. „Kiste Elektro“ ist hilfreicher als nur
> „Keller“, wenn im Keller viele Kisten stehen.

### Schritt 2: Gegenstände erfassen

Am schnellsten geht es direkt vom Ort aus: Ort öffnen → **＋ Gegenstand**. Der Ort ist dann schon
eingetragen.

1. **Name** eingeben. Das ist das einzige Pflichtfeld.
2. Optional **Tags** vergeben: tippen, dann Enter oder Komma.
3. Optional **Fotos** hinzufügen. Ein Foto hilft enorm beim Wiederfinden.
4. **Menge zählen** einschalten, wenn es um Stückzahlen geht (Batterien, Schrauben, Vorräte).
5. Unter **Weitere Angaben** stehen Barcode, Kaufdatum, Preis, Garantie, Verleih und Notizen.

Mit **Speichern & nächster am selben Ort** erfasst du eine ganze Kiste am Stück, ohne jedes Mal den
Ort neu zu wählen.

<p>
<img src="bilder/10-neu.png" width="260" alt="Neuen Gegenstand erfassen">
<img src="bilder/09-bearbeiten.png" width="260" alt="Alle Felder eines Gegenstands">
</p>

### Schritt 3: Etiketten drucken und aufkleben

QR-Etiketten auf Kisten und Regalen sparen später viel Sucherei: scannen, und du siehst sofort den Inhalt.

1. Beim Ort oder Gegenstand auf **🏷 Etikett** tippen. Bei Orten mit Unterorten fragt die App, ob
   die Unterorte mitgedruckt werden sollen. Die Etiketten landen auf einer **Druckliste**.
2. **Tags → 🏷 Etiketten drucken**. Hier kannst du auch mit **Alle Orte hinzufügen** alles auf einmal drucken.
3. Deinen **Etikettenbogen** (A4) wählen. Ist der Bogen schon angebrochen, trägst du ein, wie viele
   Etiketten **übersprungen** werden sollen.
4. **📄 Vorschau & Drucken**: Am Computer öffnet sich eine Vorschau, am Handy das Teilen-Menü.

<p>
<img src="bilder/19-etiketten.png" width="260" alt="Druckliste für Etiketten">
<img src="bilder/23-etikettenbogen.png" width="420" alt="Ausschnitt eines gedruckten Etikettenbogens">
</p>

> **Wichtig beim Drucken:** „Tatsächliche Größe / 100 %“ wählen, nicht „An Seite anpassen“. Beim
> ersten Mal mit **Rahmen drucken** auf Normalpapier testen und gegen den Etikettenbogen halten.
> Am zuverlässigsten druckst du vom Computer aus.

---

## 3. Anwendungsfälle aus dem Alltag

### „Wo ist eigentlich der Akkuschrauber?“

**Suchen** (Mitte der Leiste) → Begriff eintippen. Gefunden wird schon während des Tippens, auch
mit **Wortteilen**: „schraub“ findet „Akkuschrauber“, „maschine“ findet „Bohrmaschine“. Die Suche
durchsucht Namen, Beschreibungen, Notizen, Tags, Ortsnamen und Barcodes. Ein Tipp auf den Treffer
zeigt den Gegenstand mit Ort und Foto.

<p>
<img src="bilder/02-suchtreffer.png" width="260" alt="Suchtreffer für akku">
<img src="bilder/07-gegenstand.png" width="260" alt="Gegenstand mit Foto und Angaben">
</p>

Mit eingerichteter Home-Assistant-Integration geht es auch per Sprache, siehe
[Abschnitt 5](#5-home-assistant-sprache-benachrichtigungen-einkaufsliste): *„Wo ist der Akkuschrauber?“*

### „Was ist in dieser Kiste?“

**Scannen** → Kamera auf das QR-Etikett der Kiste halten. Die App öffnet direkt den Ort mit seinem
Inhalt, ohne Kiste aufzumachen und ohne Suchen.

<p>
<img src="bilder/11-scannen.png" width="260" alt="Scannen-Seite">
<img src="bilder/06-ort-kiste.png" width="260" alt="Inhalt der gescannten Kiste">
</p>

Noch bequemer geht es mit einem **NFC-Aufkleber**: Handy an die Kiste halten, und der Inhalt kommt als
Benachrichtigung, auf dem iPhone sogar bei gesperrtem Bildschirm. Die Einrichtung steht unter
[NFC-Tags](#nfc-tags).

### Eine Kiste einräumen oder umräumen: der Kisten-Modus

Du packst eine Kiste und willst nicht jeden Gegenstand einzeln bearbeiten:

1. Den Ort (die Kiste) öffnen → **📦 Kisten-Modus** → **📷 Scannen**.
2. Nacheinander die Etiketten oder Barcodes der Dinge scannen, die hineinkommen.
   - Ein Gegenstand von woanders wird **hierher verschoben**.
   - Bei gezählten Dingen erhöht sich die **Menge um 1**.
   - Ein **unbekannter Barcode** wird direkt als neuer Gegenstand angelegt, du gibst nur einen Namen ein.
3. Jede Aktion lässt sich in der Liste **rückgängig** machen.

<img src="bilder/14-kistenmodus.png" width="260" alt="Kisten-Modus">

### Vorräte im Blick behalten und nachkaufen

1. Beim Gegenstand **Menge zählen** einschalten, Einheit (Stück, Packungen, Rollen …) und einen
   **Mindestbestand** eintragen.
2. Auf der Seite des Gegenstands änderst du die Menge mit **−** und **+**, ohne den Bearbeiten-Dialog.
3. Fällt die Menge unter den Mindestbestand, erscheint auf der Startseite der Hinweis
   **„… nachkaufen“**. Ein Tipp darauf zeigt die Liste.

<p>
<img src="bilder/08-menge.png" width="260" alt="Menge mit Plus und Minus ändern">
<img src="bilder/03-nachkaufen.png" width="260" alt="Liste: nachkaufen">
</p>

Mit der Home-Assistant-Integration landen diese Dinge automatisch auf deiner **Einkaufsliste**
in Home Assistant.

### Etwas verleihen

Bearbeiten → **Weitere Angaben → Verliehen an**, zum Beispiel „Nachbarn (Familie Berg)“. Die App merkt sich
das Datum. Auf der Startseite zeigt **„… verliehen“** alle verliehenen Dinge. Kommt der
Gegenstand zurück, leerst du das Feld wieder. Mit der Integration erinnert Home Assistant nach einer
einstellbaren Zahl von Tagen daran.

<img src="bilder/21-verliehen.png" width="260" alt="Liste der verliehenen Gegenstände">

### Garantie, Kaufbelege und die Hausratversicherung

- Beim Gegenstand **Kaufdatum**, **Preis** und **Garantie bis** eintragen. Ein Datum löschst du mit
  **✕** neben dem Feld und dann **Speichern**.
- Den Kassenbon fotografieren: Gegenstand öffnen → **🧾 Beleg hinzufügen**.
- Mit der Integration kommt rechtzeitig vor Ablauf der Garantie eine Erinnerung.
- Für die Versicherung, etwa nach einem Schaden: **Neu → ⇅ Import & Export → Tabelle
  exportieren**. Die Liste mit Preisen und Kaufdaten öffnet sich in Excel oder Numbers.

### Wartung und wiederkehrende Aufgaben

Rauchmelder-Batterie, Filter tauschen, Akkus laden: Gegenstand öffnen → **🔔 Erinnerung hinzufügen**.
Du gibst Text, Datum und optional eine Wiederholung ein (wöchentlich, monatlich, vierteljährlich,
halbjährlich, jährlich).

- Fällige Erinnerungen zeigt die Startseite als **„🔔 Erinnerungen“**.
- **✓ Erledigt** schiebt eine wiederkehrende Erinnerung auf den nächsten Termin. Eine einmalige
  Erinnerung verschwindet.
- Mit der Integration kommt am Stichtag eine Benachrichtigung aufs Handy.

<p>
<img src="bilder/16-erinnerung-neu.png" width="260" alt="Neue Erinnerung anlegen">
<img src="bilder/17-erinnerungen.png" width="260" alt="Übersicht der Erinnerungen">
</p>

### Etwas ist aufgebraucht, verkauft oder kaputt: das Archiv

Löschen ist endgültig. Für Dinge, die du **nicht mehr hast, aber mal hattest**, gibt es das Archiv:

1. Gegenstand öffnen → ganz unten **🗄 Archivieren**.
2. Grund wählen: verbraucht, verkauft, verschenkt, entsorgt, kaputt, verloren oder ohne Grund.

Der Gegenstand verschwindet dann aus seinem Ort, aus der Suche, aus „nachkaufen“, aus den Erinnerungen und
aus Home Assistant. Name, Fotos, Barcode, Kaufdaten und Verlauf bleiben aber erhalten.

<p>
<img src="bilder/24-archivieren.png" width="260" alt="Gegenstand archivieren">
<img src="bilder/26-archiv.png" width="260" alt="Das Archiv">
</p>

**Wieder beschafft?** Zum Beispiel Grillanzünder, die du jedes Frühjahr neu kaufst:

- **Barcode der neuen Packung scannen**. Die App findet den archivierten Eintrag.
  Oder suchen: Die Suche zeigt „… weitere im Archiv“.
- **↩ Aus dem Archiv holen** schlägt den früheren Ort vor („Nach Vorratsregal“). Du kannst auch einen
  anderen Ort wählen. Bei gezählten Dingen fragt die App nach der neuen Menge.
- Im **Kisten-Modus** kommt ein gescannter archivierter Gegenstand direkt zurück in die Kiste.

<p>
<img src="bilder/25-archiv-gegenstand.png" width="260" alt="Archivierter Gegenstand mit Zurückholen-Schaltfläche">
<img src="bilder/27-suche-archiv-hinweis.png" width="260" alt="Suche weist auf Treffer im Archiv hin">
</p>

Das ganze Archiv findest du unter **Tags → 🗄 Archiv**. Im Tabellen-Export stehen archivierte Dinge mit
Datum, Grund und letztem Ort. So weißt du auch später noch, was du wann verkauft hast.

### Umräumen

- **Einen Gegenstand** umräumen: Gegenstand öffnen → **Verschieben** → neuen Ort wählen. Im Auswahlfenster
  kannst du nach Orten suchen.
- **Einen ganzen Ort** samt Inhalt umräumen, zum Beispiel eine Kiste in ein anderes Regal: Ort öffnen →
  **Bearbeiten → Verschieben**.
- **Viele Dinge auf einmal** in eine Kiste: [Kisten-Modus](#eine-kiste-einräumen-oder-umräumen-der-kisten-modus).

### Eine bestehende Liste übernehmen

Du hast schon eine Liste in Excel oder Numbers? Dann musst du nicht alles abtippen.

1. **Neu → ⇅ Import & Export → Vorlage** lädt eine Beispieldatei mit den passenden Spalten.
2. Deine Liste als **CSV** speichern. Pflicht ist nur die Spalte **Name**. Orte schreibst du als Pfad, etwa
   `Haus › Keller › Regal 2` (auch `>` oder `/` gehen). Fehlende Orte legt die App selbst an.
   Enthält ein neuer Ortsname selbst einen Schrägstrich, trenne mit `›`: `Haus › Kabel/Adapter`.
3. **Datei wählen**: Du siehst erst eine **Vorschau** mit Zeilenzahl, erkannten Spalten, neuen Orten
   und eventuellen Fehlern. Erst **Übernehmen** schreibt etwas.

Vor jedem Import legt die App automatisch eine Sicherung an.

<p>
<img src="bilder/20-import-export.png" width="260" alt="Import und Export">
<img src="bilder/20b-import-vorschau.png" width="260" alt="Vorschau vor dem Import">
</p>

> **Viele Änderungen auf einmal:** Exportiere die Tabelle, bearbeite sie in Excel und lies sie wieder
> ein. Zeilen mit einem vorhandenen **Code** werden aktualisiert statt neu angelegt. Eine leere Zelle
> leert dabei das Feld, eine Spalte, die in der Datei fehlt, bleibt unverändert.

### Sichern und wiederherstellen

- Deine Daten sind automatisch in den normalen **Home-Assistant-Backups** enthalten. Am besten
  lässt du Home Assistant regelmäßig auf ein NAS oder in die Cloud sichern.
- Zusätzlich: **Import & Export → Alles exportieren** erzeugt ein ZIP-Paket mit allen Daten, Fotos und
  Belegen.
- **Komplettpaket zurückspielen** stellt so ein Paket wieder her. Das geht nur in ein **leeres** Lager,
  zum Beispiel nach einer Neuinstallation, damit nichts versehentlich überschrieben wird.

---

## 4. Alle Funktionen im Detail

### Gegenstand

| Feld | Bedeutung |
|---|---|
| Name | Pflichtfeld, wird durchsucht |
| Ort | Wo der Gegenstand liegt. Leer lassen geht, dann steht „ohne Ort“ da. |
| Tags | Stichwörter. Ein Tipp auf einen Tag zeigt alle Gegenstände mit diesem Tag. |
| Fotos | Mehrere möglich. Foto antippen zum Vergrößern und **Drehen**. Unter **Fotos verwalten** legst du das **Titelbild** fest, drehst (⟳) oder löschst Fotos. |
| Menge, Einheit, Mindestbestand | Nur mit **Menge zählen** |
| Beschreibung, Notizen | Freitext, wird durchsucht |
| Barcode / EAN | Zum Wiederfinden per Scan, mit 📷 direkt einscannen |
| Kaufdatum, Preis, Garantie bis | Für Garantie-Erinnerung und Versicherung |
| Verliehen an | Wer den Gegenstand gerade hat |

Unten auf der Seite steht der **Verlauf**: wer wann was geändert, verschoben, verliehen oder gezählt hat.

**Foto liegt quer?** Foto antippen → **⟲ Links** oder **⟳ Rechts**, so oft wie nötig, dann
**Schließen**. Das gedrehte Foto wird gespeichert und überall angezeigt, auch als Vorschaubild in Listen.

<img src="bilder/28-foto-drehen.png" width="260" alt="Foto vergrößert mit Schaltflächen zum Drehen">

### Scannen

<p>
<img src="bilder/12-scan-treffer.png" width="260" alt="Gescannter Barcode führt direkt zum Gegenstand">
<img src="bilder/13-scan-unbekannt.png" width="260" alt="Unbekannter Barcode">
</p>

| Gescannt wird … | Ergebnis |
|---|---|
| ein Lager-Etikett eines **Ortes** | Der Ort öffnet sich mit seinem Inhalt. |
| ein Lager-Etikett eines **Gegenstands** | Der Gegenstand öffnet sich. |
| ein **Produkt-Barcode**, der bei einem Gegenstand hinterlegt ist | Dieser Gegenstand öffnet sich, bei mehreren eine Auswahl. |
| ein **unbekannter Barcode** | Angebot, einen neuen Gegenstand mit diesem Barcode anzulegen |

Barcodes werden **nur mit deinem eigenen Bestand** abgeglichen. Die App fragt keine Datenbanken im
Internet ab, den Namen gibst du beim ersten Mal selbst ein.

Funktioniert die Live-Kamera nicht (manche Handys oder Apps erlauben sie nicht), gibt es im
Scan-Fenster **📷 Foto aufnehmen**: Code groß und scharf fotografieren. Oder **⌨ Eintippen**.

### Orte

Ort öffnen → **Bearbeiten**: **Umbenennen**, **Verschieben** (mit allem, was darin ist),
**Beschreibung** (zum Beispiel „graue Eurobox, oberstes Fach“) und **Löschen**. Gelöscht werden können
nur leere Orte. So geht nichts versehentlich verloren. **Alle … Gegenstände inkl. Unterorte**
zeigt den kompletten Inhalt eines Bereichs, zum Beispiel alles im Keller.

### Tags

<img src="bilder/18-tags.png" width="260" alt="Tags verwalten">

Unter **Tags** siehst du alle Stichwörter mit der Anzahl der Gegenstände. **Umbenennen** auf den Namen
eines anderen Tags führt beide zusammen, praktisch bei Tippfehlern wie *#Werkzeug* und *#Werkzeuge*.
**✕** entfernt den Tag von allen Gegenständen, die Gegenstände selbst bleiben.

### NFC-Tags

NFC-Aufkleber (zum Beispiel NTAG213/215) an Kisten oder Schränken: Handy dranhalten, und der Inhalt
erscheint als Benachrichtigung. Ein Tipp darauf öffnet den Ort in der App. Voraussetzung ist die
Home-Assistant-Integration, siehe [Abschnitt 5](#5-home-assistant-sprache-benachrichtigungen-einkaufsliste).

1. Ort oder Gegenstand öffnen → **📶 NFC-Tag** → **Kopieren**.
2. **Home-Assistant-App** am Handy: *Einstellungen → Tags → Tag hinzufügen*. Einen Namen vergeben, bei
   **Tag-ID** die kopierte ID einfügen und **Erstellen** tippen.
3. Den neuen Tag öffnen → **Tag schreiben** → Handy an den Aufkleber halten.

<img src="bilder/15-nfc.png" width="260" alt="NFC-Tag einrichten">

### Mehrere Personen

Alle Benutzer von Home Assistant können Lager nutzen, auch ohne Admin-Rechte. Alle sehen dasselbe
Lager und dürfen alles anlegen, ändern und löschen. Wer was geändert hat, steht im Verlauf des
Gegenstands.

---

## 5. Home Assistant: Sprache, Benachrichtigungen, Einkaufsliste

Die App bringt eine Home-Assistant-Integration mit. Einmal eingerichtet, bekommst du:

- **Fragen per Sprache oder Text an Assist:** *„Wo ist der Akkuschrauber?“*, *„Wo sind die Batterien?“*,
  *„Haben wir noch Glühbirnen?“*
- **Einkaufsliste:** Dinge unter Mindestbestand landen automatisch auf einer Liste in Home Assistant.
- **Benachrichtigungen:** bei Verleih nach X Tagen, bei bald ablaufender Garantie und bei deinen
  eigenen Erinnerungen, täglich um 10 Uhr
- **NFC-Tags:** Kiste scannen, und der Inhalt kommt als Benachrichtigung.
- **Sensoren** für Dashboards: Anzahl Gegenstände, Verliehen, Nachkaufen, Garantie läuft ab, fällige
  Erinnerungen

Die Einrichtung in Kurzform (Details in der [App-Dokumentation](../lager/DOCS.md)):

1. Nach Installation oder Update der App **Home Assistant neu starten**.
2. **Einstellungen → Geräte & Dienste → Integration hinzufügen → „Lager“** und bestätigen.
3. Unter **Lager → Konfigurieren** die Einkaufsliste, die Erinnerungen und das Handy für
   Benachrichtigungen wählen.
4. Für Assist: **Einstellungen → Automationen & Szenen → Blueprints → „Lager – Wo ist …?“ →
   Automation erstellen → Speichern**.

---

## 6. Fragen und Probleme

**„Lager“ fehlt bei jemandem in der Seitenleiste.**
Im eigenen Profil von Home Assistant unter *Seitenleiste ändern* einblenden. Nach dem ersten
Installieren hilft manchmal ein Neustart von Home Assistant.

**Die Kamera startet nicht.**
Im Scan-Fenster **📷 Foto aufnehmen** nutzen, oder in den Handy-Einstellungen der Home-Assistant-App
die Kamera erlauben.

**Die Etiketten sitzen nicht genau auf dem Bogen.**
Beim Drucken „Tatsächliche Größe / 100 %“ wählen. Passt es dann immer noch nicht: unter
*Etikettenbogen* **Eigene Maße…** wählen und Ränder und Abstände in Millimetern anpassen.
Mit **Rahmen drucken** auf Normalpapier testen.

**Nach einem Update sieht die App noch aus wie vorher.**
Die Seite einmal neu laden. Am Mac in Safari erzwingt **Wahltaste + Befehl + R** ein Neuladen ohne
Zwischenspeicher.

**Ich habe aus Versehen etwas gelöscht.**
Ein gelöschter Gegenstand ist weg, deshalb fragt die App vorher nach. Für Dinge, die du nur nicht mehr
hast, ist **Archivieren** die bessere Wahl, das lässt sich rückgängig machen. Wiederherstellen lässt er
sich nur aus einem Home-Assistant-Backup oder einem eigenen Export. Regelmäßige Backups lohnen sich.

**Wie viel Platz brauchen die Fotos?**
Fotos werden beim Hochladen auf höchstens 1600 Pixel verkleinert, das sind etwa 150–300 KB pro Foto.
1000 Fotos brauchen also etwa 200–300 MB.

**Gehen meine Daten ins Internet?**
Nein. Lager speichert alles lokal in Home Assistant und stellt selbst keine Verbindungen ins
Internet her. Zugriff gibt es nur über die Anmeldung von Home Assistant.

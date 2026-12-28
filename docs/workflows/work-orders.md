# Arbeitsaufträge für Abteilungen und Routinen

Eine Abteilung verantwortet wiederkehrende Arbeit. Ihre Routinen haben eine
Kennung und Version, typisierte Eingänge und Ausgänge, Voraussetzungen, eine
zuständige Rolle und einen Abschlussbeleg. Ein Workflow verbindet referenzierte
Routineversionen über ihre Ein- und Ausgänge. Ein Arbeitsauftrag bindet eine
Routine oder einen Workflow an konkrete Eingaben und erhält eine eigene Kennung.

## Zentrifugieren und Probentransport

Der [Routinenkatalog für die Auftragsplanung](../../model/lab-routine-catalog.json)
beginnt mit **Zentrifugieren** und **Probentransport**. Ein Workflow kann
beispielsweise die Anlieferung, das Zentrifugieren und den Weitertransport
verbinden. Die Freigabe und Annahme eines Trägers sind Synchronisationsschritte
im Probentransport mit jeweils eigener Bestätigung.

| Routine | Angaben beim Anlegen | Schritte in der Auftragsansicht |
|---|---|---|
| Zentrifugieren | Ausgewählte Proben, RCF, Schleuderzeit, gewünschte Rampen, Kammertemperatur, Zwischenablage und Regel für Überkapazität | Chargeneinteilung, Temperatur- und Massenprüfung, Rotorbalance, Beladung, Freigaben, Schleudern und Bremsen, Stillstand und Rückgabe |
| Probentransport | Rack oder Einzelprobe im eigenen Träger, Probenidentitäten, Quelle, Ziel, Temperatur während der Fahrt und optionale Zwischenablage | Randbedingungen prüfen, Freigabe, Fahrt, Abgabe, Annahme und Belegabgleich |

Beim Anlegen ist die Vorschau auf Aufteilung, übernommene Parameter und
offene Voraussetzungen beschränkt. Die Auftragsinspektion soll jeden Schritt
der jeweiligen Charge mit Status, bestätigender Rolle und Beleg anzeigen.

Die CF01-Planung übernimmt die Kapazität aus der Rotorquelle und die
Vollbeladungsregel aus dem aktuellen Chargenmock. Bei Aufteilung bleiben
Probenidentitäten und ursprüngliche Rackplätze erhalten. Eine Restcharge,
die die Vollbeladungsregel des Mocks verletzt, wartet auf einen geeigneten
Beladungsplan. Gefäßmassen, Auswuchtung und Verriegelung werden vor dem
Schleudern geprüft. Eine ausdrücklich angeforderte Rampe bleibt offen, bis
der Stationsvertrag sie unterstützt.

`temperature: null` lässt den Bereich ungebunden. Ein angeforderter Bereich
in °C braucht zur Ausführung einen geeigneten Träger und dem Auftrag
zuordenbare Temperaturbelege. Der Einzelprobenplan hält den ursprünglichen
Rackplatz und den eigenen Träger getrennt fest.

### Kammertemperatur und Zwischenablage

Die Parameter für die Zwischenablage und die CF01-Kammertemperatur sind ab
Routineversion 2 verfügbar.

Bei `Centrifuge` beschreibt `temperature` den angeforderten Bereich der
Zentrifugenkammer. Der CF01-Simulator hat dafür noch keinen Stellbefehl und
keinen Temperaturbeleg. `staging.sample_temperature` beschreibt separat
die Anforderung an die Proben während der Wartezeit. `staging.max_wait_s`
ist die zulässige Dauer dieser Zwischenablage. Eisbad und Umgebung sind
Bereitstellungsmethoden. Die Probe braucht für eine gebundene Temperatur
einen ihr zuordenbaren Messbeleg. Raumtemperatur in der Kammer allein
entscheidet nicht darüber, wie lange eine Probe davor warten darf.

| Zwischenablage | Voraussetzung für die Fahrzeugfreigabe |
|---|---|
| `hold_on_vehicle` mit `ice_bath` oder `ambient` | Das Fahrzeug bleibt belegt, solange der Träger an Bord ist. Für das Abholen zur Zentrifuge wird die Übergabe separat bestätigt. |
| `set_down` mit `ice_bath` oder `ambient` | Der benannte Ablageplatz bestätigt Auflage, Identität und Gewahrsam des ganzen Trägers. Danach muss die leere Fahrzeugaufnahme bestätigt werden. |

Ein Eisbad an einem freien, dafür eingerichteten Ablageplatz kann die
Zwischenablage vom Fahrzeug entkoppeln. Ein späteres Abholen bezieht sich
auf den bestätigten Ablageort. Der Planer gibt die Voraussetzungen aus.
Temperaturmessungen, Reservierungen und Fahrzeugfreigaben entstehen erst
im zugehörigen Ablauf mit den jeweiligen Belegen.

Für `staging` werden `policy`, `method`, `endpoint_id`,
`sample_temperature` und `max_wait_s` angegeben. Bei
`hold_on_vehicle` ist `endpoint_id` leer (`null`). Bei `set_down`
ist eine geeignete Platzkennung erforderlich. Ein unbekannter Bereich
oder unbekannter Zeitgrenzwert wird mit `null` erfasst.

Der Planer erwartet eine JSON-Datei mit `routine_id`, `routine_version` und
`parameters`. Die Ausgabe führt die Arbeitsschritte mit dem Status `pending`.
Bei ausgelassenen oder mit `null` erfassten Rampen gilt das im Stationsvertrag
definierte Modellverhalten.

Jede Probe wird mit `sample_id`, `vessel_id`, `rack_id` und `slot_id`
ausgewählt. Für die Zentrifuge stehen `sequential_batches` und
`single_load_required` zur Wahl. Beim Probentransport stehen `rack` und
`single_sample` zur Wahl. Ein gebundener Temperaturbereich enthält
`min_deg_c` und `max_deg_c`.

```bash
python3 scripts/plan_lab_routine.py catalog
python3 scripts/plan_lab_routine.py plan auftrag.json
```

Diese Planungsquelle ist lokal verfügbar. Die nachfolgenden Monitor- und
Journalbeschreibungen beziehen sich auf den bisherigen ausführbaren
Rack-Übergabepiloten.

## Teilnehmer und erster Ablauf

| Teilnehmer | Zuordnung | Zuständigkeit im synthetischen Pilot |
|---|---|---|
| IEGT | BMFZ, 3. OG | Testrack am Quellplatz `LabA.S1` freigeben |
| „andere“ | Vorläufige Sammelzuordnung | Testrack am Zielplatz `LabB.S1` annehmen |
| Logistik | Gemeinsamer simulierter Dienst | Auftragsjournal führen, Ziel und Kurier sichern und Transport beauftragen |

Das IEGT ist die erste benannte Abteilung. Die Arbeitszuordnung im Pilot ist
ein Testfall. Die konkret abzubildenden Betriebsroutinen, freigabeberechtigten
Personen und realen Übergabeorte werden beim Anschluss einer Abteilung benannt.

Abteilungskennung, Standort und synthetische Übergabepunkte liegen in getrennten
Feldern im [Pilotprofil](../../model/work-order-pilot.json). Weitere Abteilungen
können mit eigener Kennung, Standortangabe und Rollen ergänzt werden. Für ihre
Teilnahme bindet ein Profil die passende Routineversion an die Abteilung und
referenziert deren registrierte Übergabepunkte im Transportprofil. Auch
Standorte außerhalb des BMFZ sind darstellbar. Der lokale Pilot führt pro Profil
die drei unten beschriebenen Schritte aus.

| Schritt in `RackHandover/1` | Voraussetzung | Ausgabe |
|---|---|---|
| `ReleaseRack/1` | Rack am gebundenen Quellplatz, Freigabe durch die Quelle | Gebundene Rackfreigabe mit Inhaltsmanifest |
| `TransferRack/1` | Freigabe, reservierter Zielplatz und zugewiesener Kurier | Transportbeleg aus den Rollenquittungen oder dem dokumentierten Abgleich |
| `AcceptRack/1` | Bestätigte Zielbelegung und passender Transportbeleg | Fachliche Annahme durch die Zielstelle |

`ReleaseRack/1` kann im Pilot auch als eigener Arbeitsauftrag ausgeführt werden.
Der Ablauf für Transfers nutzt die vorhandene [T1-Transportwarteschlange](../async-lab-transport.md)
im selben SQLite-Journal. Die Rollen für Abholung und Ablieferung quittieren
getrennt. Eine wiederholte identische Anfrage liefert ihre gespeicherte
Quittung. Ein belegter Zielplatz sperrt die Freigabe des Transferauftrags.

## Lokal ausführen

```bash
python3 scripts/run_work_orders.py --store exports/work-orders/normal.sqlite3 demo
python3 scripts/run_work_orders.py --store exports/work-orders/recovery.sqlite3 demo --missing-receipt
```

Für jeden Demolauf einen neuen Store-Pfad angeben, weil die Fixture dieselben
Rack- und Materialkennungen verwendet. Die JSON-Ausgabe enthält die
Journalwurzel `run_id`. `status <run_id>` und `report <run_id>` lesen
den Zustand mit derselben `--store`-Angabe.

`create --profile <pfad>` legt einen Lauf mit einem eigenen Pilotprofil an.
`session <run_id> --resume --principal <owner> --request-id <kennung>`
verarbeitet lokale JSONL-Nachrichten mit `operation`, `principal`, `request_id`
und `args`. Die freigebende Quelle, der Kurier und die empfangende Stelle
verwenden dabei die Rollenkennungen aus dem referenzierten Transportprofil.

Im Störfall fehlt beim Wiederöffnen die Empfangsquittung nach der
synthetischen Kurierabgabe. Der Auftrag bleibt mit gesicherten Ressourcen im
Abgleich. Die auftragsführende Rolle dokumentiert den belegten Ort und das
vollständige Manifest. Erst die anschließende fachliche Bestätigung der
Zielstelle schließt den Auftrag als `completed_after_reconciliation` ab.
Der ursprüngliche Dispatch bleibt der einzige Transferaufruf.

Dieser Pilot verwendet lokale synthetische Rollen und einen Transportmock mit
null Fahrzeit. Die [externe Anbindung](../../ROADMAP.md#externe-anbindung-für-arbeitsaufträge)
ist in der Projekt-Roadmap vorgemerkt.

## Monitorwand im Gebäuderundgang

Die IEGT-Monitore hängen an der Flurseite von `W057` in `OG3/C3_019`
gegenüber Labor 3.003. Der Blickpunkt **IEGT · Monitorwand** zeigt
**Laufende Aufträge**, **Neuer Auftrag** und **Routinen**. Klick oder
Leertaste öffnet den angewählten Monitor. Die Übersicht aktualisiert sich
an der Wand und bei geöffnetem Monitor. Der Erfassungsmonitor legt einen
synthetischen Auftrag für ein ausgewähltes Testrack an. Freigabe und
Transport bleiben die nachfolgenden Routinen.

Im [lokalen Rundgang mit Labor 3.003](../building-walkthrough.md#transportauftrag-in-labor-3003)
ist zusätzlich **Labor 3.003 · TR01 und CF01** wählbar. Der Auftrag verwendet
die beiden Gefäße der simulierten TR01-Kassette und benötigt kein Testrack.
Anlegen, Start, bestätigte Schritte und Abbruch erhalten im selben
SQLite-Journal eine eigene Ereignisfolge. Jeweils ein Laborauftrag kann
offen sein. Die Testrack-Bilanz und die Vollbeladungsregel der allgemeinen
CF01-Planung bleiben unverändert.

Die [Wandzuordnung](../../model/department-monitor-walls.json) bindet
jede teilnehmende Abteilung an eine Wandfläche im Gebäudemodell. Eine
weitere Abteilung benötigt dafür ihre bestätigte Standortzuordnung,
eine Wandkennung und die Flurseite beziehungsweise den angrenzenden Raum.
Für „andere“ ist die Zuordnung offen. Für weitere Standorte kann ein
eigenes Wandprofil mit der zugehörigen Gebäudegeometrie verwendet werden.
Der Export prüft die Lage im Grundriss, den Raum vor den Monitoren und die
Auflagefläche im vorhandenen Gebäudemesh. Die Monitore sind eine Ergänzung
der Browserdarstellung.

Die lokale Vorschau wird auf einem geprüften Rundgangsexport aufgebaut.
Für die Live-Bedienung startet der Monitorserver einen synthetischen Lauf
in einem frischen Journal. Er gibt seine lokale Browseradresse aus.

```bash
python3 scripts/build_department_monitor_wall_preview.py \
  --base-html /pfad/zum/geprüften/rundgang/index.html \
  --output-dir exports/department-monitor-walls/preview
python3 scripts/serve_department_monitor_walls.py \
  --html exports/department-monitor-walls/preview/index.html \
  --store exports/department-monitor-walls/orders.sqlite3 \
  --run-id SYN.IEGT.Monitorwand --create --port 0
```

Ein bestehender Lauf kann mit `--read-only` beobachtet werden. `--resume`
übernimmt die Schreibsitzung ausdrücklich und löst bei unterbrochenen
Transporten den vorgesehenen Abgleich aus. Auftragserfassung und Zugriff
auf das Journal bleiben auf den Rechner mit dem Monitorserver beschränkt.
Beim direkten Öffnen der HTML-Datei sind Wand und Routinebeschreibungen
als Vorschau sichtbar.

Für die gemeinsame Ansicht dient die unten erzeugte
[Stationsvorschau](#stationsbelegung-am-arbeitsplatz)
`exports/station-monitors/cf01/index.html` als `--base-html` beim Export der
Abteilungsmonitorwände.

### Öffentliche Browser-Demos

Im [Gebäuderundgang](https://smoe.github.io/DIYLabBot/) und in der
[BF01-Demo](https://smoe.github.io/DIYLabBot/bf01/) lädt die Monitorwand
bei Bedarf denselben Routinenkatalog, Auftragskern und dasselbe
SQLite-Journal in einen Browser-Worker. Ein Auftrag für `RackHandover/1`
wird unter **Neuer Auftrag** angelegt. Unter **Laufende Aufträge** lassen
sich Freigabe, synthetischer Transport und Annahme ausführen und einzeln
verfolgen. Der Auftragsstand bleibt beim Neuladen und beim Wechsel
zwischen beiden Rundgängen im selben Tab erhalten.

Der Transport des Testracks verwendet das Pilot-Mock. Die BF01-Fahrzeuge
fahren ihre eigene Live-Simulation mit deren Fahr- und Kollisionsregeln.
Die öffentliche Sitzung verwendet Testracks und schließt mit dem Browser-Tab.

## Stationsbelegung am Arbeitsplatz

Der erste [Stationsbildschirm](../../model/station-monitors.json) hängt im
Labor 3.003 neben CF01. Die Stationsübersicht zeigt den belegenden Auftrag,
den aktuellen Arbeitsschritt, die verbleibende Belegungszeit in Modellzeit
und die nächste geplante Nutzung. Die Belegung umfasst die Übergaben und
die Schleuderphase bis zur Freigabe des Arbeitsplatzes.

Die [Planungsdemo](../../model/station-monitor-dna-order.json) führt einen
Auftrag für eine DNA-Extraktion. Alle vier
Zentrifugierschritte haben eigene Schrittkennungen unter derselben
Auftragskennung. Dazwischen liegt jeweils ein Pipettierschritt ohne
CF01-Reservierung. Der erste Zentrifugierschritt folgt der Modellzeit des
prüfsummengebundenen CF01-Demoexports. Die drei späteren CF01-Buchungen sind
Prognosen. Der Testplan nutzt dafür als Platzhalter dieselbe
Stationsbelegungsdauer und dazwischen ein Fenster von jeweils einer halben
Stationsbelegungsdauer. Für Pipettieren und reale Buchungen liegen keine
Zeitvorgaben zugrunde. Wenn das Ende des Demozyklus keine Freigabe belegt,
bleiben die Folgeschritte ohne Termin.

Ein Klick auf den Bildschirm öffnet die Auftragsfolge und das operative
Gantt-Diagramm mit **Rotor CF01** und **Greifarm ArmC**. Die Armzeile zeigt die
geprüften Übergabefenster des abgespielten Zyklus. Sie dient der Beobachtung
der Übergaben innerhalb der Stationsbelegung.

```bash
python3 scripts/build_station_monitor_preview.py \
  --base-html /pfad/zur/geprüften/cf01-vorschau/index.html \
  --output-dir exports/station-monitors/cf01
```

Im Labor 3.003 öffnet ein Klick auf den Bildschirm oberhalb von CF01 die
Belegungsdetails. In Reichweite lässt sich der Bildschirm auch anvisieren und
mit der Leertaste öffnen. Der Stationskatalog enthält außerdem die Ressourcen
für die Analytik und beide Pipettierplätze.
Die Bildschirmpositionen für die Analytik sind offen. Die Belegungsansicht
ist lesend und benötigt für tatsächliche Aufträge eine gebundene Termin- und
Statusquelle.

### Pipettieren an zwei Stationen

In der optionalen Aufstellungsvorschau für **Pipettieren** bindet die
[Aufstellungsquelle](../../model/furnishings/lab3003-pipetting-workstations.json)
in Labor 3.003 zwei getrennte Arbeitsplätze an vorhandene Werkbänke.
Ohne `--ps01-mesh` bleiben die Positionen beider Plätze im Rundgang offen.

- **PS01** steht mit beiden Armen auf der rechten Wandbank. Die
  1200 × 800 mm große Referenzplatte ragt 105 mm zur Gangseite über.
  Beide Armfüße liegen innerhalb der vorhandenen Arbeitsfläche. Der Bildschirm
  hängt über der Bank. Der gangseitige LT01-Aufnahmepunkt an PS01 und die
  blau markierte Parkposition auf der rechten Gangmitte bilden die Übergabe.
- **Manueller Pipettierplatz** liegt am türseitigen Ende der linken
  Mittelbank. Dort stehen Arbeitsmatte, separater Rackplatz und ein Bildschirm
  auf einem Tischständer. Die orange Markierung liegt auf der linken Gangmitte.

Der lokale Nachweis umfasst die geparkte PS01-Geometrie, die Sichtlinien
und Montageflächen beider Bildschirme, die beiden durchgehenden geraden
Zufahrten samt Bodenauflage und die bestehende BF01-Verbindung. Die
Bench-Bereiche werden für die geometrische Prüfung als belegt behandelt.
Armfahrt, Rackübergabe, Flottenbuchung und reale Montagefreigabe sind offen.

```bash
python3 scripts/build_pipetting_station.py --backend freecad
PYTHONPATH=/pfad/zur/FreeCAD-Bibliothek /pfad/zum/FreeCAD-Python \
  scripts/export_ps01_walkthrough_freecad.py \
  --build-report /pfad/zum/PS01-Bericht/build-report.json \
  --out exports/lab3003-ps01-mesh.json
python3 scripts/build_station_monitor_preview.py \
  --base-html /pfad/zur/geprüften/cf01-vorschau/index.html \
  --ps01-mesh exports/lab3003-ps01-mesh.json \
  --output-dir exports/station-monitors/lab3003-pipetting
```

In der Aufstellungsvorschau öffnet Klick oder Leertaste am jeweiligen
Bildschirm dessen Belegung. Die Stationsübersicht nennt beide Arbeitsplätze.
Der Bericht `preview-report.json` bindet das PS01-Mesh und führt die Park- und
Rackpositionen im Modellbezug samt Abstandsnachweis auf.

Die drei Pipettierschritte der Planungsdemo führen dieselbe Auftragskennung
weiter. Eine Stationszuordnung wird im jeweiligen Schritt über `station_id`
erfasst. Zugeordnete Schritte erscheinen unter der gewählten Station in der
Übersicht, mit offenem Termin bis zur Zeitplanung. In der Demo ist die Wahl
für alle drei Schritte offen. Sobald die Übergaben angebunden sind, soll der
Stationsbildschirm erwartete, laufende und abholbereite Proben zeigen. Zur
Abholung gehören der bestätigte Abschluss und die Freigabe des Racks am
Übergabeplatz.

### Zentrale Stationsübersicht

Auf jeder eingebundenen Abteilungsmonitorwand öffnet **Laufende Aufträge**
→ **Stationsbelegung** die gemeinsame Übersicht aller erfassten Stationen.
Der Adresszusatz `#stationsbelegung` öffnet dieselbe Ansicht direkt. Von
einer Station aus führt **Details** zur Arbeitsfolge und zum Gantt-Diagramm
am Arbeitsplatz.

Der öffentliche Gebäuderundgang zeigt den geprüften CF01-Demoablauf als
Planungsansicht. Im BF01-Rundgang folgt die Stationsbelegung der Modellzeit
des dort eingebundenen CF01-Zyklus. Der Pages-Export mit
`build_department_monitor_wall_pages.py --station-occupancy` ergänzt die
Stationsanzeigen auf einem bestehenden Stand mit Abteilungsmonitorwänden.

Stationsübersicht und Stationsbildschirm lesen denselben Modellstand im
aktuellen Browser-Tab. Die Übersicht startet dabei weder einen Zyklus
noch einen Auftrag. Ein neuer Tab lädt eine eigene Demositzung. Bei den
vorgesehenen Stationen für die Analytik und beide Pipettierplätze ist der
Belegungsstatus noch unbekannt.

Für eine Anwendung am Forschungsdesktop ist ein gemeinsamer, lesender
Dienst der nächste Anschluss. Er liefert je Station Auftrags- und
Schrittkennung, Belegung, erwartete Freigabe und Folgefenster aus
derselben Quelle. Der Dienst muss bestätigte Freigaben, Prognosen und
fehlende oder veraltete Statusdaten unterscheiden. Die lokale Vorschau
liest weiterhin direkt aus der Modelluhr.

## Menschlich bediente Stationen

Der [Stationspilot](../../model/human-work-stations.json) ergänzt
`HumanStationHandover/1` um einen Zwischenhalt im selben Auftrag. Der
synthetische Transport stellt das gebundene Rack an einem reservierten
Übergabeplatz ab. Die Person bestätigt am Stationsmonitor die Annahme,
den Arbeitsbeginn und den Abschluss. Die Abschlussquittung gibt dasselbe
Rack mit unverändertem Inhaltsmanifest zur Abholung frei. Abholung,
Weitertransport und Annahme am endgültigen Ziel verwenden die bestehenden
T1-Rollenquittungen. Bei einem unterbrochenen Transport zeigt das Journal
den Abgleich an und hält die Zuordnung zum Rack.

Bestätigt die auftragsführende Rolle nach einem Abbruch die ausgebliebene
Abholung mit `not_performed`, Stationsplatz und vollständigem Manifest,
endet der Auftrag als `cancelled_reconciled`. Der Stationsmonitor führt
das Rack unter **Auftrag beendet · Rack bleibt an der Station**. Der Platz
bleibt belegt. Der Pilot kann aus diesem Zustand keine neue Abholung
anfordern und bietet den Stationsplatz keinem Folgeauftrag als Quelle an.

Die TapeStation in Labor 3.003 nimmt im Pilot Probentracks entgegen. Ihr
Monitor befindet sich im Labor an `W070`. Die Anlieferung in EG Raum 4
nimmt synthetisches Verbrauchsmaterial in einem geschlossenen Reagenzgebinde
entgegen. Dort hängt der Monitor an `EW031`. Der Vorschau-Export prüft
Auflage und Freiraum beider Monitorhüllen am vorhandenen Gebäudemesh.

**Neuer Auftrag** bietet beim vollständigen Workflow eine zum Testrack
passende menschliche Station an. **Laufende Aufträge** zeigt den Zustell-
und Abholschritt. An beiden Arbeitsstationen zeigen die Monitore die
Material- und Rackkennungen getrennt nach **In Bearbeitung**,
**Wartet auf Bearbeitung** und **Wartet auf Abholung**. Erwarteter Zulauf,
offene Annahmen und freie Übergabeplätze sind ebenfalls sichtbar. Der Klick
auf den Monitor öffnet die vollständige Liste und die Stationsaktionen.

Der lokale Monitorserver liefert dieselbe Stationsansicht unter
`/__human_stations/TS01` und `/__human_stations/DeliveryEG04`.
Die Liste `pickup_requests` enthält freigegebene Rackkennung, Auftragskennung,
Quellplatz, Zielplatz und Manifestprüfsumme für den Transport. Ein
Transport kann den nächsten Auftrag an diesen Angaben auswählen und der
Transportkern prüft die Freigabe und Platzbelegung bei der Vergabe erneut.
Der Rundgang führt Zustellung und Abholung über den synthetischen T1-Adapter
aus. Die BF01-Darstellung nutzt ihre separat geprüften Fahrwege.

Der Vorschau-Export und der Build der Browser-Demos aktivieren den
Stationspiloten mit `--profile model/human-work-stations.json`.
Beim Start mit `--create` erkennt der lokale Monitorserver das Profil
anhand des Vorschauberichts. Ohne Profilangabe gilt beim Export weiterhin
der bisherige Übergabepilot.

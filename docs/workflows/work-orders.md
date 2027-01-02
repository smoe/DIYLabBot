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
| IEGT | BMFZ, 3. OG | Testracks freigeben, Rückgaben annehmen und die unten beschriebenen Dienste beauftragen |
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

## IEGT-Aufträge

Am Monitor **Neuer Auftrag** eine Kennung vergeben, den Dienst auswählen und
die erforderlichen Angaben ergänzen. Unter **Laufende Aufträge** zeigt jeder
Dienst seine nächsten zulässigen Schritte. Alle Bestätigungen und Gerätebefunde
dieses Piloten sind synthetisch. Die Dienste sind im
[Pilotprofil](../../model/work-order-pilot.json) an die Abteilung gebunden.
Für alle sechs Dienste einschließlich der betreuten Station den Rundgang
mit `--profile model/human-work-stations.json` erstellen.

| Dienst | Eingabe | Abschlussbeleg |
|---|---|---|
| `TipBoxReplenishment/1` | Empfangsstation und Spitzengröße | Dieselbe volle Box hat den Lagerausgang, den TR01-Transport und die lokale Ablage auf einem freien Deckplatz durchlaufen. |
| `RackHandover/1` oder `ReturnRack/1` | Rack am Quellplatz, einfache Übergabe oder Hin- und Rückweg | Die Zielstelle bestätigt die Annahme. Bei Rücktransport bleibt der ursprüngliche Platz reserviert, bis die Quelle den Empfang des Racks mit seinem vollständigen Inhalt bestätigt. |
| `CentrifugeReturn/1` | Testrack mit zwei Probengefäßen | Die Zielstelle bestätigt den synthetischen Zyklus, Stillstand und Rückgabe in die ursprünglichen Plätze. Erst die bestätigte Rücknahme an der Quelle schließt den Auftrag. |
| `HumanStationHandover/1` | Kompatibles Rack und [betreuter Arbeitsplatz](#menschlich-bediente-stationen) im Stationsprofil | Die Station bestätigt Annahme, Bearbeitung und Freigabe zur Abholung. Die Zielstelle quittiert den zweiten Transport. |
| `MeasurementReport/1` | NanoDrop oder Qubit | Die Originaldatei aus den [Testdaten](../../model/iegt-report-fixtures.json) ist über Messkennungen den Proben zugeordnet. Standards bleiben getrennt. Die Freigabe erfolgt in einem eigenen Schritt. |
| `PreparePlate/1` | Belegungsplan `PS01.Matrix96` | Die aus den Transferdaten rekonstruierte Belegung aller 96 Wells und die gezählten Spitzen stimmen mit der Planung überein. Die Platte ist unter ihrer Kennung angenommen. |
| [`PreparePlate/2`](#platten-mit-spitzennachschub) | Derselbe Plan im Profil `iegt-tip-demand.json`, fest an PS01 gebunden | Der Verbrauch ist gebucht oder als ungeklärt vermerkt. Die Annahme setzt passenden Verbrauch und geprüfte Belegung voraus. |

Der Zweigefäßauftrag prüft einen Stationsbeleg auf Grundlage der
[Labor-3.003-Zuordnung](../../model/lab3003-cf01-cycle.shared.json).
Die allgemeine CF01-Chargenplanung und die gesonderte animierte Vorführung
behalten ihre eigenen Prüfgrenzen. Die Messberichte nutzen Testdateien.
`PreparePlate/1` wertet einen Plan aus und bucht keinen Verbrauch im
Nachschublager. Lokal kann `submitted_map` jedem Zielwell
genau ein anderes oder dasselbe Referenzwell zuordnen. Alle 96 Referenzen
müssen genau einmal vorkommen. Abweichungen sperren die Freigabe bis zum
ausdrücklichen Abgleich und bleiben im Prüfbericht sichtbar.

### Zwei Stationen und eine letzte Box

Im bisherigen Profil stellt die [PS01-Logistik](../ps01-logistics.md) in
`RF02` eine volle Box für 10 µl, zwei für 200 µl und eine für 1000 µl bereit. `PS01` und die
zusätzliche logische Empfangsstation `PS02` teilen sich diesen Vorrat in
einem Auftragsjournal. Für `PS02` ist kein weiterer CAD-Standort festgelegt.
Angebrochene Boxen und Bestände auf den Empfängerdecks bleiben außen vor.

1. Für beide Stationen je eine Box derselben Größe anfordern. Bei 200 µl
   zuvor eine der beiden Boxen vollständig ausliefern.
2. Der erste erfolgreich gespeicherte Auftrag reserviert die letzte Box.
   Der zweite wartet mit `stock_shortage`. Die Stationsnummer hat keinen Vorrang.
3. Vor dem ersten Versand kann man stornieren. Die älteste passende
   wartende Anforderung erhält die frei gewordene Box im selben Journalereignis.
4. Lagerausgang, Lieferung und Platzierung einzeln bestätigen. Erst die
   letzte Übergabe erhöht den nutzbaren Deckbestand. Ein weiterer Auftrag
   wartet bei erschöpftem Lager weiter.

Ein unterbrochener Versand erfordert einen Abgleich mit Ort und vollständigem
Manifest über `tip_reconcile`. Eine geklärte Unterbrechung wird als
`cancelled_reconciled` dokumentiert. Es gibt keine automatische Wiederholung.
Liegt die Box danach noch am Lagerausgang oder am Eingang der Station,
lässt sie sich mit **Übergabeplatz räumen und Box sperren** auf einen
freien lokalen Platz bringen. Sie bleibt für weitere Aufträge gesperrt.
Auch eine verspätete negative Übergabemeldung sperrt die Box und bleibt
zusammen mit den ursprünglichen Quittungen im Journal nachvollziehbar.

Der Konkurrenztest verwendet zwei SQLite-Verbindungen auf dieselbe
Journalwurzel. Browser-Tabs mit getrennten Sitzungskopien teilen keinen Bestand.

```bash
python3 -m unittest discover -s tests -p 'test_iegt_*.py' -v
```

### Platten mit Spitzennachschub

Für `PreparePlate/2` einen neuen Lauf mit dem [Nachschubprofil](../../model/iegt-tip-demand.json)
anlegen. Beim [Vorschau-Export](#monitorwand-im-gebäuderundgang) dafür
`--profile model/iegt-tip-demand.json` ergänzen. Der lokale Monitorserver
erkennt das Profil bei `--create` am Vorschaubericht. Bestehende Journale
werden nicht umgestellt. Alternativ lässt sich die erste Platte lokal anfordern.

```bash
store=exports/work-orders/platten.sqlite3
python3 scripts/run_work_orders.py --store "$store" create \
  --profile model/iegt-tip-demand.json --run-id IEGT.Platten
python3 scripts/run_work_orders.py --store "$store" session IEGT.Platten \
  --resume --principal SYN.Async.Owner --request-id Sitzung1 <<'JSONL'
{"operation":"admit","principal":"SYN.Async.Owner","request_id":"Start","args":{}}
{"operation":"request","principal":"SYN.Async.Owner","request_id":"Anfrage1","args":{"order_id":"Platte1","routine_id":"PreparePlate","map_id":"PS01.Matrix96"}}
JSONL
```

Unter `plate_demand.Platte1` nennt der Bericht die beiden automatischen
200-µl-Bestellungen. **Laufende Aufträge** zeigt je Größe Bedarf, freie
Spitzen, Fehlmenge und später den bestätigten Verbrauch. Die Zuordnung zu
Bestellungen und der Wartegrund ergeben sich aus dem aktuellen Journal.

1. Je Bestellung am angezeigten Fach **Box entnommen** (`supply`) bestätigen.
   Bis **Box abgelegt** (`place`) liegt der Gewahrsam bei der Person. Danach
   **Mit TR01 liefern** (`deliver`) und **Auf dem Deck platzieren** (`seat`).
   Diese vier synthetischen Aktionen verwenden in der CLI `advance_tip_mock`.
2. PS01 bearbeitet jeweils eine Platte in Auftragsreihenfolge. Am Plattenauftrag
   **Boxen geöffnet bestätigen** (`open_boxes`), **Platte starten** (`start_plate`)
   und **Verbrauch bestätigen** (`confirm_usage`). Die Plattenschritte verwenden
   `result_step` mit `order_id` und `step`.
3. **Belegung und Verbrauch prüfen** (`record_plate`), dann **Platte annehmen**
   (`receive_plate`) oder **Platte ablehnen** (`reject_plate`). Bei 237 statt
   240 Spitzen für 200 µl bleiben die 237 gebucht. Dann ist nur die Ablehnung
   möglich. Ein Storno (`cancel_plate`) ist nur vor dem Start zulässig.

**Wiederaufnahme.** Bei einer Unterbrechung zwischen Entnahme und Ablage
bleibt die Übergabe bis zum [Abgleich über `tip_reconcile`](#zwei-stationen-und-eine-letzte-box)
gesperrt. Nach einem Neustart mit offener Verbrauchsabsicht bleibt PS01
belegt. Die Ausgabe von `status IEGT.Platten` enthält unter
`plate_demand.Platte1.intended_tip_ids` die vorgesehenen Spitzen je
Träger. Diese Liste allein belegt keinen Verbrauch.

Die auftragsführende Rolle gleicht in einer neuen CLI-Sitzung mit
`result_step` und `step: reconcile_usage` ausdrücklich ab. In `args.evidence`
stehen drei Listen mit benutzten Spitzen-IDs (`used_tip_ids`), ausdrücklich
unbenutzten Spitzen-IDs (`unused_tip_ids`) und Trägerkennungen mit ungeklärtem
Verbrauch (`unknown_carriers`). Die [Bestandsregeln](../ps01-logistics.md#automatischer-nachschub-für-platten)
gelten auch bei Ablehnung und Wiederaufnahme.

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

Mit einem frischen Journal kann man eine Nachschubanforderung samt drei
synthetischen Übergaben über die Kommandozeile durchspielen. Für eine andere
Größe `tip_200_ul` oder `tip_1000_ul` angeben.

```bash
store=exports/work-orders/nachschub.sqlite3
python3 scripts/run_work_orders.py --store "$store" create --run-id IEGT.Box
python3 scripts/run_work_orders.py --store "$store" session IEGT.Box \
  --resume --principal SYN.Async.Owner --request-id Session <<'JSONL'
{"operation":"admit","principal":"SYN.Async.Owner","request_id":"Start","args":{}}
{"operation":"request","principal":"SYN.Async.Owner","request_id":"R1","args":{"order_id":"Box1","routine_id":"TipBoxReplenishment","station_id":"PS01","variant":"tip_10_ul"}}
{"operation":"advance_tip_mock","principal":"SYN.Async.Owner","request_id":"Stage","args":{"order_id":"Box1","step":"supply"}}
{"operation":"advance_tip_mock","principal":"SYN.Async.Owner","request_id":"Drive","args":{"order_id":"Box1","step":"deliver"}}
{"operation":"advance_tip_mock","principal":"SYN.Async.Owner","request_id":"Place","args":{"order_id":"Box1","step":"seat"}}
JSONL
```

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
an der Wand und bei geöffnetem Monitor. Der Erfassungsmonitor bietet die
[IEGT-Aufträge](#iegt-aufträge) mit den jeweils passenden Eingabefeldern an.

Im [lokalen Rundgang mit Labor 3.003](../building-walkthrough.md#transportauftrag-in-labor-3003)
verwendet **Labor 3.003 · TR01 und CF01** die beiden Gefäße der simulierten
TR01-Kassette. **[Labor 3.003 · L01-Flotte](../building-walkthrough.md#l01-flottenfahrt-in-labor-3003)**
startet drei unabhängige Transporte mit sechs Übergaben. Das
[Flottenprotokoll](../../model/lab3003-fleet.protocol.json) fasst die
synthetischen Belege für Beladung, Zielankunft und Entladung zusammen.
Die Zeitmarken ergeben sich jeweils aus dem letzten beteiligten Fahrzeug.
Sobald ein Transporter sein Ziel erreicht, kann seine Entladung bereits
vor der letzten Ankunft beginnen. Beide Aufträge kommen ohne Testrack aus.
Anlegen, Start, bestätigte Schritte und Abbruch erhalten im selben
SQLite-Journal eine eigene Ereignisfolge. Jeweils ein Laborauftrag kann
offen sein. Die Testrack-Bilanz und die Vollbeladungsregel der allgemeinen
CF01-Planung bleiben unverändert. Ein Neuladen bewahrt den Auftragsstand.
Einen unterbrochenen Lauf abbrechen und mit neuer Kennung anlegen.
Ältere Sitzungen mit der ursprünglichen Protokolldefinition behalten
ihren bisherigen Umfang. Für die Flotte eine neue Sitzung öffnen.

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

### Stationsinventar

An der IEGT-Monitorwand **Laufende Aufträge** öffnen. Das **Stationsinventar**
steht auch ohne offenen Auftrag über der Liste und lässt sich einklappen.
In der gemeinsamen Vorschau mit aufgestelltem PS01 führt der Knopf
**Stationsinventar · IEGT** am Bildschirm der Pipettierstation zur selben
Ansicht. Der Kamerastandort bleibt erhalten. Die Stationsbelegung verwendet
weiterhin ihre eigene Modellzeit.

Die Ansicht liest ein einziges synthetisches Journal. Sie löst weder
Reservierungen noch Bestellungen aus. In der Browser-Demo entsteht beim
ersten Öffnen das Sitzungsjournal. Bei einem Verbindungsfehler verschwinden
die alten Zahlen. Ältere Browserpakete ohne Inventardaten lassen den
Abschnitt aus.

Im [Nachschubprofil](#platten-mit-spitzennachschub) zeigt PS01 den
Bedarf aller noch nicht gestarteten Platten für 10, 200 und 1000 µl.
**Frei auf Deck** zählt jede ungebundene, planbare Spitze einmal.
Die Öffnung einer geschlossenen Box muss vor dem Start noch bestätigt
werden. **Gebunden** sind die für gestartete Platten vorgemerkten Spitzen
bis zur Klärung des Verbrauchs. Bei unbekanntem Verbrauch bleibt die
betroffene Box gesperrt und ihre nutzbare Restmenge unbekannt.

Ein Beispiel für 200-µl-Spitzen bei einer Platte mit `PS01.Matrix96` zeigt
den Unterschied zwischen Fehlmenge am Arbeitsplatz und weiteren Bestellungen.

| Letztes Ereignis | Bedarf in Stück | Frei auf Deck | Fehlen auf Deck | Offene Boxaufträge | Weitere Boxen |
|---|---:|---:|---:|---:|---:|
| Platte angelegt | 240 | 48 | 192 | 2 | 0 |
| Erste Box am Eingang | 240 | 48 | 192 | 2 | 0 |
| Erste Box auf PS01.S04 | 240 | 144 | 96 | 1 | 0 |
| Zweite Box am Eingang | 240 | 144 | 96 | 1 | 0 |
| Zweite Box auf PS01.S05 | 240 | 240 | 0 | 0 | 0 |

**Weitere laut Automatik** berücksichtigt alle offenen Boxaufträge, auch
solche, die auf Bestand warten. Die bestehende Automatik kann einen
gesperrten Auftrag oder eine laufende Räumung weiterhin anrechnen. Die
Anzeige kennzeichnet diese Fälle als **nicht gesichert**. Unter
**Bestand und Lieferaufträge** stehen die Kennungen und die zuletzt
bestätigten Orte. Das Fach, die Person, der Lagerausgang, der Transporter,
der Stationseingang und das Deck sind getrennte Stationen einer Lieferung.

**Widerspruch nach Abschluss · nicht gesichert · im Pilot nicht abgleichbar**
erscheint, wenn ein späterer Widerspruch einen bereits abgeschlossenen
Boxtransport sperrt. Die Box zählt weiterhin als nicht gesicherte Lieferung.
PS01 oder das Lager kann im betroffenen Journal gesperrt bleiben.
Der Pilot bietet für diesen Fall keine Freigabe.

PS01 und der logische Empfänger PS02 teilen sich eine Lagerreserve.
PS02 führt keinen Plattenbedarf. Im Basis- und Arbeitsplatzprofil gilt
das auch für PS01. Dort erscheint bis zur ersten Boxanforderung
**Noch nicht aufgenommen**. Die betreuten Arbeitsplätze TS01 und
DeliveryEG04 zeigen jeweils nur ihre eigenen Racks, Materialkennungen,
Plätze und erwarteten Übergaben. Die Mengen bleiben unbekannt.
Für reine Planungsstationen wie `TapeStation` gibt es keinen
Bestandsnachweis. Aus einem Gerätenamen entsteht keine Zuordnung zu TS01.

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

Im aktuellen Quellstand kann eine Demo-Sitzung auch nach einem Paketupdate
weiterverwendet werden. Maßgeblich sind die vollständig gebundenen Definitionen
des Auftragsjournals und des separaten Laborjournals, nicht der Hash des gesamten
Browserarchivs. Reine Anzeigeänderungen erzeugen deshalb keinen neuen Bestand.
Beide Journale und ihre Quellenbindungen werden beim Öffnen weiterhin geprüft.

Ältere, unter einem Archivhash gespeicherte Stände werden zunächst auf einer
temporären Kopie geprüft. Ein einzelner kompatibler Stand wird weiterverwendet;
bei mehreren unterschiedlichen kompatiblen Ständen ist eine ausdrückliche Auswahl
erforderlich. Die Stände werden weder zusammengeführt noch migriert. Der Browser
merkt nur den Verweis auf den gewählten Speicherplatz. Eine saubere Wiederaufnahme
schreibt auch dessen gespeicherte Bytes nicht neu.

Abweichende Definitionen sind nicht kompatibel. Ein neuer Quellenstand kann eine
eigene Demo-Sitzung erhalten; ältere Stände bleiben unverändert gespeichert.
Ein beschädigtes Journal oder ein ungültiger bereits zugeordneter Stand wird
nicht durch ein leeres Journal ersetzt. Die Vorprüfung führt weder Admission
noch Resume aus. Bei der tatsächlichen Wiederaufnahme gelten die bestehenden
Regeln für unterbrochene Transporte und ungeklärten Verbrauch weiter; eine
fehlende Durchführung oder Quittung wird nicht angenommen.

Diese Wiederverwendung ist eine Änderung am Quellstand. Eine bereits veröffentlichte
Pages-Momentaufnahme erhält sie erst durch einen gesonderten neuen Export und eine
ausdrücklich freigegebene Veröffentlichung.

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

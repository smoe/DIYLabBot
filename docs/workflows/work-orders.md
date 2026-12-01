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
| Zentrifugieren | Ausgewählte Proben mit Gefäßen und Ursprungsplätzen, RCF in ×g, Schleuderzeit, gewünschte Hochlauf- und Bremsrampe sowie Regel für Überkapazität | Chargeneinteilung, Masse und Rotorbalance, Beladung, Freigaben, Schleudern und Bremsen, Stillstand, Rückgabe und Abgleich |
| Probentransport | Rack oder Einzelprobe im eigenen Träger, Probenidentitäten, Quelle, Ziel und optional zulässiger Temperaturbereich | Inhalt und Randbedingungen prüfen, Freigabe, Fahrt, Abgabe, Annahme und Belegabgleich |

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

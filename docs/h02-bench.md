# Trockenversuch mit H02 und Greifer

Der erste vollständige Arbeitsauftrag ist das Umsetzen eines eindeutig gekennzeichneten, leeren und geschlossenen Gefäßes aus der Mitte von H02 nach `H02.OutputRack.Slot01`. Der Ausgangsplatz muss danach leer und das Gefäß unbeschädigt am bestätigten Ziel sein. Die übrigen Plätze bleiben unverändert. Als Vergleich dient derselbe Auftrag von Hand.

Der Aufbau ist noch offen. [Die Software](../scripts/h02_bench.py) protokolliert externe Beobachtungen und wertet Bilddateien aus. Sie sendet keine Gerätebefehle. Die [synthetische Armfahrt](h02-rack-transfer.md) verwendet eigene simulierte Griff- und Auflagebestätigungen. Ein Versuch am Prüfstand ändert diese Simulation nicht.

## 1. Messplätze einrichten

Vom Projektstamm aus für beide Formen eine Draufsicht, einen Aufbau- und einen Ergebnisbogen erzeugen. Das Programm legt ausschließlich neue Dateien an.

```sh
python3 scripts/h02_bench.py template V15 exports/h02-bench/v15.json
python3 scripts/h02_bench.py template V20 exports/h02-bench/v20.json
```

Die SVG-Datei auf A4 ohne Seitenanpassung drucken und die Kontrollstrecke von 50 mm messen. A bezeichnet den mittleren Halter, B das freie Ziel und C eine feststehende Kontrastmarke. Halter und Rack auf einer gemeinsamen Bezugsebene ausrichten. Acht Nachbarplätze um A und elf andere Rackplätze mit leeren, geschlossenen Übungskörpern besetzen. Deckelgeometrie und zulässige Kräfte sind vor einem physischen Versuch am konkreten Aufbau zu klären. Der modellierte Freiraum am oberen Ende ersetzt keine vermessene Kappe.

Den JSON-Abschnitt `plan` unverändert lassen. Er bindet die [Transferszene](../model/h02-rack-transfer.scene.json), deren Armrevision, den Zielplatz und die Auswertesoftware. Bei geändertem Modell neue Bögen erzeugen. Alte Daten mit dem zugehörigen Quellstand aufbewahren.

| Felder unter `setup` | Eintrag |
| --- | --- |
| `evidence`, `mode` | `operator_recorded` für eigene Ablesungen oder `synthetic` für Softwaretests. `manual` für den Handvergleich oder `gripper_fixture` für den Greiferprüfstand. |
| `operator`, `fixture_id`, `camera_id` | Verantwortliche Person, Aufbau und feststehende Prüfkamera |
| `vessel_id`, `empty_and_closed` | Am Körper gelesene eindeutige Kennung und ausdrücklich bestätigter Zustand mit `true` |
| `holder_neighbors`, `rack_neighbors` | Tatsächlich gezählte Nachbarn an A und B |
| `measurement_reference` | Verweis auf Messmittel, Kalibrierung, Messunsicherheit, Beleuchtung und Originalaufzeichnungen |
| `tube_diameter_mm`, `guide_diameter_mm` | Größter Außendurchmesser im geführten Bereich und kleinster Innendurchmesser der Führung in mm |
| `offset_x_mm`, `offset_y_mm` | Gemessener Versatz der Gefäßachse zur Führung an der engsten Stelle in mm |
| `at_holder`, `at_rack` | Pfade der beiden Referenzbilder, relativ zum Aufbaubogen |

Vom halben Durchmesserunterschied zieht das Programm die Länge des Versatzvektors ab. Bei Kontakt oder negativer Restluft blockiert der Start. Ein positiver Rechenwert sagt allein nichts über Verkanten, Messunsicherheit oder die Freiheit des gesamten Wegs aus.

## 2. Belegung optisch prüfen

Eine separate, fest montierte Prüfkamera muss A, B und C im selben Bild sehen. Die am Arm mitfahrenden Kameras haben dafür keinen festen Bildbezug. Position, Beleuchtung, Belichtung und Fokus konstant halten. Für `at_holder` ist A belegt und B frei. Für `at_rack` ist A frei und B belegt. C bleibt in beiden Bildern unverändert. Die Referenzen bei verändertem Aufbau erneuern.

Im Abschnitt `optics` je einen eigenen Bildausschnitt für `holder`, `rack` und `control` als `[x, y, Breite, Höhe]` in ganzen Pixeln festlegen. Ursprung ist links oben im aufrecht gedrehten Bild. Binäres 8-Bit-PGM mit einfachem P5-Kopf ohne Kommentare funktioniert mit Python allein. Für einzelne deckende PNG- und JPEG-Bilder wird zusätzlich Pillow benötigt.

`max_rms_gray` aus unabhängigen Wiederholungsaufnahmen beider Zustände ableiten. Die [Bildauswertung](../scripts/h02_optics.py) berechnet für jeden Ausschnitt die Wurzel des mittleren quadrierten Grauwertunterschieds zu beiden Referenzen. Der Abstand der beiden Belegungsbilder muss bei A und B jeweils größer als das Doppelte der Grenze sein. C muss zu beiden Referenzen passen. Bei unklarer Trennung Kamera oder Beleuchtung verbessern. Mit verdeckter Marke, beiden belegten Plätzen und fehlendem Gefäß getrennt prüfen, ob der Abschluss blockiert wird. Die gewählte Grenze mit den Kalibrierdaten dokumentieren.

Die Auswertung erkennt nur die Ähnlichkeit mit den Referenzzuständen. Identität, Auflage, Griff und Schäden brauchen unabhängige Beobachtungen. Die Sperre gegen identische Bildpixel innerhalb eines Journals beweist keine Aufnahmezeit.

## 3. Einen Auftrag protokollieren

Ein frisches Vorherbild speichern und eine neue Kennung vergeben. Im Beispiel steht `V15-001` für genau einen Versuch.

```sh
python3 scripts/h02_bench.py begin V15-001 exports/h02-bench/v15.json exports/h02-bench/vorher.pgm
```

Nur bei `pending` nach erfolgreichem Erststart ist die Absicht mit der Reservierung gespeichert. Erst dann den externen Versuch einmal durchführen. Das Programm erlaubt jeweils einen offenen Versuch pro Journal. Den Beginn der Annäherung und das Ende nach Freigabe und Rückzug für beide Vergleichsarten gleich festlegen. Bedienzeit und Eingriffe unabhängig von der Dauer der Programmeingabe messen. Fehlversuche ebenfalls erfassen.

Im Ergebnisbogen `v15-result.json` für diesen Versuch festhalten, was tatsächlich beobachtet wurde. Für Wiederholungen eigene Kopien des leeren Ergebnisbogens verwenden.

| Felder | Beobachtung |
| --- | --- |
| `trial_id`, `observed_vessel_id`, `observed_place_id` | Versuchskennung, erneut gelesene Gefäßkennung und vollständige Ortskennung. Bei Unklarheit `unknown` eintragen. |
| `seated`, `neighbors_undisturbed`, `undamaged` | Bestätigte Auflage, unveränderte Nachbarn und unbeschädigtes Gefäß als `true` oder `false` |
| `dropped`, `jammed` | Herunterfallen und Verkanten als `true` oder `false` |
| `grip_force_n`, `slipped`, `min_neighbor_gap_mm` | Am Greifer gemessene Haltekraft in N, beobachtetes Rutschen und kleinster beobachteter Fingerabstand zu Nachbarn in mm. Für den Handvergleich alle drei Felder auf `null` lassen. |
| `elapsed_s`, `attention_s`, `interventions` | Gesamtdauer und darin enthaltene gebundene Bedienzeit in Sekunden sowie Zahl der außerplanmäßigen Eingriffe |

Das Nachherbild separat aufnehmen und zusammen mit dem Ergebnisbogen einlesen.

```sh
python3 scripts/h02_bench.py finish V15-001 exports/h02-bench/v15-result.json exports/h02-bench/nachher.pgm
python3 scripts/h02_bench.py report V15-001 --out exports/h02-bench/V15-001.report.json
```

`completed` verlangt die neue Belegung, richtige Identität, den Zielplatz und übereinstimmende Beobachtungen. Ein erfasster Widerspruch ergibt `reconciliation_required` und Rückgabecode 1. Eingabefehler ergeben Code 2. Eine fehlende Messung bleibt offen. Fehlende Werte nie mit Null oder angenommenen Bestätigungen ersetzen.

## 4. Unterbrechungen und Serien auswerten

Nach einer Unterbrechung zuerst `report` aufrufen. Bei `created` wurde noch keine Reservierung erworben. Derselbe Start kann mit identischen Eingaben fortgesetzt werden. Bei `pending` den Versuch keinesfalls wiederholen. Nur vorhandene Beobachtungen desselben Versuchs einlesen. Nach einem Widerspruch ist kein zweiter Abschluss möglich. Fehlen die Nachweise oder ist die Lage unklar, das ursprüngliche Gefäß persönlich identifizieren und seinen tatsächlichen Ort abgleichen. Erst nach dieser Prüfung den Abbruch mit Person, Gefäß, Ort und Grund protokollieren.

```sh
python3 scripts/h02_bench.py reconcile V15-001 PERSON GEFAESS_ID BEOBACHTETER_ORT "Grund des Abbruchs"
```

Das gibt die Reservierungen als `aborted` frei. Eine physische Rückgabe wird dadurch nicht ausgelöst. Die ursprünglichen Bilder und der Befund bleiben unter `exports/h02-bench/trials.sqlite3` erhalten. Für Softwaretests ein getrenntes Journal mit `--store exports/h02-test/trials.sqlite3` vor dem Unterbefehl wählen. Verschiedene Journale koordinieren keine Reservierungen.

`report` akzeptiert mehrere Versuchskennungen. Pro Aufbau, Person, Kamera, Modellstand, Variante, Betriebsart und Datenherkunft werden begonnene, abgeschlossene, abgebrochene und ungeklärte Versuche gezählt. `flagged` zählt widersprüchliche Abschlüsse, auch nach einem Abgleich. `completed_unassisted` zählt Abschlüsse ohne außerplanmäßigen Eingriff. Nur abgeschlossene Versuche tragen zu den Medianen bei. Zum Vergleich beider Betriebsarten deshalb auch alle Abbrüche und Eingriffe betrachten. Solange reale Reihen fehlen, bleiben Zuverlässigkeit und Zeitvorteil offen.

Die [Regressionstests](../tests/test_h02_bench.py) laufen mit `python3 -m unittest discover -s tests -p test_h02_bench.py`. Sie verwenden ausschließlich synthetische Graubilder und Messwerte.

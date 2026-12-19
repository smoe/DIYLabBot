# SP03 am trockenen Prüfstand

Verkanten die beiden Seiten des Schlittens unter Last? Ein einziger Wegsensor in der Mitte kann gleich große gegenläufige Fehler übersehen. Der Prüfstand erfasst deshalb den Weg links und rechts am selben Querhaupt und gleichzeitig die axiale Kraft. Er dient der Vorbereitung einer manuellen Messung an der [SP03-Mechanik](iints-pipette.md). Es liegen keine Prüfstandsdaten vor.

## Messskizze und Erfassungsbogen erzeugen

Vom Projektstamm aus erzeugt [sp03_bench.py](../scripts/sp03_bench.py) pro Variante eine bemaßte SVG-Draufsicht und einen leeren JSON-Bogen. Das Programm prüft zuerst die Baugruppe aus der [gemeinsamen Quelle](../model/iints-pipette.shared.json). Die Skizze zeigt die Bezugsflächen, die vorgesehenen Messpunkte und deren Sollpositionen an den Ablesemarken.

```sh
python3 scripts/sp03_bench.py template insulin_syringe exports/sp03-bench/insulin_syringe.json --cycles 3
python3 scripts/sp03_bench.py template iints_reservoir exports/sp03-bench/iints_reservoir.json --cycles 3
```

Jede Kombination aus Aufbau, Variante und Lastfall erhält eine eigene Datei unter `exports/`. Bereits vorhandene Dateien bleiben erhalten. Die drei Zyklen sind ein Vorschlag für die Datenerfassung. Für eine Streuung braucht die Auswertung mindestens zwei vollständige Zyklen.

## Aufbau vorbereiten

1. **Festes Bezugssystem.** Eine ebene Auflage für die Grundplatte und eine steife Messbrücke vorsehen. Auf der Skizze zeigt die Antriebsseite nach oben (+Y). Die Stirnkante bestimmt Y = 0, die Plattenmitte X = 0 und die Unterseite Z = 0. Die Halterung darf den Schlitten über den gesamten Messbereich weder führen noch berühren.
2. **Zwei Wegkanäle.** Von +Z aus die beiden äußeren Ecken der oberen, zur Stirnkante weisenden Kante von `RearJaw` verfolgen, etwa mit zwei optischen Wegaufnehmern am festen Bezug. Beide Kanäle in Richtung +Y ausrichten. Den tatsächlichen Abstand der Messpunkte in X getrennt vermessen. Die Spindelachsen liegen weiter innen. Das Nennmaß der Skizze dient nur zum Einrichten.
3. **Gemeinsamer Nullbezug.** Beide Kanäle an derselben festen, quer zu Y liegenden Referenz auf die Nullhubebene der Messpunkte beziehen. Die Referenzwerte als `left_zero_mm` und `right_zero_mm` festhalten. Die Ablesung am belasteten Schlitten bei Index 0 bleibt eine eigene Messung. Erneutes Nullen am Schlitten würde einen anfänglichen Schiefstand oder eine bleibende Verschiebung verdecken.
4. **Trockener Lastpfad.** Für den Kolbenfang einen rein mechanischen Prüfkörper ohne Flüssigkeit, Spritze oder Kanüle vorsehen. Den Kraftaufnehmer mittig in der eingezeichneten Lastachse anordnen. Die Gegenkraft am festen Rahmen abstützen. Die Verbindung soll keine zusätzliche seitliche Führung erzeugen. Kraft auf den Schlitten in +Y positiv zählen. Für Lastbereich, Befestigung, zulässige Wege und Messmittel fehlen reale Freigaben. Diese vor einem Versuch am konkreten Aufbau klären.
5. **Unabhängiger Drehbezug.** Am stromlosen Antrieb eine ablesbare Indexmarke an der Eingangswelle und einen festen Gegenstrich vorsehen. Die ganzen Umdrehungen ab Nullhub in der Richtung zählen, die +Y erzeugt. Die Winkelmarke bestimmt den Ablesepunkt unabhängig von den beiden Wegmessungen. Das Programm steuert keine Hardware.

## Werte aufnehmen

Im Bogen nur die `null`-Felder ausfüllen. Plan, Prüfsummen, Zyklen und Reihenfolge erhalten. Zahlen als JSON-Zahlen mit Dezimalpunkt eintragen. Fehlende Messungen offen lassen. Die Auswertung weist unvollständige Bögen zurück.

| Feld unter `setup` | Eintrag |
| --- | --- |
| `evidence` | `operator_recorded` für manuell erfasste Messwerte oder `synthetic` für Softwaretests. Diese Herkunftsangabe ist eine Selbstauskunft. |
| `run_id`, `operator`, `recorded_at` | Eindeutige Laufkennung, verantwortliche Person, Messbeginn nach ISO 8601 mit Zeitzone |
| `fixture_id`, `index_reference` | Verweis auf Aufbauprotokoll mit Prüfkörper, Lastfall und Einspannung sowie Beschreibung der Indexmarke und Drehrichtung |
| `left_channel`, `right_channel`, `force_channel`, `calibration_reference` | Drei unterscheidbare Kanal-IDs und Verweis auf Kalibrierunterlagen und Originalaufzeichnungen |
| `probe_spacing_mm`, `left_zero_mm`, `right_zero_mm` | Gemessener positiver X-Abstand und die beiden festen Referenzwerte in mm |
| `position_resolution_mm`, `force_resolution_n` | Auflösung der Wegmessung in mm und der Kraftmessung in N. Bei unterschiedlichen Wegauflösungen den gröberen Wert angeben und beide im Aufbauprotokoll festhalten. |

Zuerst am Startpunkt (`datum`) und dann an jeder Marke die drei Werte `left_mm`, `right_mm` und `axial_load_n` im selben ruhenden Zustand ablesen. Die Wegwerte enthalten noch den jeweiligen Nullbezug. Die Kraft mit Vorzeichen eintragen, auch bei einer vorgesehenen Leerlaufmessung. Nur tatsächlich abgelesene Nullwerte als 0 eintragen.

Jeder Zyklus läuft vom Ausgangspunkt über die steigenden Indexzahlen bis zur letzten vollen Umdrehung im Modellhub und zurück bis 0. Der verbleibende Bruchteil des Modellhubs wird nicht abgetastet. Alle drei inneren Marken werden aus beiden Richtungen erreicht. An den Enden gibt es jeweils nur eine Anfahrrichtung. Bei verfehlter Marke oder abgebrochenem Lauf den Bogen als unvollständig aufbewahren. Ein neuer Versuch erhält eine eigene Laufkennung.

## Auswerten

Nach vollständiger Erfassung beispielsweise den Bogen der kleinen Variante auswerten.

```sh
python3 scripts/sp03_bench.py analyze exports/sp03-bench/insulin_syringe.json \
  --out exports/sp03-bench/insulin_syringe.report.json
```

Das Programm gleicht Messplan und SHA-256-Prüfsummen der Modell- und Programmquellen ab. Der Bericht enthält die Prüfsumme der unveränderten Eingabebytes als `raw_sha256`. Bogen, Bericht, zugehörigen Quellstand und Originalaufzeichnungen gemeinsam aufbewahren. Bei einer geänderten Revision den zugehörigen Quellstand für die alte Datei verwenden.

- **Gleichlauf.** In `observations` stehen die um die jeweiligen Referenzwerte korrigierten Wege L, R in mm. `skew_um` ist 1000 × (R − L). Ein positives Vorzeichen bedeutet, dass rechts der größere Y-Wert vorliegt. `slope_mrad` ist 1000 × atan2(R − L, gemessener X-Abstand). Diese Neigung in der XY-Ebene erfasst keine Verkippung aus der Ebene. `center_error_um` ist die Abweichung des mittleren Wegs vom rechnerischen Sollhub in µm.
- **Richtungswechsel.** `reversal_minus_plus` bildet je innerer Marke desselben Zyklus den Rückwegwert abzüglich des Hinwegwerts für beide Seiten, Mitte und Schiefstand in µm. `load_difference_n` macht eine geänderte Last sichtbar. Bei unterschiedlichen Kräften kann elastische Verformung zur Differenz beitragen. Der Wert allein bestimmt kein Zahnflankenspiel.
- **Wiederholung.** `repeatability` gruppiert gleiche Marke und Anfahrrichtung über alle Zyklen. Minimum, Maximum, Spannweite und Stichprobenstandardabweichung beziehen sich auf die jeweilige Feldeinheit. Auch die Laststreuung prüfen. Aussagen über Wiederholbarkeit bei gleicher Last setzen vergleichbare Kräfte voraus.
- **Grenzen.** `nonzero_load_recorded` zeigt nur an, ob mindestens eine Ablesung ungleich null war. Messrauschen kann dafür genügen. Die Maxima gelten für die erfassten Punkte. Es gibt keine automatische Lastfreigabe, keine Abnahmegrenzen und keinen Nachweis für das Verhalten zwischen den Marken.

Die [Tests](../tests/test_sp03_bench.py) verwenden ausschließlich synthetische Eingaben. Sie lassen sich mit `python3 -m unittest discover -s tests -p test_sp03_bench.py` ausführen.

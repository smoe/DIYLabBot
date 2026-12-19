# J2 am Einzelprüfstand

Für die Schulter `J2_Shoulder` erzeugt [joint_bench.py](../scripts/joint_bench.py) einen bemaßten Messplan und ein leeres Messblatt. Erfasst werden das Umkehrspiel des Aufbaus, die Steifigkeit zwischen zwei Laststufen und die Wiederholbarkeit an einer Zielstellung. Der Prüfstand ist noch aufzubauen. Das Programm liest ausschließlich Dateien und sendet keine Antriebsbefehle.

## Messblatt und Skizze erzeugen

```sh
python3 scripts/joint_bench.py template exports/joint-bench/serie-01.json --cycles 3
```

Die benachbarte `serie-01.svg` zeigt die Messstellen und die beiden Platten von A2. Die Herleitung prüft die [Gelenkquelle](../model/joint-bearings-holding.json) und bindet die Revision `arm_nobrake@R0`. Der Abschnitt `plan` enthält die genauen Lochpositionen im jeweiligen Servorahmen, die Modellgrenzen und die Quellenprüfsummen. Eine geänderte Revision oder Auswertesoftware erfordert ein neues Blatt. Alte Messreihen mit der zugehörigen Version aufbewahren.

- Auf der festen Seite dient `A2_housing_plate` an `L1_Turret` als Bezug. An `A2_output_plate` von `L2_UpperArm` liegt der Hebel. Kinematischer Ursprung und Abtriebsfläche liegen auf derselben Achse, aber auf unterschiedlichen axialen Ebenen.
- Den Abtriebswinkel relativ zur festen Seite extern erfassen. Am Angriffspunkt der Kraft den tangentialen Weg unabhängig messen. Für Winkel und Weg je einen unveränderten Nullpunkt verwenden. Die positive Kraftrichtung soll beide Messwerte vergrößern.
- Unter `lever_mm` den tatsächlich gemessenen senkrechten Abstand der Kraftwirkungslinie zur Drehachse eintragen. Der radiale Abstand J2–J3 in der Skizze ist ein Modellmaß. Die Auswertung setzt für beide Laststufen denselben wirksamen Hebelarm voraus.

Das Blatt ist keine Bohrschablone. Die [Passungen und nutzbaren Gewindetiefen](x6-fits-fasteners.md) am konkreten Antrieb sowie die Tragfähigkeit der Aufnahme und die zulässigen Lasten sind vor einer physischen Prüfung noch zu klären. Der [rechnerische Haltenachweis](joint-bearings-holding.md) erteilt keine Freigabe für den Versuchsaufbau.

## Externe Beobachtungen eintragen

In `setup` die Leerfelder mit Laufkennung, Person, Zeit mit Zeitzone (ISO 8601), Vorrichtungskennung, Antriebsseriennummer, Messbezug, Instrumenten und Kalibrierbelegen füllen. Winkel in Grad, Wege in mm und Kräfte in N angeben, einschließlich der jeweiligen Auflösung. `evidence` kennzeichnet manuell protokollierte Messungen als `operator_recorded` und Testdaten als `synthetic`. Originalaufzeichnungen und Kalibrierbelege unter der Laufkennung erhalten.

Pro Zyklus gehören zwei Beobachtungen zum selben Ziel `target_deg`, eine von kleineren Winkeln (`increasing`) und eine von größeren (`decreasing`). Mindestens zwei vollständige Paare sind für die Stichprobenstreuung erforderlich.

| Felder in `trials` | Messzustand |
| --- | --- |
| `start_deg` | Ausgangswinkel vor der Annäherung |
| `free_deg`, `free_tip_mm` | Erreichte Lage ohne zusätzliche Prüfkraft |
| `low_n`, `low_deg`, `low_tip_mm` | Erste positive Kraftstufe mit anliegender Flanke |
| `high_n`, `high_deg`, `high_tip_mm` | Höhere Kraftstufe auf derselben Flanke |
| `returned_deg`, `returned_tip_mm` | Lage nach Wegnahme der Prüfkraft |

## Auswerten

```sh
python3 scripts/joint_bench.py analyze exports/joint-bench/serie-01.json --out exports/joint-bench/serie-01.report.json
```

Das Programm lehnt unter anderem fehlende oder doppelte Richtungen, unvollständige Messwerte und Laststufen ohne auflösbare positive Kraft-, Winkel- und Wegdifferenz ab. Es überschreibt keine vorhandenen Ausgaben. Der Bericht hält die SHA-256-Prüfsumme der eingelesenen Originalbytes in `raw_sha256` fest.

- Für das Umkehrspiel wird paarweise die unbelastete Lage aus fallender Richtung von der aus steigender Richtung abgezogen. Der Bericht enthält die Differenzen, ihren Mittelwert und den Mittelwert ihrer Beträge in Grad und mm. Die Stichprobenstandardabweichung je Richtung beschreibt die Wiederholbarkeit.
- Aus den Differenzen zwischen hoher und niedriger Last folgen das Moment ΔM = ΔF × Hebelarm in Metern, die Drehsteifigkeit ΔM / ΔWinkel in N·m/rad und die tangentiale Steifigkeit ΔF / ΔWeg in N/mm. Je Beobachtung erscheinen auch die Zielabweichung und die Verschiebung nach Entlastung.

Die Messgrößen umfassen Nachgiebigkeit und Hysterese der beteiligten Komponenten. Das reine Getriebespiel lässt sich so nicht isolieren. Die Herkunftsangabe ist eine Selbstauskunft. Reale Ausführung, Akzeptanzgrenzen und Fertigungsfreigabe bleiben offen.

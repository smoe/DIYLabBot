# Erste mechanische Prüfstände

Mit drei getrennten Trockenversuchen lassen sich die wichtigsten Modellannahmen überprüfen. Es gibt noch keinen Aufbau und keine realen Messreihen. Die Werkzeuge erzeugen bemaßte Skizzen und leere Messbögen aus dem jeweiligen Modell. Sie werten extern aufgenommene Daten aus und steuern keine Hardware.

| Versuchsfrage | Aufbau und Messgrößen | Anleitung |
| --- | --- | --- |
| Bleibt die angeschobene Platte parallel? | SP03 mit mechanischem Prüfkörper, zwei Wegmessungen und axialer Kraft. Beide Baugrößen aus beiden Richtungen prüfen und Umkehrdifferenz sowie Streuung bei vergleichbarer Last auswerten. | [SP03 mit Doppelspindel](sp03-bench.md) |
| Wie genau hält ein einzelnes Gelenk seine Stellung? | Schulter J2 mit festem Gehäuse, Messhebel und unabhängigen Winkel-, Kraft- und Wegmessungen. Wiederholbarkeit, Umkehrspiel und Steifigkeit zwischen zwei Laststufen erfassen. | [J2 mit Messhebel](joint-bench.md) |
| Lässt sich ein leeres Gefäß zwischen belegten Plätzen zuverlässig umsetzen? | H02 mit V15 und V20, Greifer, belegten Nachbarplätzen, einer feststehenden Kamera und einem freien Rackplatz. Spiel, Griff, Freiraum, Belegungswechsel und Störungen dokumentieren. | [H02 vom Halter ins Rack](h02-bench.md) |

## Was sich heute prüfen lässt

Mit Python aus dem Projektstamm die drei Softwareprüfungen starten. Sie arbeiten mit künstlichen Messwerten und Bilddaten. Eine steckengebliebene Übergabe oder ein unlesbares Bild darf keinen erfolgreichen Abschluss erzeugen.

```sh
python3 -m unittest discover -s tests -p test_sp03_bench.py
python3 -m unittest discover -s tests -p test_joint_bench.py
python3 -m unittest discover -s tests -p test_h02_bench.py
```

Die [Prüfstands-CI](../.github/workflows/dry-benches.yml) prüft zusätzlich die zugehörigen mechanischen Quellen und den abgeleiteten Haltebericht. Die [H02-CI](../.github/workflows/h02.yml) prüft die Armrevision und die simulierte Bewegung getrennt davon.

## Was später als Ergebnis zählt

Für jeden Aufbau die verwendeten Teile, den tatsächlichen Messbezug, die Messunsicherheit und die Kalibrierung dokumentieren. Körper, Lagerung, zulässige Lasten und Schutzmaßnahmen sind am realen Aufbau noch zu beurteilen. Rohdaten, ausgefüllte Bögen, Bericht und Git-Stand gemeinsam aufbewahren. Messwerte und Bilder bleiben lokal unter `exports/`. Nur `synthetic` kennzeichnet Softwaretests. `operator_recorded` ist die Herkunftsangabe der eintragenden Person.

Als ersten vollständigen Arbeitsauftrag denselben leeren Körper von H02 ins Rack von Hand und mit dem Greifer umsetzen. Vorab gleiche Start- und Endbedingungen sowie die Anzahl der Wiederholungen festlegen. Pro Variante alle Versuche einschließlich Abbrüchen und erforderlichen Eingriffen zählen. Die Dauer und die Zeit, in der eine Person tatsächlich gebunden ist, getrennt vergleichen. Ein kurzer Lauf mit ständiger Betreuung schafft wenig freie Arbeitszeit. Ein Zeitvorteil gegenüber der Handarbeit ist noch offen.

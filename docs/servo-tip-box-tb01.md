# TB01 · Spitzenbox mit abnehmbarem Öffnungsservo

TB01 ist ein eigener Konstruktionsentwurf: ein Kasten mit herausnehmbarem
96er-Einsatz, Klappdeckel und außenliegendem Servomodul. Die
[Modellquelle](../model/servo-tip-box-tb01.shared.json) wird unabhängig nach
FreeCAD und SolidCraft abgeleitet. Es handelt sich um ein CAD-Konzept ohne
Fertigungs-, Passungs- oder Sterilisationsfreigabe.

## Öffnen und Abnehmen

Ein seitlich angeordneter Servo dreht über eine flache Mitnehmerzunge den
Deckel bis 110°. Die Zunge steckt in einer passenden Tasche am äußeren
Scharnierkopf. Die Kupplung und die gesamte Betätigung liegen außerhalb
des Spitzenraums; die Kastenwand erhält dafür kein Durchgangsloch.
Der über die senkrechte Stellung hinaus geöffnete Deckel gibt die Zugänge
zu allen 96 Positionen frei.

Der Servo sitzt mit Hornadapter, Klemmauflagen, kurzem Kabel-/Steckerbauraum
und Halter in einer Kassette. Zwei Schienen führen diese Kassette. Eine
Rändelschraube hält sie am festen Schuh; ein Bund und eine Hülse halten die
Schraube auch im gelösten Zustand an der Kassette.
Der Schraubenkörper ist vereinfacht ohne Gewinde und Rändelung dargestellt;
der axiale Löseweg ersetzt kinematisch das Herausdrehen. Gewindeeinsatz,
Selbsthaltung und reale Klemmkraft sind vor einem Muster auszulegen.

Zum Abnehmen:

1. Deckel schließen, Antrieb spannungsfrei schalten und Versorgung abstecken.
2. Die unverlierbare Rändelschraube lösen; im Modell hat sie 8 mm Löseweg.
3. Die Kassette seitlich 60 mm abziehen. Dabei trennt sich die Kupplung von
   selbst. Ab 4,5 mm Weg ist die Zunge geometrisch aus der Tasche heraus.

Servo, Hornadapter, Schraube, Halter, Klemmauflagen und Kabel-/Steckerbauraum
verlassen die Box gemeinsam. Kasten, Einsatz, Deckel und passives Scharnier
bleiben zurück. Mit abgenommener Kassette lässt sich der Deckel von Hand
für Reinigung und den zu qualifizierenden Sterilisationsprozess öffnen.
Zum Wiederanstecken werden Deckel und Mitnehmer in der geschlossenen
Bezugsstellung ausgerichtet, die Kassette eingeschoben und die Schraube
wieder angezogen. Der Spitzenraum muss dafür nicht berührt werden.

Das Modell besitzt die Stellungen `closed`, `open`, `released`, `detached`
und `cleaning_access`. `command_plan` beschreibt die synthetischen Befehle
`open`, `close`, `remove` und `attach`. Die Öffnungsbefehle werden bei gelöster
oder abgezogener Kassette abgewiesen. Das ist keine elektrische Verriegelung
und keine Rückmeldung eines realen Deckels.

Die [interaktive Steuerungssimulation mit Arduino-/PoE-Vorschlag](servo-tip-box-simulation.md)
ergänzt Bewegung, synthetische Endlagensignale und modellierte Ausfälle,
ohne die Konstruktion oder ihre Qualifikationsgrenzen zu verändern.

## Drei Höhen aus derselben Definition

Raster und Spitzenlängen werden aus der unveränderten
[Spitzenquelle](tip-supply.md) referenziert. Die drei Größen sind Varianten
derselben Konstruktion, keine unabhängig nachgezeichneten Boxen.

| Referenzgröße | Eigener Kasten, L × B × H | Spitzenplätze |
|---|---|---:|
| 10 µl | 120 × 84 × 48 mm | 96 |
| 200 µl | 120 × 84 × 66,7 mm | 96 |
| 1000 µl | 120 × 84 × 84,7 mm | 96 |

Das sind Entwurfsmaße für TB01, keine Außenmaße einer Eppendorf-Box und
keine belegte Aufnahme kommerzieller Reload-Trays. Die Boxhöhen enthalten
3 mm Boden, 5 mm nominalen Freiraum unter der Spitze und 6 mm über der
angenommenen Spitzenöffnungs-Ebene. Die seitliche Antriebseinheit benötigt
zusätzlichen Platz. Der Einsatz besitzt zwei Auflageleisten; seine Bohrungen
sind nominelle Entwurfsöffnungen. Reale Spitzenprofile, Haltesitz,
Entnahmekraft und Traykompatibilität sind nicht bestätigt. Die bislang
unbekannten Verpackungsmaße in der ursprünglichen Spitzenquelle bleiben
unverändert `null`. Das Modell stellt einen leeren Einsatz dar und bucht
keinen Spitzenbestand.

## Servo und Werkstoffwahl

Als Größenreferenz dient der [TowerPro MG90S](https://towerpro.com.tw/product/mg90s-3/).
Der Hersteller nennt 22,8 × 12,2 × 28,5 mm, 1,8 kgf·cm Blockiermoment bei
4,8 V und 0–55 °C Betriebstemperatur. Das Modell nutzt einen entsprechend
gekennzeichneten Bauraum mit vorläufiger Wellenlage. Hersteller-CAD,
Wellenversatz, Verzahnung, Horn und tatsächliche Klemmung sind nicht
registriert; der Adapter muss am realen Servo aufgemessen werden.
Ein Blockiermoment ist kein zulässiges Dauer- oder Haltemoment.

Der Bericht enthält einen vorläufigen Lastvergleich mit angenommenen
50 g Deckelmasse und 0,01 Nm Scharnierreibung. Tatsächliche Masse,
Losbrechmoment, Beschleunigung, Einschaltdauer und Halteverhalten sind zu
messen. Reale Ansteuerung, Endlagenbeobachtung und Stromversorgung sind
nicht implementiert. Die vier Modellbefehle senden kein PWM-Signal.

Für die verbleibenden Kunststoffteile ist autoklaviergeeignetes PP als
Werkstoffziel vorgesehen, für Stift und Sicherung korrosionsbeständiger
Stahl. Konkrete Werkstofftypen, Herstellung, Verzug und Reinigbarkeit
müssen am Muster qualifiziert werden. Gedrucktes Standardmaterial wird
durch den Entwurf nicht als autoklavierbar freigegeben. Der Servohalter
braucht diese Beständigkeit nicht, weil er vollständig abgenommen wird.

Die [Eppendorf-Anleitung zur Box 2.0](https://www.eppendorf.com/product-media/doc/en/8194448/Eppendorf_Consumables_Instructions-use_epTIPS-Box-20_epTIPS-Box-20.pdf)
beschreibt die Dekontamination und Werkstoffe des kommerziellen Produkts.
Ihre Freigabe gilt für dieses Produkt, nicht für TB01 oder einen Umbau.
TB01 hat keinen validierten Sterilisationszyklus und keinen nachgewiesenen
Sterilverschluss. Der geschlossene Deckel ist eine Abdeckung mit 0,6 mm
modelliertem Spalt, keine Dichtung.

## Aufbau und Prüfumfang

```sh
python3 scripts/build_servo_tip_box.py
python3 scripts/build_servo_tip_box.py --backend freecad --variant tip_200_ul
python3 -m unittest discover -s tests -p 'test_servo_tip_box.py' -v
```

Der Schema-Test benötigt `jsonschema`; die Projektversion steht in
`requirements/walkthrough-test.lock`. Für den nativen Aufbau werden die
vorhandenen FreeCAD- und SolidCraft-Laufzeiten verwendet. Neue Revisionen
entstehen unter `cad/generated/servo-tip-box-tb01-*` und
`exports/generated/servo-tip-box-tb01-*`; die aktuellen Pfade stehen in
`cad/servo-tip-box/shared-build-report.json`. Bilder bleiben unter `renders/`.

Die Prüfer kontrollieren Körpergültigkeit und Wiederöffnung, vergleichen
die beiden nativen Geometrien und die gemischten Dreh-/Schiebegelenke,
prüfen endliche Zwischenstellungen auf Volumenüberschneidungen und
kontrollieren alle 96 Bohrungen und senkrechten Zugänge mit nativen
Schnittproben. Im abgezogenen Zustand müssen alle sieben Körper der
Antriebseinheit von den fünf verbleibenden Körpern getrennt sein.
Ein solcher Modellnachweis ist keine kontinuierliche Hüllprüfung,
mechanische Last-, Fertigungs-, Hardware- oder Sterilisationsqualifikation.

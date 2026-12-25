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
und Halter in einer Kassette. Zwei Schienen führen diese Kassette. Für
häufiges Neubestücken und Autoklavieren hält jetzt ein **unverlierbarer
Steckriegel** die Kassette am festen Schuh. Seine breite Daumenlasche wird
4 mm gerade gezogen; Schraubdrehen und Werkzeug entfallen. Ein Bund und
eine Hülse begrenzen den Weg und halten den Riegel an der Kassette.

Der quer durch die feste Schiene reichende Stift bildet die geometrische
Verriegelung. Ein kleiner ringförmiger Haltemagnet ist an der Kassette
vorgesehen, um den ferromagnetischen Riegelkopf in der eingeschobenen Lage
zu halten. Der Magnet nimmt nicht die Abziehbelastung anstelle des Stifts
auf. Magnettyp, Haltekraft, Werkstoff und Beschichtung sind noch auszuwählen
und zu prüfen. Es gibt keine zugesicherte automatische Einrastfunktion.

Zum Abnehmen:

1. Deckel schließen und den Servoantrieb für den Service sperren beziehungsweise
   abschalten. Die externe PoE-Steuerung darf dabei angeschlossen bleiben.
2. Den unverlierbaren Steckriegel mit dem Daumen 4 mm zurückziehen.
3. Die Kassette seitlich 60 mm abziehen. Dabei trennt sich die Kupplung von
   selbst. Ab 4,5 mm Weg ist die Zunge geometrisch aus der Tasche heraus.

Servo, Hornadapter, Riegel, Haltemagnet, Halter, Klemmauflagen und
Kabel-/Steckerbauraum verlassen die Box gemeinsam. **An der passiven Box
selbst wird kein elektrischer Stecker getrennt.** Die Leitungen bleiben am
abgezogenen Modul und an der externen Steuerung; ein Abstecken dort ist eine
separate Wartungshandlung, kein notwendiger Schritt jedes Boxenwechsels.
Die verbleibende elektrische Kassettenfreigabe gehört ebenfalls zur
abnehmbaren Einheit; ihre konkrete Montage ist weiterhin zu konstruieren.
Die [Simulation](servo-tip-box-simulation.md) leitet Deckel-Endlagen jetzt
aus Servo-Positionsrückmeldung ab. Das setzt eine eingerastete, intakte
Kupplung voraus und beobachtet den Deckel nicht unabhängig.
Kasten, Einsatz, Deckel und passives Scharnier bleiben zurück.
Mit abgenommener Kassette lässt sich der Deckel von Hand
für Reinigung und den zu qualifizierenden Sterilisationsprozess öffnen.
Zum Wiederanstecken werden Deckel und Mitnehmer in der geschlossenen
Bezugsstellung ausgerichtet, die Kassette bis zum Anschlag eingeschoben und
der Riegel hineingedrückt. Erst eine bestätigte Verriegelung darf den Antrieb
wieder freigeben. Ziel ist eine Bedienung in einem Griff; Handschuhbedienung,
Abziehkraft, unbeabsichtigtes Lösen und Verschleiß sind am Muster zu prüfen.
Der Spitzenraum muss für die Modulabnahme nicht berührt werden.

Box, Einsatz und Deckel sind für wiederholtes Neubestücken und Autoklavieren
vorgesehen. Ein qualifizierter Zyklus oder eine zulässige Wiederholungszahl
für TB01 ist nicht bekannt; beide bleiben in der Quelle ausdrücklich offen.
Der Haltemagnet und sämtliche elektrischen Teile gehören nicht in den Autoklaven.

Das Modell besitzt die Stellungen `closed`, `open`, `released`, `detached`
und `cleaning_access`. `command_plan` beschreibt die synthetischen Befehle
`open`, `close`, `remove` und `attach`. Die Öffnungsbefehle werden bei gelöster
oder abgezogener Kassette abgewiesen. Das ist keine elektrische Verriegelung
und keine Rückmeldung eines realen Deckels.

Die [interaktive Steuerungssimulation mit Arduino-/PoE-Vorschlag](servo-tip-box-simulation.md)
ergänzt Bewegung, synthetische Servo-Positionsrückmeldung und modellierte Ausfälle,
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

## Gewicht und Kippstabilität

[Die Massenquelle](../model/servo-tip-box-stability.shared.json) bindet dieselbe
Konstruktion. Volumen, Schwerpunkt und zentrale Trägheit stammen aus den
geprüften nativen Endkörpern. Die CAD-Standarddichte wird nicht als tatsächliche
Materialdichte übernommen. Stattdessen werden ausdrücklich angenommene
Materialdichten und Massenintervalle verwendet. Für die leere Box werden
alle vier Kippkanten über den Öffnungsweg und die aktuelle Öffnungs-/Schließkurve
geprüft, einschließlich der Beschleunigung und Trägheit des Deckels.

Der abgeleitete lokale Stand vom 4. Dezember 2026 ergibt:

| Box | Gesamtmasse, nominal | Kleinste statische Reserve | Kleinste dynamische Reserve |
| --- | ---: | ---: | ---: |
| 10 µl | 184 g | 8,5 mm | 6,0 mm |
| 200 µl | 198 g | 10,4 mm | 7,6 mm |
| 1000 µl | 210 g | 11,8 mm | 8,8 mm |

Die Reserven sind konservative Abstände der resultierenden Bodenreaktion
zur Kippkante, mit unabhängig ungünstig gewählten Massen aus den Intervallen.
Der kritischste Fall liegt an der hinteren Kante bei fast ganz geöffnetem
Deckel. Die gesamte Kassette wiegt nominal rund 50 g, im oberen angesetzten
Massenfall rund 67 g. Darin ist der Servo mit 12–25 g berücksichtigt; der
Deckel wird zusätzlich bis zur bereits vorhandenen 50-g-Entwurfslast geprüft.
Arduino, Ethernet und PoE bleiben auf der Arbeitsplatte und belasten die
seitliche Kassette nicht.

Das interne Screeningziel von 5 mm ist kein qualifizierter Sicherheitsabstand.
Die Reserven erlauben keine Aussage über Kabelzug, die Kraft beim Abziehen
von Spitzen, Handkräfte oder Rutschen. Kabel auf der Arbeitsplatte zugentlasten,
die Box beim Abziehen der Kassette festhalten und die reale Box vor dem
automatischen Betrieb wiegen sowie mit tatsächlichem Deckel und Kabel testen.
Die kleinste Box hat nur eine geringe berechnete Reserve; eine Änderung von
Deckelgewicht, Kassettengewicht oder Stützfläche benötigt eine neue Bilanz.

Reproduktion aus dem aktuellen nativen Bericht:

```sh
python3 scripts/check_servo_tip_box_stability.py \
  --cad-report cad/servo-tip-box/shared-build-report.json
python3 -m unittest discover -s tests -p test_servo_tip_box_stability.py -v
```

Der Bericht unter `exports/tb01-stability/report.json` enthält Quellen- und
Artefaktprüfsummen, Massenintervalle und die kritischen Prüfzeitpunkte.
Die statische Winkelteilung ist 0,25°, die dynamische Zeitteilung höchstens
1 ms. Dies ist eine diskrete Modellrechnung mit angenommenen Massen,
keine kontinuierliche Hüllgrenze oder reale Kipp- und Reibungsqualifikation.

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
Schnittproben. Im abgezogenen Zustand müssen alle acht Körper der
Antriebseinheit von den fünf verbleibenden Körpern getrennt sein.
Ein solcher Modellnachweis ist keine kontinuierliche Hüllprüfung,
mechanische Last-, Fertigungs-, Hardware- oder Sterilisationsqualifikation.

`scripts/check_servo_tip_box_retention_freecad.py` prüft zusätzlich am nativen
Endkörper, dass der eingeschobene Stift eine Abziehbewegung geometrisch
blockiert, der freigegebene Stift die feste Schiene passiert und sein Bund
nicht durch die Kassettenkappe herausgezogen werden kann. Die absichtlich
unzulässigen Prüfverschiebungen sind keine Betriebsstellungen.

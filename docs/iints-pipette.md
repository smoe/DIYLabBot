# SP03 · Laborpipette nach dem IINTS-Antriebsprinzip

SP03 nimmt mit derselben Antriebsanordnung entweder eine **0,3-ml-Insulinspritze**
für kleine Mengen oder eine **3,0-ml-Reservoirvariante** auf. Ein Schrittmotor
treibt eine Spindel parallel zur Spritzenachse an. Zwei Führungen halten den
Schlitten in seiner Bahn. Eine Gabel nimmt den Kolbenkopf zwischen zwei axialen
Flächen auf. Der Schlitten zieht den Kolben zum Ansaugen zurück und drückt ihn
zur Abgabe nach vorn. Zwei Anschlagflächen halten den Spritzenflansch fest,
damit der Zylinder beim Richtungswechsel seine Lage behält. Kolbenaufnahme,
Spindel, Führungen und Grundplatte sind für beide Klassen gleich. Halter und
Kolbenanbindung richten sich nach dem jeweils eingesetzten Zylinder.

[IINTS MK1](https://github.com/python35/IINTS/blob/014d5104f3427590ffe1de55885b55edb51335a6/README.md)
liefert das mechanische Vorbild. Die 0,5 mm Spindelvorschub je Umdrehung,
200 Vollschritte je Umdrehung und der Reservoir-Innendurchmesser von 9,5 mm
sind Annahmen aus der
[MK2-Entwurfsdokumentation](https://github.com/python35/IINTS/blob/014d5104f3427590ffe1de55885b55edb51335a6/mk2/README.md#L131-L142).
Das [MK1-Foto](https://github.com/python35/IINTS/blob/014d5104f3427590ffe1de55885b55edb51335a6/assets/depomp.jpg)
zeigt ein Medtronic-Reservoir, dessen Artikel und Nennvolumen nicht lesbar sind.
3,0 ml ist deshalb die vorläufige Referenzklasse. Medtronic dokumentiert sowohl
3,0 als auch 1,8 ml und seinen eigenen H-Cap-Anschluss. Der stumpfe Laborauslass
von SP03 ist ein eigener Bauraum. Seine Passung an ein reales Reservoir ist offen.
[Medtronic-Reservoirs und Anschluss](https://www.accessdata.fda.gov/cdrh_docs/pdf24/K241622.pdf#page=5)

| Variante | Nennvolumen | Angenommene Bohrung | Arbeitsweg mit Hubreserve | Rechnerische Verdrängung |
| --- | ---: | ---: | ---: | ---: |
| `insulin_syringe` | 300 µl | 3,6 mm | 27,47 mm | 279,64 µl |
| `iints_reservoir` | 3000 µl | 9,5 mm | 40,32 mm | 2858,24 µl |

Für die kleine Variante dient die BD Veo 324909 als Kapazitätsreferenz. Im
Modell steht die 6-mm-Kanüle in voller Länge vor der Grundplatte. Die Bohrung des
Spritzenzylinders und der lichte Kanülendurchmesser sind Entwurfsannahmen.
Die kurze Kanüle begrenzt die erreichbare Eintauchtiefe. Gefäßzugang und eine
gegebenenfalls erforderliche alternative Laborspitze sind gesondert zu prüfen.
[BD-Herstellerkatalog](https://static.bd.com/assets/product/Documents/Diabetes%20Care%20%28DC%29/DC_Diabetes%20Care_pharmacy-catalog_CT_EN.pdf#page=7)

SP03 verwendet direkte Flüssigkeitsverdrängung. Zylinder und Auslass bilden
einen eigenen benetzten Pfad pro Spritze. Im Modell ist für den manuellen
Wechsel das Lösen der Halter vorgesehen. Eine Auslegung der Verschraubungen,
eine Dichtungsprüfung und ein qualifizierter Wechsel fehlen. SP01 und der
SP02-Arm bilden eine separate Luftpolsterlösung. SP03 ist ein eigenständiges
Werkzeugmodell. Eine Aufnahme am Arm oder an PS01, Zugang zur Wellplate sowie
Probenwechsel und Verschleppung sind offene Integrationsschritte.

## Hub und Modellprüfung

Der Hub folgt aus `V = π × r² × s`, mit `1 mm³ = 1 µl`. Je Hubende bleibt 1 mm
mechanische Reserve. `target_stroke()` berechnet die ideale Umkehrbewegung
beim Ansaugen und Abgeben und weist Anforderungen außerhalb des restlichen
Arbeitswegs zurück. Beispielsweise entsprechen 5 µl im kleinen Modell rund
0,491 mm und 1000 µl im großen Modell rund 14,11 mm idealem Kolbenhub.
Spiel, Reibung, Totvolumen, Druck und Toleranzen bestimmen die tatsächlich
abgegebene Menge. Der kleinste dosierbare Transfer und die Genauigkeit bleiben
bis zur Kalibrierung offen.

Die [gemeinsame Modellquelle](../model/iints-pipette.shared.json) hält
Vorschub, Geometrie, Herkunft und Kapazitätsannahmen zusammen. FreeCAD und
SolidCraft erzeugen die Modelle unabhängig daraus. Die gespeicherten
Stellungen dienen der geometrischen Prüfung des Kolbenhubs.

```sh
python3 scripts/build_iints_pipette.py --backend both
python3 -m unittest discover -s tests -p test_iints_pipette.py -v
```

Der geprüfte Build `iints-pipette-7e9015552c0e-r2` erzeugte je Variante 24
Volumenkörper in FreeCAD und SolidCraft. An beiden Hubgrenzen und in drei
Zwischenstellungen pro Variante traten keine Volumenüberschneidungen auf.
Der axiale Kanal zum Kolben blieb frei. Der STEP-Vergleich der gespeicherten
Stellung ergab für alle 48 Körper 0 mm³ Volumendifferenz. Alle zehn Modelltests
bestanden. Der lokale Build-Bericht unter
`cad/iints-pipette/shared-build-report.json` bindet Modelle, Prüfungen und
Ansichten an die Quellen. Dosierung und Hardwarebewegung bleiben ungeprüft.

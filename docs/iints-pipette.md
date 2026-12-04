# SP03 · Laborpipette nach dem IINTS-Antriebsprinzip

SP03 nimmt mit derselben Antriebsanordnung entweder eine **0,3-ml-Insulinspritze**
für kleine Mengen oder eine **3,0-ml-Reservoirvariante** auf. Ein Schrittmotor
treibt über drei Stirnräder zwei gleichgängige Spindeln an. Die Spindeln greifen
links und rechts auf Höhe der Kolbenachse an. Der Schlitten zieht den Kolben zum
Ansaugen zurück und drückt ihn zur Abgabe vor. Ein Anschlag und eine Passscheibe
im abnehmbaren Halter fassen den Spritzenflansch in beiden Axialrichtungen.
Antriebsrahmen und Kolbenaufnahme sind für beide Klassen gleich. Halter und
Kolbenanbindung richten sich nach dem eingesetzten Zylinder.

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
einen eigenen benetzten Pfad pro Spritze. In der Serviceprüfung stehen die
Kolbenaufnahme in der Nullstellung und der Spritzenflansch frei. Dafür werden
vorderer Sitz, beide Flanschhalter und die Flanschscheibe als abgenommen
angesetzt. Die Kartusche wird entlang der nach oben offenen Gabel geführt.
Eine Auslegung der Verschraubungen, eine Dichtungsprüfung und ein qualifizierter
Wechsel fehlen. SP01 und der
SP02-Arm bilden eine separate Luftpolsterlösung. SP03 ist ein eigenständiges
Werkzeugmodell. Eine Aufnahme am Arm oder an PS01, Zugang zur Wellplate sowie
Probenwechsel und Verschleppung sind offene Integrationsschritte.

## Gleichlauf von Antrieb und Schlitten

Das mittlere Motorritzel greift in zwei gleiche Abtriebsräder. Beide Spindeln
drehen daher gleichsinnig und mit demselben Betrag, entgegengesetzt zum Motor.
Alle Räder haben 24 Zähne, Modul 1 mm und je 24 mm Achsabstand zum Ritzel. Die
beiden Muttern fahren mit derselben Nennsteigung von 0,5 mm pro Umdrehung.
Der Schlitten hat einen gemeinsamen Hub. Die CAD-Kopplung leitet die drei
Wellenwinkel daraus ab.

Die frühere Einzelspindel griff 21 mm oberhalb des Kolbens an. Jetzt liegen
die beiden Kraftangriffspunkte symmetrisch bei ±24 mm auf der Kolbenhöhe.
Die zwei Wangen führen die Zugkraft zur vorderen Gabel. Ein Druckstück
stützt die Rückseite des Kolbenkopfs über eine gewählte Passscheibe ab. Diese
Anordnung schließt im Modell den früheren axialen Spalt von 0,20 mm. Auch die
freien 0,40 mm zwischen Spritzenflansch und seinen bisherigen Anschlägen
entfallen in der Nenngeometrie. Vollständiges Durchlaufen dieses alten
Flanschspiels hätte rechnerisch 4,07 µl beziehungsweise 28,35 µl
Kolbenverdrängung beansprucht. Vorspannung und verbleibendes Umkehrspiel müssen
am aufgebauten Schlitten gemessen werden.

Je Führung tragen zwei Buchsen mit 20 mm Mittenabstand die Platte. Die linke
Führung dient als Bezug. Die rechten Buchsen haben seitlich erweiterte
Bohrungen. Schultern und Halter fassen die Buchsen am Schlitten. Beide
Mutternkäfige geben radialen Ausgleich in X und Z und sichern die Muttern gegen
Verdrehen. Die vertikale Flucht der beiden Schienen bleibt bei der Montage
zu prüfen. Axial liegt jede Mutter zwischen zwei Passscheiben. Die Summe
ihrer Dicken bleibt 1 mm. Gegenläufig gewählte Dicken verstellen das
Einbaumaß pro Mutter im Modell um bis zu ±0,25 mm. Diese Justage gleicht den
Montagebezug ab. Über den Hub hinweg sind gepaarte Spindeln mit übereinstimmender
tatsächlicher Steigung erforderlich.

Vorn bleiben die Spindeln axial frei. Hinten fassen Wellenbunde den
rotierenden Innenring und Rahmen plus Halter den stehenden Außenring
in beiden Axialrichtungen. Der modellierte Kraftpfad läuft vom
Kolbenfang über Schlitten, Passscheiben, Mutter und Spindel zum Festlager,
dann über den Rahmen zum Flanschanschlag. Gewinde und Kraftübertragung
zwischen den Lagerringen sind funktionale Schnittstellen. Wälzkörper,
Schrauben, Vorspannkraft und Tragfähigkeit bleiben auszulegen.

Die nominalen Zahnkonturen sind polygonal angenäherte Evolventen. Die äußeren
Räder sind gegenüber dem mittleren Ritzel um eine halbe Zahnteilung versetzt.
Der Ansatz für das Spiel am Teilkreis beträgt 0,18 mm. Die Konturprüfung
misst beide Eingriffe an je 96 Winkeln und zieht zwischen den Messpunkten eine
konservative Schranke für die relative Bewegung ab. Die daraus verbleibende
Abstandsuntergrenze der unbelasteten Konturen beträgt rund 0,052 mm. Diese
Modellrechnung beschreibt Freigang. Zahnflankenkontakt, Steifigkeit,
Fertigungstoleranzen und Kraftaufteilung bleiben offen.

Die Kopfkreise haben 13 mm Radius und liegen bei 32 mm Achshöhe. Ihr
unterster Punkt bleibt damit in jeder Winkelstellung 14 mm oberhalb
der Grundplatte. Zwischen den Führungsenden und der Vorderseite der
Zahnräder liegen axial 2,5 mm.

Die Toleranzbilanz führt den gemeinsamen Umkehrleerweg und die Differenz
zwischen links und rechts getrennt. Das modellierte Zahnspiel entspricht
idealisiert 1,19 µm Spindelweg pro Eingriff. Ein Zahn Montageversatz
entspricht 20,83 µm. Der Steigungsunterschied von 10–20 µm auf 40 mm
aus der Zweitmeinung ist ein Beispiel. Die Quelle hält die tatsächlichen
Messwerte und die zulässigen Fehler offen.

Der Überschlag aus der Zweitmeinung für die frühere Gleitführung verwendet
`L_krit = 2 × μ × a`. Bei einem angenommenen Reibwert von 0,15–0,30 und
21 mm Hebelarm ergibt das 6,3–12,6 mm gegenüber den früheren 3 mm
Führungslänge. Der Ansatz gilt für das vereinfachte Kontaktmodell der
Einzelspindel. Für den neuen Schlitten bleiben Klemmfreiheit und
Kraftaufteilung unter Last zu messen.

## Hub und Modellprüfung

Der Hub folgt aus `V = π × r² × s`, mit `1 mm³ = 1 µl`. Je Hubende bleibt 1 mm
mechanische Reserve. Die rechnerische Verdrängung pro Motorvollschritt
enthält die Spindelsteigung und den Betrag der Getriebeübersetzung.
`target_stroke()` berechnet die ideale Umkehrbewegung
beim Ansaugen und Abgeben und weist Anforderungen außerhalb des restlichen
Arbeitswegs zurück. Beispielsweise entsprechen 5 µl im kleinen Modell rund
0,491 mm und 1000 µl im großen Modell rund 14,11 mm idealem Kolbenhub.
Spiel, Reibung, Totvolumen, Druck und Toleranzen bestimmen die tatsächlich
abgegebene Menge. Der kleinste dosierbare Transfer und die Genauigkeit bleiben
bis zur Kalibrierung offen. Für gleichmäßige Abgabe sind Hubdifferenz und
Umkehrspiel links und rechts unter repräsentativer Kolbenlast zu messen.
Wiederholte gravimetrische Wassertransfers im vorgesehenen Volumenbereich
erfassen auch Reibung, Dichtheit und den Einfluss des Flüssigkeitspfads.

Die [gemeinsame Modellquelle](../model/iints-pipette.shared.json) hält
Vorschub, Geometrie, Herkunft und Kapazitätsannahmen zusammen. FreeCAD und
SolidCraft erzeugen die Modelle unabhängig daraus. Der Hub ist in beiden
CAD-Modellen einstellbar. Änderungen an Achsen, Verzahnung oder
Spindelsteigung erfordern eine Neuerzeugung aus der gemeinsamen Quelle,
damit Zahnkonturen, Gelenkbezüge und Übersetzung zusammenpassen.

```sh
python3 scripts/build_iints_pipette.py --backend both
python3 -m unittest discover -s tests -p test_iints_pipette.py -v
```

Build `iints-pipette-a30fc32c7391` prüft je Variante 64 geschlossene
Körper und 15 Betriebsstellungen in FreeCAD und SolidCraft. Alle
Betriebsstellungen sind frei von Überschneidungen. Der exakte STEP-Vergleich
der gespeicherten Stellung ergibt 0 mm³ Volumendifferenz. FreeCAD bestätigt
jeweils 37 axiale Anlageflächen bei Nullhub, halbem Hub und vollem Hub.
Der freigegebene Ausbau nach oben ist über 29,00 mm bei der kleinen Spritze
und 31,45 mm beim Reservoir geometrisch frei. Alle 21 Modelltests bestehen.

Der lokale Build-Bericht unter `cad/iints-pipette/shared-build-report.json`
bindet CAD-Modelle, Prüfstellungen, Zahnkonturprüfung und Ansichten an die
Quellen. Der frühere Build `iints-pipette-884313dad0d2` dokumentiert die
Doppelspindel vor der Korrektur des axialen Kraftpfads. Der Build
`iints-pipette-7e9015552c0e-r2` dokumentiert die Einzelspindel. Die
[archivierte Quelle der Einzelspindel](../model/history/iints-pipette-7e9015552c0e.shared.json)
ist bytegleich mit Commit `20ee26a` und hat die SHA-256-Prüfsumme
`7e9015552c0e2ab907561686b9f319e280e8135d5897a2a88932793f6aa12d3b`.

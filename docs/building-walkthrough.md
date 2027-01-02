# Gebäude im Browser erkunden

Die [Kamerawand im EG-Foyer](foyer-camera-wall.md) zeigt auswählbare
Modellansichten auf 20 Monitoren an der Aufzugaußenwand. Ein Monitorklick öffnet die
Großansicht. Transporter ohne Kamera beziehungsweise ohne laufenden Player
liefern keine Bilder; reale Streams und Aufzeichnungen sind nicht angebunden.

Die [IEGT-Monitorwand für Arbeitsaufträge](workflows/work-orders.md#monitorwand-im-gebäuderundgang)
liegt im 3. OG auf der Flurseite gegenüber Labor 3.003. In beiden aktuellen
Rundgängen führt der Blickpunkt **IEGT · Monitorwand** zu den
Arbeitsaufträgen und den zugehörigen Routinen.

Die freie Kamera prüft ihre Translation kontinuierlich mit einer als Darstellungsannahme geführten Kugel gegen die nativen Dreiecksflächen, einschließlich der aktuellen Türposen. Sie gleitet an Hindernissen entlang; nicht aufgelöste Kontakte stoppen die Bewegung. Radius, Kontaktabstand und Rechengrenzen stehen einmalig unter `navigation` in `model/building-walkthrough.shared.json`. Das ist keine geprüfte menschliche Körperhülle oder reale Schutzfunktion.

Die benannten kleinen Technikzugänge `N3_023` bis `N3_027` starten auf OG1–OG3 geschlossen. Labor- und Bürotüren starten weiterhin offen. Startzustand und native Referenzpose sind getrennt: Die bestehenden offenen Referenzgeometrien werden nicht geändert. Während Türbewegungen bleibt zusätzlich die geschlossene Durchgangspose für die Kamera gesperrt. Freies Bewegen in den Aufzugschacht ist auch bei fehlender Kabine gesperrt; Einsteigen, Mitfahren und Aussteigen erfolgen über die vorhandenen Aufzugbefehle. Blickpunkt- und Geschosswechsel bleiben ausdrücklich diskrete Ansichtswechsel, keine kollisionsgeprüften Gehwege.

Die beiden Türblätter der Anlieferung in EG-Raum 4 sind aus Stahl. Die
Außentür `D0_004_North` startet geschlossen und schwenkt beim Öffnen nach
außen. Das native CAD zeigt die offene Referenzpose für die beweglichen
Türkörper. Der Rundgang leitet daraus die geschlossene Ruhestellung ab.

Die Blickpunkte für das innere Treppenhaus führen im EG bis zum 2. OG auf
den aufsteigenden Lauf und im 3. OG auf den absteigenden Lauf. Beim Gehen
folgt die Kamera in beiden Richtungen den nativen Trittflächen. Kleine
Höhenänderungen per Q oder E bleiben als Abstand über den Stufen erhalten.

Die unabhängigen Kontaktfälle laufen mit `node tests/check_walkthrough_camera.cjs` oder über `python3 -m unittest discover -s tests -p test_walkthrough_camera.py -v`. Sie prüfen dünne Wände bei großen Schritten, Gleiten, Ecken, Böden, offene und geschlossene bewegte Türen, Dreieckskanten und den Schachtzugang. Neue Browserausgaben benötigen einen eigenen Darstellungsnachweis; diese Funktion qualifiziert weder Türschwenkräume noch Personen- oder Hardwarebetrieb.

`node tests/check_walkthrough_camera_native.cjs <index.html>` prüft zusätzlich die tatsächlichen Türblätter `D3_026`/`D3_027`, die offenen Durchgänge von 3.002/3.003 und einen absichtlich geöffneten Schachtzugang im 3. OG ohne dortige Kabine. Die Schachtsperre wird aus den gemeinsamen Rahmenkörpern abgeleitet. Das Ergebnis wird als `camera-native-contacts.json` neben dem lokalen Export abgelegt.

Über acht Blickpunkte gelangt man direkt in den Doktorandenraum **3.002**,
das Labor **3.003**, zum Mikroskop in **3.007**, in die Küchen **3.008**
und **1.008**, an den **Freiraum / das Atrium**, in den **Kernbereich im 3. OG**
und in den **Seminarraum 10 im EG**. Im Foyer kommt der Blickpunkt
**Kamerawand** hinzu.
Von dort lässt sich die Kamera frei bewegen. Die Flächen stammen aus den
fertigen nativen CAD-Körpern einschließlich ihrer Booleschen Öffnungen;
Raumwände, Fenster und Möbel werden nicht als Ersatzquader nachgezeichnet.
Labor 3.003 liegt jetzt im selben Gebäudebezug wie Flur, Büros und Aufzug.
Die [öffentliche GitHub-Pages-Seite](https://smoe.github.io/DIYLabBot/) bleibt
eine getrennt veröffentlichte Momentaufnahme. Ihr tatsächlicher Quellstand
steht im [Publikationsmanifest](https://smoe.github.io/DIYLabBot/site-manifest.json).
Lokale Erweiterungen werden nach ausdrücklicher Freigabe dorthin übertragen.

## Raumschilder

Der lokale Stand enthält 80 Raumschilder in KG, EG und OG1–OG3: 75 direkt rechts neben der Tür und fünf an der unmittelbar anschließenden rechten Nischenwand. Die bekannten Bezeichnungen stammen aus dem jeweiligen Geschossplan und den vorhandenen, gepinnten Raumzuordnungen, etwa Doktorandenraum, Labor, Mikroskop oder Küche. Die Schildschrift erscheint in Großbuchstaben; die ursprüngliche Bezeichnung und ihre Herkunft bleiben im Interface erhalten. F03-Nummern werden nicht pauschal auf andere Geschosse übertragen, unbekannte Nutzungen nicht erfunden. Ein Schild setzt eine eindeutige, erhaltene direkte Flurtür voraus. Benannte Flächen ohne eine solche Tür stehen unter `unplaced_rooms`; Verbindungstüren zwischen Räumen begründen kein zusätzliches Flurschild.

„Rechts neben der Tür“ gilt vom Flur mit Blick auf die Tür, unabhängig von Planrichtung oder Türanschlag. Die Platzierung berücksichtigt die gesamte Schildplatte samt Schriftstärke, benachbarte Wandstücke, Öffnungen und die modellierten offenen Türblätter; bei Bedarf werden der Türabstand vergrößert oder die Schildbreite reduziert. Eine linke Ausweichposition wird nicht erzeugt. Platte und Schriftstriche sind portable native Geometrie aus derselben Quelle. Der neue vollständige FreeCAD-Aufbau stimmt im strengen Vergleich aller 160 Schildkörper mit der separat erzeugten SolidCraft-Fassung überein; deren unveränderte Geometriebefehle sind für den aktuellen Quellstand ausdrücklich nachgewiesen. Vier zusätzliche, aus der Quelle abgeleitete Prüfblickpunkte im Browser bestätigen die Schilddarstellung. Abmessungen und Positionen bleiben ungemessene Darstellungsannahmen, `signage_qualified` bleibt `false`. Die öffentliche GitHub-Pages-Momentaufnahme wird erst nach gesonderter Freigabe erneuert.

## Erzeugen und öffnen

```bash
python3 scripts/build_building_walkthrough.py --serve
```

Der Aufruf prüft die Quell- und Artefaktpins des nativen FreeCAD-Gebäudemodells
und der L01-Aufstellung. Einen veralteten Gebäudestand baut er unabhängig mit
dem FreeCAD-Adapter neu auf. Für L01 ist ein aktueller geprüfter Build erforderlich;
der Rundgang erzeugt keine neuen Gerätestände. `--no-rebuild` verlangt auch für
das Gebäude einen bereits aktuellen Cache. Das FreeCAD-Werkzeug lässt sich mit
der üblichen `--freecad-python`-Option angeben. Der erste Gebäudeaufbau kann
länger dauern als der anschließende Mesh-/HTML-Export.

SolidCraft lässt sich aus derselben Quelle separat erzeugen und prüfen:

```bash
python3 scripts/build_building_stack.py --backend solidcraft --no-render
```

Die zusätzliche vollständige STEP-XOR-Vergleichsprüfung bei `--backend both`
ist keine Build-Abhängigkeit des Rundgangs. Der Browserbericht benennt die
tatsächlich verwendeten nativen Nachweise und übernimmt keine ausgelassene
Vergleichsprüfung als bestanden.
Mit `--building-report` lässt sich der versionierte FreeCAD-Prüfbericht
ausdrücklich binden, auch wenn ein separater SolidCraft-Aufbau den gemeinsamen
Berichtszeiger anschließend ersetzt.

Die Ausgabe nennt die lokale URL und die dauerhafte Datei
`exports/building-walkthrough/<Revision>/index.html`. Diese HTML-Datei enthält
Geometrie, Bedienelemente und Renderer vollständig und lässt sich auch direkt
in einem Browser mit WebGL 2 öffnen. Es gibt keine CDN- oder Netzwerkbibliothek.
`--serve` stellt sie ausschließlich auf `127.0.0.1:8765` bereit;
`--port` ändert den Port. Vorhandene Revisionen werden erhalten.

## Bedienung

- Die Ortsknöpfe und die Vor-/Zurück-Tasten wechseln zwischen den angebotenen
  Blickpunkten. Die Küchen, der Kernbereich und der Doktorandenraum sind zu Fuß
  erreichbar.
- Im **Seminarraum 10 im EG** spielt die Projektionsfläche das Original
  *Steamboat Willie* (1928) in Endlosschleife. Die Wiedergabe startet stumm
  und pausiert beim Verlassen des Raums. Über die Bedienelemente lässt sich
  der Film pausieren und der Ton einschalten. Die Filmwiedergabe benötigt
  Internetzugang. [Filmquelle bei Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Steamboat_Willie_(1928)_by_Walt_Disney.webm)
- Im Seminarraum lässt sich unter **Fenster im Seminarraum** jeder Flügel
  einzeln auswählen und öffnen oder schließen. Beim Start sind alle Flügel
  geschlossen.
- Der Ortstitel bezeichnet den zuletzt gewählten Blickpunkt; freies Gehen
  schaltet diese Beschriftung nicht automatisch auf den betretenen Raum um.
- **W / ↑** gehen vorwärts, **S / ↓** rückwärts. **← / →** drehen die
  Blickrichtung, wie bei der klassischen Doom-Steuerung.
- **Alt + ← / →** bewegen die Kamera seitwärts (Strafing); auf dem Mac heißt
  die Taste **Option / ⌥**. **A / D** erlauben dieselbe Seitwärtsbewegung direkt.
  Alt kann auch während einer gehaltenen Pfeiltaste gedrückt oder losgelassen
  werden; die Steuerung wechselt unmittelbar zwischen Drehen und Seitwärtsgehen.
- **Ziehen** mit Maus oder Finger ändert weiterhin die Blickrichtung.
- Die innere Treppe zwischen Keller und 3. OG und die äußere Fluchttreppe
  zwischen EG und Dach lassen sich mit den Gehtasten in beide Richtungen
  benutzen. Die Blickpunkte **Treppenhaus · …** stehen vor den fünf
  inneren Durchgängen. Mit **W** oder **↑** gelangt man hinein.
  Die Kamera folgt den modellierten Stufen und Podesten. An den
  Zwischenpodesten in den nächsten Lauf wenden. Die Zugänge zum inneren
  Treppenhaus sind vom Keller bis zum 3. OG offene Durchgänge.
  Die Fluchttreppe ist vom Flur im 1. OG zugänglich. Ihr unterstes Podest
  liegt im verglasten EG-Bereich; dort ist in der aktuellen Geometrie keine
  Tür nach draußen modelliert.
  An der Fluchttreppe können offene Türflügel den Wechsel zwischen zwei
  Läufen versperren. Diese Türflügel vom Podest aus schließen.
- **Q / E** senken beziehungsweise heben die Kamera manuell. **Shift**
  beschleunigt Gehen, Höhenänderungen und Drehen um den Faktor 2,4. Das
  Drehen wird mit den Pfeiltasten und beim Ziehen mit der Maus schneller.
  Beim Mitfahren bleibt die Kamerahöhe an die Aufzugskabine gebunden.
- Die Bildschirmknöpfe verschieben die Kamera auch auf Touchgeräten; zum
  Umschauen ziehen. Die seitlichen Knöpfe sind als „Strafe left/right“ bezeichnet.
- In Eingabefeldern und der Geschossauswahl steuern die Tasten die jeweiligen
  Bedienelemente. **Ctrl / Command**-Tastenkürzel bleiben dem Browser überlassen;
  Fokusverlust oder ein ausgeblendeter Tab beendet gehaltene Kamerabewegungen.
- Die Geschossauswahl ändert die Kamerahöhe im Gebäude. „Return to viewpoint“
  setzt den aktuellen Blickpunkt zurück; Vollbild vergrößert die Ansicht.

Die semantischen Oberflächenfarben der Bedienoberfläche sind von den Farben der
3D-Materialien getrennt. Kleine sichtbare Beschriftungen erreichen auf ihren
Standardhintergründen mindestens 4,5:1 Kontrast; der Fokusrahmen erreicht
mindestens 3:1. Ein Quelltest berechnet diese Verhältnisse direkt aus den
Farbvariablen des HTML-Templates. Die Modellmaterialien und ihre dokumentierten
Darstellungsgrenzen werden dadurch nicht verändert.

Der Weg vom **Doktorandenraum 3.002** führt in den Flur und nach rechts zur
ersten Tür mit dem Schild **3.003 Labor**. Dort
führt `D3_003B` direkt ins ausgestattete Labor. Wer im Flur weiter zur zweiten
Labortür oder zum Aufzug geht, kann außen um die Spitze des geöffneten Blatts
herumgehen. Der Laufwegtest leitet den Umweg aus der nativen Türkante und der
gegenüberliegenden Flurwand ab. Türstellung und Kameraabstand gelten auf
beiden Wegen.

Die Ortsknöpfe sind Blickpunktwechsel, keine berechneten Gehwege. Freie
Verschiebungen verwenden die oben beschriebene Kamerakugel-Prüfung an den
nativen Flächen. Sie ist keine menschliche Körperhülle und kein Nachweis
realer Begehbarkeit. Die Treppennavigation verwendet obere, waagerechte
Flächen der nativen Stufen, Geschossplatten und Dachpodeste. Die Schrittgrenze
von 250 mm dient der Browsernavigation. Fluchtwege, Kopffreiheit und Robotik
erfordern eigene Nachweise. Der Test
`node tests/check_walkthrough_stairs.cjs <index.html>` prüft beide Treppen in
den nativen Dreiecken eines vollständigen Rundgangexports.

## Gemeinsame Gebäudeszene und Laborbindung

[`model/building-walkthrough.shared.json`](../model/building-walkthrough.shared.json)
referenziert die Gebäudekomposition. Deren optionale Quelle
[`model/furnishings/building-laboratories.json`](../model/furnishings/building-laboratories.json)
bindet `Lab3003` an `OG3` / `R3_003`, Eingangswand `W036`, und die gepinnten
L01-Raum- und Layoutdefinitionen. Sie enthält keine kopierten Maße oder
Gerätepositionen. Die Raumkameras
werden aus Raumflächen und tatsächlichen Türöffnungen berechnet. Der
Atriumblick bindet die vorhandene offene Geländerkante an den Flur. Der Blick
in den Kernbereich wird aus seinem offenen Zugang am Flur `C3_021` abgeleitet. Die
Kameraparameter haben explizite mm-, Sekunden- beziehungsweise Gradbezüge.
Der Compiler `scripts/building_walkthrough.py` benötigt kein CAD.

Der Doktorandenraum blickt von der Flurtür zum Fensterende. Der Küchenblick
blickt ebenfalls vom Eingangsbereich zum äußeren Fenster. Die Küche 1.008
fasst im 1. OG die Vorlagenflächen `R3_008A`, `R3_008B` und `R3_009` zusammen;
die frühere hintere Büroabtrennung entfällt dort. Die Tische und die gemeinsam
verschobene Küchenanordnung sind an das Fenster der Quellwand `W005`
gebunden. Der nominale Tisch-/Wandabstand von 100 mm wird einmal mit der
Darstellungseinpassung skaliert. Die Eingangssituation soll den Schrankzugang
frei halten; ein realer Türschwenkweg wird durch den Blickpunkt nicht geprüft.
Raumgröße und Möbeleinpassung bleiben ungemessene Darstellungsannahmen.

Alle acht Blickpunkte verwenden dieselbe Gebäudeszene. Der Laborblick wird
wie die anderen Raumblicke an einer tatsächlichen Eingangstür berechnet.
Vom Doktorandenraum führt die Darstellung über `D3_002N`, den gemeinsamen
Flur und `D3_003A` oder `D3_003B` in das ausgestattete Labor; dafür ist kein
Szenenwechsel nötig. „Labor isoliert anzeigen“ filtert dieselben Körper im
selben Koordinatenrahmen und ergänzt die zugehörige Gebäudehülle von `R3_003`.
Die isolierte Standalone-L01-Fassung für Ablauftests bleibt zusätzlich erhalten.

`scripts/building_laboratories.py` leitet Breite, linke und rechte Tiefe sowie
Fassadenwölbung aus den Innenflächen des Zielraums ab. Jede Wand wird um die
halbe Darstellungswandstärke eingerückt; die Wölbung folgt dem Mittelpunkt der
hinteren Polylinie. Mit diesen unabhängigen Parametern wertet der Compiler die
bestehenden L01-Rezepte erneut aus. Die Transformation folgt der Eingangswand,
der inneren linken Eingangsecke beim Blick zum Fenster und der OG3-Höhe.
Möbel und Geräte behalten Maßstab 1. Das Gebäude liefert Boden, Wände, Türen
und Verglasung; die entsprechenden L01-Hüllrollen werden nicht dupliziert.

Die neue Gebäude-CAD-Fassung enthält die 183 gebundenen Möbel-/Strukturkörper.
Die 18 Geräteinstanzen werden im Browser aus dem vollständigen
Standalone-L01-Layout übernommen. Je Instanz gilt die starre Abbildung
`Gebäude · gebundene Pose · Standalone-Pose⁻¹`. Normalen und Grenzen folgen
derselben Abbildung. Die
[Gebäudebindung](../model/furnishings/building-laboratories.json)
legt die Positionen auf der linken Arbeitsplatte in 3.003 fest. CF01 steht
im Laborbezug bei X = 470 mm, Y = 5.210 mm und 90°, mit dem Deckelscharnier
zur Rückwand in Richtung −X. ArmC steht direkt auf der Platte bei X = 550 mm,
Y = 5.550 mm und −139°. Die beiden 24-Platz-Racks `RackCF` und `RackCF2`
stehen bei X = 340 mm und X = 520 mm, jeweils bei Y = 5.800 mm und 0°.
Die Kassetten sind 140 mm lang. Zwischen ihren Außenkanten liegen in
X-Richtung nominal 40 mm.

Die eigenständige L01-Referenz für Transfertests verwendet eigene Einbauposen
für CF01, ArmC und das erste Rack. Dort steht `RackCF2` bei X = 220 mm und
Y = 4.800 mm. Die Unterbauten von ArmA und ArmB stammen aus der
L01-Layoutquelle. Die Einbauposen in 3.003 bilden die statische Grundlage
für neue Bewegungsnachweise.

TR01 steht beim CF01-Arbeitsplatz im Laborbezug bei X = 930 mm, Y = 5615 mm
und ist auf 270° ausgerichtet. Dadurch liegt der Kassetten-Eckplatz
`B2_Tube01` zur Arbeitsplatte hin. Die Gebäudebindung führt die Dockpose
für die dargestellte TR01-Instanz. Für die frühere Geräteaufstellung wurden
115 diskrete Prüfstellungen für die seitliche Greiferanfahrt, den
Backenschluss und das Freiheben des Gefäßes um 35 mm in FreeCAD geprüft.
Dieser Nachweis setzt eine abgenommene TR01-Transportabdeckung voraus und
erfasst beide Endstellungen des damaligen CF01-Deckels.
Studienkörper `People_*` und Fahrzeugrouten entfallen.
Native Geräte im Gebäude-CAD sind weiterhin fehlende Zielunterstützung.

### L01-Flottenfahrt in Labor 3.003

Im [lokalen Rundgang](#transportauftrag-in-labor-3003) unter **Aufträge → Neuer Auftrag**
eine freie Kennung wie `IEGT.Flotte.01` eingeben und **Labor 3.003 · L01-Flotte**
auswählen. **Auftrag anlegen → Aufträge anzeigen → Protokoll starten** öffnet
die Übersicht in 3.003. Der Lauf beginnt erst mit dem Start des Auftrags.

| Transporter | Beladung | Entladung |
|---|---|---|
| TR01 · Türkis | DNA | CF01 |
| TR02 · Orange | CF01 | QC |
| TR03 · Violett | QC | DNA |

Die drei farbigen Schaltflächen folgen jeweils einem Fahrzeug. Beim Andocken
schwenkt die Kamera zur Übergabe zwischen Rack und Transporter. **Übersicht**
zeigt wieder alle drei Fahrten. Ziehen oder Gehen löst die Kamera. **Pause**
hält alle Beteiligten gemeinsam an. Die Modellzeit läuft mit **1×**. Bei
12 s tragen alle drei Arme ein Gefäß, bei 46 s weicht TR02 aus und bei
74 s wird TR01 bereits entladen. Nach 112,75 s sind alle sechs Übergaben
beendet. **Zum Labor** stellt die übliche Aufstellung wieder her.

Die [Flottenquelle](l01-independent-fleet.md) liefert Fahrzeugbahnen,
Armbewegungen und Gefäßwechsel. Die Übersicht filtert dieselbe Gebäudeszene.
Wegen der kleineren Raumabmessungen gilt während dieses Protokolls eine
eigene Aufstellung im Maßstab 1. Die Arbeitszelle ist um 400 mm zum Eingang
versetzt. Die Mittelinsel folgt ihr auch seitlich um 90 mm. Die Markierung
der Person erscheint innerhalb des Gangs. Für den Aufbau prüft der Export
die vorhandenen L01-Nachweise und an 2.450 Fahrzeugknoten ausgewählte
Abstände zu Möbeln und Raumgrenzen. Ein durchgehender nativer
Kollisionsnachweis für das Gebäude steht aus.

Die Schwenkbereiche von 38 Türen werden für diesen Lauf separat gegen
Bewegungshüllen geprüft. 21 Türen bleiben frei, sieben sind zeitweise
und zehn durchgehend gesperrt. Vor einer belegten Durchfahrt pausiert
die Flotte gemeinsam. Die angezeigte Tür schließen und **Fortsetzen** wählen.
Diese konservative Anzeigeregel ist keine Bremsprüfung.

### Transportauftrag in Labor 3.003

Im lokalen Rundgang wartet TR01 am Dock. Den [Ablauf](../model/lab3003-transport.protocol.json)
verwaltet die [IEGT-Monitorwand](workflows/work-orders.md#monitorwand-im-gebäuderundgang).

1. **Aufträge** und **Neuer Auftrag** öffnen. Eine neue Kennung wie
   `IEGT.Labor.01` eingeben und **Labor 3.003 · TR01 und CF01** auswählen.
2. **Auftrag anlegen** und **Aufträge anzeigen** wählen. Erst **Protokoll
   starten** wechselt zum Dock und beginnt den Lauf.
3. ArmC übergibt die beiden Gefäße an CF01. **CF01 ansehen** zeigt die
   Station aus der Nähe. Nach dem bestätigten Stillstand legt ArmC beide
   Gefäße in ihre ursprünglichen Plätze zurück. Mit aufgesetzter Haube
   fährt TR01 durch das Labor, wendet und dockt wieder an.
4. Unter **Aufträge** lassen sich die vier Schritte verfolgen und offene
   Aufträge abbrechen. Das Journal bleibt beim Neuladen im selben Tab
   erhalten. Eine unterbrochene Wiedergabe startet nicht von selbst.
   Den offenen Auftrag abbrechen und für einen neuen Lauf eine neue Kennung wählen.

Während der Fahrt lassen sich alle 34 Schranktüren in freien Abschnitten
bedienen. 15 sind durchgehend frei. Bei 19 hängt die Freigabe vom Fahrweg ab.
Ist eine dieser Türen vor der nächsten Durchfahrt noch offen, pausiert die
Wiedergabe. Die Tür schließen und **Fahrt fortsetzen** wählen. Die Sperre gilt
auch für eine Tür, die sich gerade bewegt. Sie ist eine Regel der Wiedergabe
und kein Bremsnachweis für ein Fahrzeug.

Für den lokalen Aufbau beider Protokolle werden der bestehende Rundgang,
die darin referenzierte BF01-Ansicht aus dem Pages-Stand und die
[lokalen Bewegungsnachweise](l01-independent-fleet.md#aufbau-und-wiedergabe)
benötigt. Mit `--cf01-only` lässt sich gezielt nur der bisherige
Transportauftrag ohne Flottennachweise einbinden. Das Ausgabeverzeichnis
`site` muss neu sein.

```bash
mkdir -p exports/lab3003-protocol/base
git archive 3846b0c17856d40b1d63bd8bb89906fa04c926b1 | tar -xf - -C exports/lab3003-protocol/base
python3 scripts/build_lab3003_protocol_walkthrough.py \
  --base exports/lab3003-protocol/base --output exports/lab3003-protocol/site
python3 -m http.server 8080 --bind 127.0.0.1 --directory exports/lab3003-protocol/site
```

Im Browser `http://127.0.0.1:8080/index.html` öffnen. Der Auftrag nutzt
einen lokalen Browser-Worker. Beide Ansichten teilen das Auftragsjournal
im selben Tab. Die separate BF01-Ansicht behält ihre Flottensteuerung.
Der Aufbau prüft die Stationsfolge gegen die archivierte gemeinsame
Aufstellung von ArmC und CF01. Der Bericht `protocol-build-report.json`
trennt die Quellenstände und enthält die Türprüfungen. Der WebGL-Test
`tests/check_lab3003_protocol_browser.cjs` verwendet eine gesteuerte
Wiedergabeuhr und das echte Browser-Journal. Ablauf und Bestätigungen sind
synthetisch. Es gibt keine neue native Bahnprüfung oder Geräteausführung.

### Frühere CF01-Demo nach der TR01-Runde

Nach der gespielten Rückkehr von TR01 startet die frühere Laborvorschau einmalig den
synthetischen CF01-Zyklus. Die Probenauswahl bindet zwei mitgeführte Tubes an
gegenüberliegende Rotorplätze. Das Modell beobachtet die Abnahme der Haube,
die Übergabe, beide Rotorsitze, den freien Arbeitsbereich und die
Deckelverriegelung, bevor der vorhandene CF01-Simulator den Schleuderlauf
freigibt. Ein Sprung mit dem Zeitregler ans Fahrtende löst den Zyklus nicht
aus. Nach dem Bremsen zeigt der Rundgang den bestätigten Stillstand und die
gehaltene Parkbremse. „CF01 ansehen“ wechselt zur Stationsansicht. Der
Rotorschnitt lässt den verriegelten Deckel optisch aus, und die Statuszeile
zeigt Drehzahl und Wiedergabefaktor.

Die Übergaben sind synthetische Bestätigungen. In dieser Aufstellung hat
ArmC zwischen Schulter und Handgelenk 375 mm Reichweite. Die ausgerichtete
Einsetzpose verlangte bei der damaligen Greiferbindung rund 407 mm.
Die Vorschau animiert die CF01-Mechanik. Eine räumliche Arm- und
Gefäßbahn bis zum Rotorsitz sowie Hardwarebetrieb bleiben offen.

### Langarm am TR01-Dock

Die separate Vorschau bindet ArmC in Labor 3.003 an die
[280/250-mm-Variante](../model/lab3003-armc-variant.shared.json) des
CF01-Arbeitsplatzes. Der Armfuß und die sechs CAD-Referenzwinkel folgen der
Gebäudeaufstellung. Der native Generator leitet alle Armkörper
und die Rundgang-Meshes aus der Variante ab. Die Vorschau zeigt den Arm
mit den neu abgeleiteten Kameraposen und TR01 am Dock in Parkstellung.

Die Einsetzprüfung mit den vorhandenen Greiferbacken sperrt den direkten
Transfer in die Sitze 1 und 7. In der ausgerichteten Endpose liegt bei
jedem Drehwinkel mindestens eine Backe teilweise im Rotorkörper. Der
[Quellgeometrieprüfer](../scripts/check_lab3003_cf01_seat.py) berechnet
hierfür eine positive untere Schranke der Überdeckung. Für die frühere
Aufstellung bestätigte die lokale FreeCAD-Prüfung den Weg über den
ausgefahrenen CF01-Stößel. Der Stößel trägt das Gefäß 16 mm über dem Sitz und der
Schacht führt es beim Absenken. Der separate
[synthetische Übergabevertrag](../model/cf01-empty-seat-handoff.protocol.json)
erlaubt das Ausfahren nur am leeren, indexierten und gesicherten Rotorplatz
bei vollständig geöffnetem Deckel. Das Absenken benötigt eine bestätigte
Ablage und einen freien Arbeitsbereich. CF01 schließt erst nach bestätigtem
Sitz und nach dem Parken des Stößels.

Der [Arm-Bahncompiler](../scripts/build_lab3003_cf01_arm_program.py) leitet
Arm- und Backenkurven aus der
[Bahnquelle](../model/lab3003-cf01-arm-route.motion.json) ab. Der
[native Prüfer](../scripts/check_lab3003_cf01_transfer_freecad.py) prüft
die exakten exportierten Kurven mit dem vorhandenen Greifer und den
tatsächlichen Kassettenkörpern. Der
[Rundgangexport](../scripts/build_lab3003_cf01_transfer_walkthrough.py)
braucht einen passenden vollständigen Bericht für beide Armfahrten und
die lokale Stößelbewegung. Die Dock-Vorschau startet mit bestätigter
simulierter Haubenabnahme. Ein Gefäß behält seinen Körper vom Dock über
Greifer und Stößel bis in den Rotor. Die Anzeige weist Modellzeit und
Wiedergabefaktor getrennt aus.

### Indexieren bei geöffnetem Deckel

Der [lokale Stationsablauf](../scripts/lab3003_cf01_cycle.py) nutzt zwischen
den beiden Beladungen sowie zwischen den beiden Entnahmen den separaten
[Befehl zum Indexieren bei geöffnetem Deckel](../model/cf01-open-lid-index.protocol.json).
Der Deckel bleibt während dieser Schritte vollständig geöffnet und
gehalten. Die Simulation verlangt bestätigten Stillstand, einen freien
Arbeitsbereich, den geparkten Stößel und eine Belegung, die mit der
Probenzuordnung übereinstimmt. Erst der bestätigte Rotorindex und die
gehaltene Parkbremse geben die nächste Übergabe frei. Der Schleuderlauf
beginnt bei geschlossenem und verriegeltem Deckel.

Für die Vorschau mit offener Indexierung braucht der Export einen nativen
Nachweis der Rotorbewegungen mit der jeweiligen Belegung, dem geöffneten
Deckel und der dazu geprüften Grundpose des Arms.

### Rückgabe an TR01 und Wende im Gang

Die Bahnquelle definiert eine angewinkelte Grundstellung zwischen den
Übergaben. In der früher geprüften Aufstellung erreichte der Greifer sie
nach dem Ausfahren entlang der Rotorsitzachse auf einem kurzen Bogen am
offenen Deckel vorbei. Die numerisch abgetastete Kopfstrecke betrug dafür
rund 470 mm in rund 12 s Modellzeit je Tube. Zuvor lag sie bei rund 1.880 mm
in rund 58 s. Die beladene Bahn benötigte rund 21 s bis zur Stößelablage.
Die Gelenk- und Gefäßgrenzen sind in der Bahnquelle referenziert.

Nach dem bestätigten Stillstand bringt ArmC die Tubes in umgekehrter
Reihenfolge in ihre ursprünglichen Kassettenplätze zurück. Der native
Prüfer prüft dazu die exakte Zeitumkehr von Arm und Greifer bei derselben
Belegung und denselben mechanischen Zuständen an den Übergaben. Nach
Rückgabe beider Tubes und simulierter Bestätigung der Haube fährt TR01
automatisch los. Der [Rundlauf](../model/lab3003-tr01-return-lap.motion.json)
enthält eine 180°-Drehung im Gang. Am selben Dock steht TR01 anschließend
entgegengesetzt, sodass die bearbeiteten Tubes auf der anderen Seite der
Dockpose stehen. Der Export prüft die zugehörigen Nachweise für Armfahrt,
Fahrzeugabstand und Bodenunterstützung vor dem Einbetten.

Im Rundgang starten der Kühlschrank und der Gefrierschrank im Labor sowie
beide Küchenkühlschränke geschlossen. Das gilt auch für die TR01-Runde und
ihre Kombination mit CF01 und Gebäudeflotte. Die ältere native TR01-Prüfstellung
zeigt die Laborkühlschranktür geöffnet. Der Aufbau prüft deshalb den gesamten
Schwenkbereich von Blatt, Griff und Haltern gegen die Bewegungshüllen des
jeweiligen Laborprogramms, bevor er die geschlossene Stellung übernimmt.
Ihre Türen lassen sich per Klick oder
Leertaste öffnen und schließen. Beim Gefrierschrank muss die Außentür offen
sein, bevor eine Schublade herausgezogen wird. Vor dem Schließen der Tür
müssen die Schubladen wieder eingeschoben sein. Der Browser verwendet dafür
die vorhandenen Gerätegelenke und rechnet vom nativen Referenzzustand aus.

Die Fassadenpolylinie und die quadratische L01-Näherung stimmen nicht exakt
überein. Ihr Bericht berechnet die maximale lokale Y-Differenz einschließlich der
Extremstellen jedes Segmentes analytisch; aktuell sind es rund 52
Darstellungs-mm. Die Möbelprüfung verwendet ausdrücklich die halbe
Wandstärke als Toleranz. Die aus L01 übernommene Betonstütze ist nicht im
F03-Plan belegt und bleibt eine offene Eigentümerentscheidung. Dasselbe gilt
für die praktische Eignung des nur rund 904 mm breiten Fensterdurchgangs.
Aufmaß, reale Kollisionsfreiheit und `lab_to_building_registered` bleiben
ungeprüft beziehungsweise `false`.

Die drei Hocker sind über feste Bruchteile ihrer Fensterbankabschnitte an
deren tatsächliche Vorderkante gebunden. X und Y verwenden dieselbe
Interpolation; damit bleiben die nativen FreeCAD-Ausdrücke linear. Alle
Standardkörper, Operationen, Rahmen und Gelenke bleiben numerisch gegenüber
der bisherigen L01-Fassung erhalten. Der separate abgeleitete
`l01-default-equivalence.json` weist diese Prüfung samt Toleranz aus.

Das Gebäude-Interface führt benannte Laborarbeitsflächen, Rackplätze aus den
vorhandenen Kassettenteilen und die Tischplatten der Büro-Desktoprezepte im
Gebäudebezug. Der Türgraph liefert die Verbindung Büro–Flur–Labor getrennt von
der Geometrie. Das sind Voraussetzungen für spätere Materialtransfers; T2/T3,
logische Endpunkte und Transporterbahnen werden dadurch nicht angebunden.

In den Doktorandenbüros **1.002, 2.002 und 3.002** bilden die Arbeitsplatten
an beiden Längsseiten und am Fenster ein U mit vier Arbeitsplätzen. Wer vom
Flur zum Fenster blickt, sieht links die Tür zum jeweiligen Labor **.001**.
In 3.002 ist sie verglast, in 1.002 und 2.002 hat sie ein Rundfenster.
Rechts verläuft die Wand zu **.003** durchgehend. Der Erste-Hilfe-Kasten
hängt innen rechts neben der Flurtür. Die [Möblierungsdokumentation](building-furnishings.md)
beschreibt die gemeinsame Anordnung und die Prüfung der Türbewegungen.

Der [Kernbereich am Atrium](atrium-seating.md) liegt in der unnummerierten
Fläche `NorthCore`, gegenüber von 3.002 auf der anderen Seite des Atriums.
Er enthält im 1., 2. und 3. OG jeweils einen weißen elliptischen Tisch mit vier
Stühlen. Zugang und Geländer beziehen sich auf `W063` und `W065`.
Die Toilettenseite `R3_011` / `R3_012` / `CoreGap` bleibt wie gezeichnet;
die frühere Platzierung dort wurde zurückgenommen. Die Küche 1.008 bleibt auf
der Küchenseite des Gebäudes und wird innerhalb ihres erweiterten Raumbereichs
zum Außenfenster ausgerichtet. EG und Keller erhalten keine weiteren Sitzgruppen.

## GitHub-README und Bereitstellung

Das anklickbare Vorschaubild im [README](../README.md#interaktiver-gebäuderundgang)
öffnet den [öffentlichen Rundgang](https://smoe.github.io/DIYLabBot/).
Direkt im README führt GitHub ihren Renderer nicht aus:
Die [GFM-Regeln](https://github.github.com/gfm/#disallowed-raw-html-extension-)
filtern unter anderem `script` und `iframe`. Ein öffentlicher Rundgang benötigt
deshalb eine separat gehostete HTML-Datei. [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages)
kann die statische Datei samt JavaScript bereitstellen. Der erste Aufruf lädt
etwa 37 MB; ein Browser mit WebGL 2 ist erforderlich. Der lokale
`127.0.0.1`-Link bleibt ausschließlich auf dem Rechner des lokalen Servers erreichbar.

Die Veröffentlichung verwendet den separaten Branch `gh-pages` mit dessen
Wurzelverzeichnis als Pages-Quelle. Dort liegen die unveränderte geprüfte
`index.html`, `.nojekyll` und eine abgeleitete `site-manifest.json` mit
Quellrevision, HTML-Prüfsumme und Bezug auf den Browsernachweis. Die
Konstruktionsquellen bleiben auf `master`; der Veröffentlichungsbranch enthält
eine erzeugte Momentaufnahme und keine zweite führende Modellquelle.

Zur Aktualisierung den Rundgang wie oben neu erzeugen und mit der unten
genannten Browserprüfung prüfen. Anschließend in einer separaten Arbeitskopie
von `gh-pages` die HTML-Datei und das Publikationsmanifest ersetzen und
committen. Erst nach ausdrücklicher Freigabe normal nach `origin/gh-pages` pushen. Der Push löst die Pages-Bereitstellung
aus. Erst nach erfolgreichem Deployment die öffentliche Seite prüfen; ein
lokaler Export allein veröffentlicht nichts. Andere Änderungen an `master`
erneuern den veröffentlichten Rundgang nicht automatisch.

Vor und nach einer Veröffentlichung prüft der folgende Befehl HTML-Prüfsumme,
Quellenpins, aktuelle Objektbindungen und vollständige Gebäude-Körperabdeckung:

```sh
python3 scripts/check_walkthrough_publication.py /pfad/zur/gh-pages-arbeitskopie
python3 scripts/check_walkthrough_publication.py https://smoe.github.io/DIYLabBot/
```

Er weist auch eine intern korrekt signierte, aber veraltete Momentaufnahme
zurück. Die GitHub-Actions-Prüfung `Walkthrough regressions` führt die
Quell-, Arbeitsplatz-, Artikulations- und Publikationsvertragstests bei
relevanten Änderungen aus. Die tatsächliche Browserbedienung bleibt eine
separate Prüfung des erzeugten nativen Rundgangs mit
`tests/check_building_walkthrough.cjs`; die Quellenprüfung allein belegt keine
erfolgreiche Pages-Bereitstellung.

Die CI installiert die Schema-Prüfer aus
`requirements/walkthrough-test.lock` mit verpflichtenden Paketprüfsummen.
Sie erzeugt die vollständige L01-Aufstellung mit dem unabhängigen FreeCAD-Backend
neu, bevor sie Rackplatzrahmen gegen die nativen Gefäßmittelpunkte und Basis-Z-Werte
prüft. Die Linux-Laufzeit ist die offizielle
[FreeCAD-1.1.4-AppImage](https://github.com/FreeCAD/FreeCAD/releases/tag/1.1.4) mit fester
SHA-256-Prüfsumme; sie wird ohne FUSE entpackt. Ein fehlendes Paket, ein fehlender
oder veralteter nativer Bericht und ein unerwarteter Test-Skip lassen den Job
fehlschlagen. Die lokalen optionalen Testaufrufe behalten ihr bisheriges Verhalten.

Der strenge Teststarter lässt sich auch lokal verwenden:

```sh
python3 -m pip install --require-hashes -r requirements/walkthrough-test.lock
python3 scripts/build_lab_layout.py --backend freecad
python3 scripts/check_walkthrough_regressions.py --pattern test_building_laboratories.py --report exports/ci/walkthrough/building_laboratories.json
```

CI-Artefakte halten Testzahlen, den nativen Bericht, die geometrische Auswertung
und die erzeugte FCStd-Datei sieben Tage fest. Der neue Aufbau belegt FreeCAD
und die jeweils ausgeführten geometrischen Prüfungen; ein CAD-Vergleich mit
SolidCraft, WebGL-/Browserbedienung, öffentliche HTTPS-Bereitstellung, reale
Begehbarkeit, Hardware und Sicherheit bleiben separate Nachweise. Dieser Job
veröffentlicht weder neue README-Medien noch einen neuen Pages-Rundgang.

## Nachweise

**Integration mit dem aktuellen `master` am 16. November 2026:**
Der neu erzeugte FreeCAD-Stand `building-stack-0dfc62c4a318` besteht mit
2.362 geschlossenen Körpern, 509 Geometrieprüfungen und 16 Höhenprüfungen.
Er erhält die inzwischen ergänzten Büro-PCs, Küchengeräte und Treppengeländer.
Die Aufstellung `lab-layout-l01-953a32f28782` verwendet die aktuellen
Armkameras und besteht beide CADs mit 884 Körpern. Sämtliche Aufstellungs-,
Zugangs- und Kollisionsprüfungen sowie die 33 Routenstichproben bestehen.
Auch die vorher mangels aktuellen Berichts ausgelassene Rackplatzprüfung
besteht nach diesem Aufbau; alle 154 gezielten Quelltests sind damit geprüft.
Die Quellenprüfung für Pages erfasst zusätzlich zur Gebäudehülle alle
17 gebundenen Geräte, drei Arm-Unterbauten und den Labor-/Aufzugvertrag.
Der daraus erzeugte Rundgang `building-walkthrough-177026299fe0` enthält
3.045 native Körpergruppen und 730.771 Dreiecke in einem Gebäudebezug.
Die vollständige Chrome-/Metal-Prüfung besteht alle fünf Blickpunkte, den
öffentlichen Büro–Flur–Labor-Weg, Laborfilter, Schranktür und Hockerlift sowie
die Aufzug-Rundfahrt einschließlich Kameramitnahme und Ausstiegsregeln.
Auch Kühlschrank, Mikrowelle und die vollständigen 13 PC-Instanzen bleiben
geprüft. `browser-evidence.json` bindet den Rohbericht, HTML, Prüfsystem und
17 Bildschirmbilder. Die drei betroffenen Galerierecords wurden erneuert;
das Bildbudget beträgt 3.957.511 Bytes. Der bereits auf `master` vorhandene
globale Galeriefehler wegen historischer Robot-Abhängigkeiten bleibt offen.

**Ursprünglicher Prüfstand der Labor-/Aufzugerweiterung in `1bf1d77`:**
`building-stack-2b9b9a5b1e10-r2` besteht den nativen FreeCAD-Aufbau mit 2.121
geschlossenen Körpern, 452 Geometrieprüfungen und 16 Höhenprüfungen. Der
Standalone-Raum `lab-room-l01-8827f0e318a4` besteht fünf Varianten in beiden
CADs sowie drei native Parameteränderungen; die STEP-Volumendifferenz ist 0.
Die vollständige Aufstellung `lab-layout-l01-991a9ba9534d` besteht beide CADs
mit 878 FreeCAD-Körpern und den bisherigen Aufstellungsprüfungen.

Der Rundgang `building-walkthrough-d0fca19566f3` enthält 2.798 native
Körpergruppen und 727.735 Dreiecke in einem Gebäudebezug. Alle 17 Geräte und
drei Arm-Unterbauten sind vollständig übernommen. Die native Begrenzungsprüfung
der Geräte bleibt innerhalb des Zielraums; der kleinste Abstand beträgt 20 mm.
Die 72 Rackplatzrahmen stimmen mit den nativen Tube-Mittelpunkten und Basis-Z-
Werten überein. Die numerische Standard-L01-Abweichung liegt unter `1e-9` mm.
Die vollständige Prüfung in Chrome 157 mit dem Metal-Backend des lokalen Macs
besteht. Sie führt über öffentliche Tasten vom Büro durch den Flur ins Labor,
prüft den Kameraverlauf gegen native Bodenflächen und beide Türöffnungen und
bedient eine Schranktür sowie den 200-mm-Hockerlift. Laborfilter, Kühlschrank,
mobile Oberfläche und Fehleranzeige bestehen ebenfalls. Der Aufzug besteht
die zeitgeführte Fahrt OG3–EG–OG3 einschließlich Zwischenbild mit absoluter
Kameramitnahme, `rejected_busy` und der Ausstiegsregeln für EG, OG und KG.
`browser-check.json` enthält den Rohbericht; `browser-evidence.json` bindet
dessen unveränderte Bytes, HTML, ausgeführtes Prüfsystem und 15 geprüfte Bilder.

Ein neuer vollständiger SolidCraft-Gebäudeaufbau wurde für diese Erweiterung
ausgelassen; der unabhängige SolidCraft-Nachweis gilt hier für Standalone-L01.
Historische Medien und die folgenden Berichte bleiben ihren eigenen Revisionen
zugeordnet und belegen diese Erweiterung nicht.

143 gezielte Offline-Prüfungen einschließlich der neuen Schemas bestehen ohne
Überspringen. Der zusätzlich ausgeführte Gesamtlauf umfasst 2.340 Tests und
ist nicht vollständig grün. Nach gezielten Wiederholungen mit den gesperrten
Testabhängigkeiten, vollständigen Geräte-Cachedateien und lokalen Netzwerkrechten
verbleiben drei bereits auf der Ausgangsbasis fehlschlagende historische
Medienprüfungen, eine dort ebenfalls fehlerhafte synthetische Flur-Fixture und
drei Testklassen ohne aktuellen nativen Verkehrs-/Übergabenachweis. Deren alte
Quellpins werden nicht als neuer Nachweis umgeschrieben. Neue Transportbahnen
und deren Nachweiskette sind separate Folgearbeit. Netzwerk-/SDK-Prüfungen,
die im Gesamtlauf übersprungen wurden, gelten weiterhin nicht als bestanden.

Die bestätigte Lage im Kernbereich und die erweiterte Küche am Fenster sind
im Export `building-walkthrough-987112e02766` an den vollständig geprüften
FreeCAD-Stand `building-stack-ecc15e1b9dd9` gebunden. Alle fünf Blickpunkte,
Bewegungssteuerung, mobile Darstellung und Fehleranzeige bestehen die neue
Chrome-Prüfung. Deren Mesh-Prüfung bestätigt zusätzlich die Sitzgruppe innerhalb
von `NorthCore`, die weiße Tischplatte, erhaltene Toilettenwände/-türen,
entfernte OG1-Küchenpartitionen und das nur in OG1 ergänzte Außenfenster.
Die älteren Rundgänge der Stände
`5406a30fc113` / `6dbc248fae3b` zeigen die zurückgenommene falsche Platzierung
auf der Toilettenseite und sind kein Nachweis für diese Korrektur.

Der Exporter `scripts/export_building_walkthrough_freecad.py` liest die finalen
nativen BRep-Flächen. Der Build-Bericht bindet Quellen, native Artefakte,
Tessellationstoleranzen, sämtliche Körper-IDs, Dreiecksanzahlen und die
Float32-Konvertierungsabweichung. In älteren Exporten lag der blaue
`ConceptExchange`-Marker als eigener Körper im Atrium. Die aktuelle
Gebäudequelle erzeugt diesen Körper nicht mehr. Die Dachverglasung und die
Geländer am Atrium sind weiterhin Teil der Gebäudegeometrie.

Die Rundgangquelle setzt die beiden semantischen Wandrollen
`concept_storey_wall` und `circulation_wall_bridge` für Innenansichten auf
deckend. Ihre native CAD-Darstellung ist für Außenübersichten transparent.
Die ursprünglichen Materialwerte bleiben im Mesh erhalten; Glas und alle
anderen Materialien behalten ihre native Transparenz.

```bash
python3 -m unittest discover -s tests -p 'test_building_walkthrough*.py' -v
node tests/check_building_walkthrough.cjs exports/building-walkthrough/<Revision>/index.html
```

Für die lokale Mac-Prüfung lässt sich mit
`SOLIDCRAFTBOT_WALKTHROUGH_GPU=metal` die tatsächliche Grafikbeschleunigung
verwenden. Ohne Auswahl bleibt die portable Softwaredarstellung eingestellt;
der Bericht nennt das tatsächlich verwendete Backend.

Die Browserprüfung erzeugt neben dem HTML einen separaten `browser-check.json`
und Screenshots der Blickpunkte. Sie prüft tatsächliches WebGL-Zeichnen,
Tastatur-/Zeigerbedienung, die Geschossauswahl, die mobile Ansicht und die
Fehleranzeige. Der CAD-/HTML-Build allein ist noch kein Browsernachweis.
Statische Geometrie, Browserbedienung und reale Begehbarkeit bleiben getrennte
Nachweise; der Rundgang qualifiziert keine Fluchtwege oder Roboterbewegungen.

Die Doom-artige Kamerasteuerung besitzt außerdem eine gezielte Browserprüfung:

```bash
node tests/check_walkthrough_controls_browser.cjs exports/building-walkthrough/<Revision>/index.html
```

Für die Prüfung der öffentlichen Seite kann nach dem lokalen HTML, dem
Playwright-Modul, dem Chrome-Pfad und dem Ausgabeordner zusätzlich eine
HTTPS-URL übergeben werden. Der Test öffnet dann diese Seite tatsächlich im
Browser und vergleicht ihre Antwortbytes mit dem geprüften lokalen HTML.

Die Prüfung erfasst Drehen, Seitwärtsgehen, während des Haltens wechselnde Modifikatortasten,
unabhängiges Loslassen mehrerer Tasten, Eingabefokus, Browserkurzbefehle und die
Kamerabindung im Aufzug an der tatsächlichen exportierten Szene.
`browser-controls-report.json` und ein Screenshot entstehen im ignorierten
Exportverzeichnis. Ein kurzer Test mit realen Animationsframes wird durch
kontrollierte Browser-Testzeit ergänzt; daraus folgt kein Echtzeit-Leistungsnachweis.
Eine vom Testbrowser nicht herstellbare Tab-Ausblendung wird ausdrücklich als
ungeprüft ausgewiesen. Diese Bedienprüfung ersetzt keine vollständige erneute
Geometrie-, Kollisions-, Aufzugs- oder Sicherheitsqualifikation.

## Typweite Möbelbefehle

Bewegliche Türen werden direkt im 3D-Bild bedient: **mit der Maus auf das
Türblatt oder den Griff klicken**, um sie zu öffnen oder zu schließen.
Alternativ vor die Tür gehen, die Öffnung mit dem Fadenkreuz ansehen und
**Leertaste** drücken. Die Leertaste bedient auch eine bereits offene Tür
an ihrer ursprünglichen Öffnung. Es gibt keine Objekt-Tastenzeile mehr.
Ziehen mit der Maus dreht weiterhin nur die Kamera; Halten der Leertaste
löst keinen wiederholten Wechsel aus. Normale Bedienelemente wie die
Geschossauswahl behalten ihre Tastaturbedienung.

Ein Hinweis am Fadenkreuz zeigt das erreichbare Objekt, seinen Zustand und
die nächste Aktion. Die Reichweite beträgt zunächst **2.500 Darstellungs-mm**
und ist als ungemessene Annahme in der Rundgangquelle gebunden. Auswahl und
Verdeckung werden an den tatsächlichen nativen Dreiecksflächen geprüft,
auch an gedrehten Türblättern. Eine nähere sichtbare Wand blockiert die
Bedienung dahinter. Dies ist eine visuelle Interaktionsprüfung, keine
Kollisions- oder Wegefreigabe.

Die gemeinsame Auswahlroutine `scripts/walkthrough_interaction.js` unterstützt
alle im Rundgang deklarierten beweglichen Objekte und wird ohne externe
Bibliothek in das eigenständige HTML eingebettet. Alle platzierten Instanzen
eines artikulierten Sozialmöbeltyps (einschließlich Kühlschrank und Mikrowelle
1.008) erhalten ihre Bedienung automatisch aus
`model/furniture/social.articulations.json`. Im Labor stammen die 31
Schranktürgelenke und drei Hockerlifte direkt aus den gebundenen Möbelrezepten.
Die Hockerlifte verwenden prismatische Gelenke und die typspezifischen
Heben-/Senken-Befehle. Auch alle vorhandenen Raumtüren der Gebäudehülle lassen
sich öffnen und schließen, einschließlich der Stahltüren im Keller. Blatt,
Guckfenster und Ringe bewegen sich gemeinsam um den vorhandenen Anschlag.
Die [Geräte- und Aufzugbedienung](building-walkthrough.md#merged-walkthrough-mechanisms) ergänzt Gefrierschubladen,
Abzug, Qubit, NanoDrop und automatisch betätigte Aufzugtüren. Die Kamera-Hilfe `viewObject` bleibt
nur in der Test-API und hat keine Taste in der Oberfläche.

Blickpunkt- und Geschosswechsel sowie der Laborfilter erhalten die
Türstellung während dieser Sitzung; ein Neuladen setzt die Referenzstellung.

Tür und Griff drehen gemeinsam, der vorhandene Pinguin, seine Tasse,
Innenböden und Kühlschrankhülle bleiben unverändert. Ein Objektbefehl gibt
`accepted`, `already_in_state`, `rejected_busy` oder `unknown_target` zurück.
Während einer Bewegung werden weitere Bewegungsbefehle abgewiesen. Es gibt
keine Warteschlange oder automatische Umplanung.

Die zusätzliche Quelle `model/furniture/social.articulations.json` referenziert
den Möbelkatalog und benennt Teile und Scharnierkante ohne
kopierte Abmessungen. `scripts/furniture_articulation.py` leitet den Rahmen aus
der platzierten Tür-Prismenoperation ab. Beschriftungen, Zustandsnamen und Darstellparameter stehen auf Typ- oder
Artikulationsebene, ohne Eintrag je Möbelinstanz. Die Objektkennung bleibt
`<Raum>.<Instanz>.<Gelenk>`; `Kitchen1008.Fridge.Door` behält seine Kennung und
Bedienung. Quellgeometrie, bewegte Körper und die Weltachsen werden gemeinsam
geprüft, bevor das Objekt in den Renderer gelangt.

Die Scharnierkante bei lokal kleinstem X und größtem Y entspricht einem
rechten Anschlag beim Blick von vorn auf die Tür; diese Seite ist weiterhin
eine Darstellungsannahme. Dasselbe gilt für **90 Grad**, **1,2 Sekunden** und
**2.000 mm Blickabstand** im Gebäudedarstellungsrahmen. Die zunächst gewählten
900 mm ließen aus stehender Augenhöhe hauptsächlich den Fachboden erkennen;
3.000 mm lägen außerhalb der Küchenflächen und werden vom Compiler abgewiesen.
2.000 mm liegen innerhalb der Küche. Der mittlere Fachboden verdeckt weiterhin
Teile des Pinguins, insbesondere den Kopf. Die Pixelprüfung verwendet einen
festen Punkt auf der schwarzen unteren Körperflanke und vergleicht dort die
helle geschlossene Tür mit dem geöffnet sichtbaren dunklen Körper. Für einen
niedrigeren freien Blick kann die vorhandene Kamerasteuerung Q verwendet werden.

Die Browserbewegung nutzt absolute Zeit und das weiche Profil
`10u³ − 15u⁴ + 6u⁵`. Bei reduzierter Bewegung wird direkt die Endstellung
angezeigt. Ein verborgener Tab verlängert die modellierte Bewegung nicht.
Positionen und Normalen der vorhandenen Meshgruppen werden gemeinsam
gedreht beziehungsweise bei prismatischen Gelenken verschoben;
bei der Referenzstellung ist die Modellmatrix exakt die Einheitsmatrix.

Nur der Browser besitzt diese Artikulation. FreeCAD und SolidCraft enthalten
weiter die **geschlossene Referenzstellung**, keine nativen Gebäudegelenke.
Reale Scharniere, vollständige Sichtbarkeit aus jeder Perspektive, Kollisionen,
Schwenkraum und Roboterbefehle sind damit nicht qualifiziert. Die
Gebäude-Raumtürblätter bleiben statisch. Für diese erste Erweiterung werden keine Daten gespeichert
und keine Hardware-, ROS- oder SiLA-Befehle verschickt.

Die vorhandenen Möbelbilder und ihre ursprüngliche Provenienz bleiben erhalten.
`docs/building-furnishings-media-compatibility.json` bindet die eng begrenzten
Änderungen der Browserquellen an die unveränderten Kameras und Bildbytes.
Dieser Kompatibilitätsnachweis ist weder ein erneutes Rendern der historischen
Bilder noch eine zusätzliche CAD- oder Bewegungsqualifikation. Die neuen
Objektbefehle werden davon getrennt mit der tatsächlichen Browserprüfung geprüft.
Die [aktuelle Möbelgalerie](building-furnishings.md#bildnachweise-der-möbelgalerie)
führt eigene Bildnachweise aus einem späteren geprüften Rundgangexport.


## Aufzug benutzen

Der Aufzug bleibt eine einzelne Kabine der vorhandenen Quelle `BuildingLift`.
Am aktiven Geschossrahmen und am modellierten Ruftaster ruft ein Klick oder
die Leertaste die Kabine. Nach vollständiger Türöffnung kann man mit den
normalen Bewegungstasten hinein- und wieder hinausgehen. Die Kameraposition
bleibt beim Überqueren der Schwelle erhalten. Das Overlay bietet ergänzend
Ruf, Geschosswahl und die bisherigen direkten Ein-/Ausstiegshilfen.
Die fünf physischen Kabinentasten tragen K, E, 1, 2, 3 und sind anklickbar.
Sie sitzen zusammen mit der Anzeige auf der rechten Seitenwand, wenn man
vom Obergeschoss aus eintritt, nahe diesem Eingang. Der obere Handlauf
endet mit 50 mm angenommenem Freiraum vor der Tafel; der untere läuft darunter
weiter. Eine rote LED-Matrix in der Kabine und je eine an jedem aktiven
Zugang zeigen synchron das der aktuellen Kabinenhöhe nächstgelegene
Geschoss. Schachttaster und Anzeigen bleiben am Gebäude, die Kabinentafel
fährt mit. Die Dimensionen bleiben ausdrücklich Darstellungsannahmen.
Im EG öffnen bei Ankunft beide Kabinen- und beide Schachttüren, unabhängig
davon, von welcher Seite die Kabine gerufen wurde. Das KG hat einen inneren
Ausgang und die Obergeschosse je einen äußeren. Halte, Höhen und aktive Seiten stammen aus
`interface.circulation.elevator`, nicht aus einer zweiten Geschossliste.

Die Kabine und die eingestiegene Kamera bewegen sich gemeinsam. Die Kamera
wird nach jeder Objektaktualisierung absolut an den Kabinenzustand gebunden;
es werden keine kleinen Höhenänderungen aufsummiert. In der geöffneten,
angedockten Kabine ist horizontales Gehen möglich. Während Türbewegung und
Fahrt bleibt Translation gesperrt; Umschauen bleibt möglich. Q/E, freie
Geschossauswahl, Ortsknöpfe und Laborisolation bleiben an Bord gesperrt.
Gehen über die aktive Ausgangsschwelle löst die Kamerabindung. Der Schacht
bleibt außerhalb der angedockten Kabine und ihrer offenen Türöffnung
gesperrt. Eine belegte Türschwelle verhindert den Fahrbefehl. Weitere Befehle während
einer Fahrt liefern `rejected_busy`; es gibt keine automatische Warteschlange.

Die Weglänge bestimmt die Dauer. Mit dem glatten Profil
`10u³ − 15u⁴ + 6u⁵` und der deklarierten Spitzen-Geschwindigkeitsannahme von
1.200 Darstellungs-mm/s gilt `Dauer = 1,875 · Weg / Geschwindigkeit`.
Bei reduzierter Bewegung wird unmittelbar die Zielstellung angezeigt. Die
unveränderte native Kabine steht in der EG-Referenz; dort ist ihre
Darstellungsmatrix exakt die Einheitsmatrix. In anderen Geschossen wird nur
diese Kabine verschoben, während Schacht, Geschossrahmen und Nachbarkörper
stehen bleiben. Die geschlossene innere Schachtwand bleibt in den
Obergeschossen erhalten, obwohl die EG-Kabine zwei Öffnungen besitzt.

Die verschiebbaren Kabinen- und Schachttüren schließen vor der Fahrt und
öffnen erst nach der Ankunft an den aktiven Zugängen. Beide EG-Schwellen
bleiben während der Türbewegung gesperrt. Edelstahloberflächen,
Handläufe und Tastenreihe folgen den Eigentümerfotos; Maße sind angenommen.
Kabinen- und geschossfeste Metallschwellen verkleinern den bisherigen großen
Spalt auf angenommene 8 mm; die 3-mm-Oberkante folgt dem Kabinenbodenbelag.
Das ist kein vollständiger Bodenstützungsnachweis für BF01: dessen Kurven,
Unterstützungsflächen und native Abstände müssen am neuen Stand neu geprüft werden.
Eine reale Steuerung oder Schutzfunktion wird nicht implementiert.
`lift_operation_implemented` bleibt `false`; die Browserfahrt ist keine
mechanische, zeitliche oder sicherheitstechnische Aufzugsqualifikation.

Die Ablaufprüfung ohne Browser deckt Rufe von beiden EG-Seiten, die
Türöffnung nach der Ankunft und beide Schwellen während der Türbewegung ab.
Der Entwicklungsstand vor der Integration in `master` hat zwei lokale
Nachweise. Der FreeCAD-Aufbau
`exports/generated/building-stack-56fb68dd0f11/build-report.json`
umfasst 5.128 geschlossene Körper, 516 Bereichsprüfungen und 135 Höhenprüfungen.
An beiden EG-Zugängen bleiben die Öffnungsproben an Wand, Rahmen und Kabine
frei. Im gezielten Chrome-Test
`exports/ground-floor-dual-door-walkthrough/eg-dual-door-browser-report.json`
fährt die Kabine zunächst ins 1. OG und wird von außen ins EG gerufen. Nach
der Ankunft stehen im EG alle acht Kabinen- und Schachttürblätter offen,
im 1. OG öffnen vier. Die Berichtspins binden die Ergebnisse an diesen
Entwicklungsstand. Die weiter unten angegebenen vollständigen Geh- und
Bediennachweise gehören zur früheren Fassung mit einem aktiven EG-Zugang.

Die Geh-/Bedienprüfung `tests/check_walkthrough_lift_walking_browser.cjs`
verwendet echte Maus- und Tastaturereignisse am vollständigen nativen Export:
Einsteigen ohne Positionssprung, Fahrwahl über die modellierten Tasten,
gesperrte Translation während der Fahrt, Aussteigen an allen fünf Geschossen
und die tatsächlich gerenderten LED-Pixel. Eine belegte Schwelle und ein
Geschoss ohne Kabine werden als gesperrte Fälle geprüft. Die Testuhr wird
kontrolliert; daraus folgt kein Echtzeitnachweis.

Der lokale Stand `exports/building-walkthrough/building-walkthrough-13815e6fde24/`
enthält diesen Browsernachweis. Der vollständige FreeCAD-Bau
`exports/generated/building-stack-ac608f8fdeff/build-report.json` prüft
4.616 geschlossene Körper, 509 Bereichsprüfungen und 32 Höhenprüfungen.
`exports/lift-walkthrough/native-lift-validation.json` vergleicht unabhängig
245 Aufzugkörper in SolidCraft und FreeCAD, einschließlich der 8-mm-Spalte
an allen fünf Zugängen. Dies ist kein vollständiger SolidCraft-Gebäudenachweis.
Der aktuelle BF01-Schwellenvorlauf findet dort die neue Landeschwelle;
sein Ergebnis bleibt `unproven`, also keine Freigabe für eine Roboterfahrt.

Die anschließende Seitenwandkorrektur wird durch
`exports/generated/building-stack-1b1aa4eb058a/build-report.json` und
`exports/lift-side-panel/native-lift-validation.json` belegt. Die 245
Aufzugkörper stimmen in FreeCAD und SolidCraft überein. 792 Prüfungen der
konservativen Körpergrenzen über die vollständigen linearen Kabinentürhübe
zeigen Abstand zu Panel, Telefon und Handläufen. Der obere Handlauf hält
die angenommenen 50 mm zum Panel ein; alle 95 Körper der äußeren Anzeigen
und Ruftaster bleiben geometrisch unverändert.
Der Browsernachweis unter
`exports/building-walkthrough/building-walkthrough-732b237ba8fe/` prüft
alle fünf physischen Geschosstasten, die LED-Pixel und Ein-/Aussteigen
mit 271 Gehschritten ohne Browserfehler.

Dabei bleibt die vorhandene Kellertür `KG.DK015.Door` ausdrücklich geschlossen:
ihr im Altmodell etwa 2,8 m langes offenes Blatt ragt in die Kabine und verdeckt
die neue Anzeige. Diese unveränderte Raumtürgeometrie benötigt eine separate
Grundriss-/Türkorrektur. Der Browserbericht benennt die geschlossene Stellung;
die Aufzugprüfungen sind kein Freiraumnachweis gegenüber dieser Kellertür.
Die zusätzliche vollständige Prüfung `tests/check_building_walkthrough.cjs`
bestand die nativen Bindungen, sieben Ansichten sowie Kühlgeräte-/Bewegungsfälle,
lief dann jedoch auf dem Gangweg vom Büro zum Labor in einen 180-s-Timeout.
`exports/lift-side-panel/walkthrough-browser.log` hält diesen Fehler fest;
ein bestandener Gesamtrundgang wird für diese Korrektur nicht behauptet.

<a id="merged-walkthrough-mechanisms"></a>

<a id="merged-walkthrough-mechanisms--türen-und-geräte-im-gebäuderundgang"></a>

## Türen und Geräte im Gebäuderundgang

Ein Klick auf eine nahe Tür, Klappe oder einen Griff öffnet beziehungsweise
schließt das Teil. Alternativ darauf blicken und die Leertaste drücken.
Die Leertaste erreicht auch die geschlossene Fläche, wenn das Blatt bereits
weggeschwenkt ist. Davorliegende Körper sperren den Zugriff weiterhin.
Die Reichweite bleibt der gemeinsame Rundgangparameter.

Die Bedienung umfasst alle vorhandenen Raumtüren auf KG, EG und OG1–OG3.
Im Gebäudemodell mit offenen Treppenhauszugängen sind dies 133 Türblätter.
Für Türen mit geprüftem, freiem Schwenkbereich funktioniert die Bedienung
auch während der Laborbewegung. An den übrigen gebundenen Gelenken gibt
die Vorführung die Prüfstellung nach dem Andocken frei. Der
[Transportauftrag](#transportauftrag-in-labor-3003) endet mit dem Andocken.
Fensterlose Holz- und Stahlblätter, runde Guckfenster samt Ringen und das
Glastürblatt behalten ihre bestehenden Körper und Materialien.

In Labor 3.003 sind zusätzlich bedienbar:

- Gefrierschranktür und alle sechs Schubladen;
- die vertikal verschiebbare Abzugsscheibe und drei Unterschrankklappen;
- der Qubit-Deckel und der NanoDrop-Hebel.

Die Gefrierschranktür schließt erst, wenn jede Schublade vollständig
eingeschoben ist und ihre Bewegung beendet hat. Eine Schublade lässt sich
erst bei vollständig geöffneter Tür ausziehen. Gleichzeitig eintreffende
Befehle prüfen aktuelle Stellung, Zielstellung und laufende Bewegung.
Eine gesperrte Betätigung meldet die betroffenen Teile und die benötigte
Stellung. Der geschlossene Schrank lässt sich über sein Türblatt oder seinen
Griff wieder öffnen.

<a id="merged-walkthrough-mechanisms--aufzug"></a>

### Aufzug

Die eine vorhandene Kabine erhält zwei gegenüberliegende Schiebetürpaare.
Jeder aktive Geschosszugang besitzt ein eigenes Türpaar. Im EG öffnen beide Seiten,
im KG die Innenseite und in OG1–OG3 die Außenseite. Nach einem Ruf oder einer
Zielwahl schließen zuerst die Türen. Erst nach deren Abschluss fährt die
Kabine; am Ziel öffnen die dort aktiven Kabinen- und Geschosstüren automatisch.
Ein- und Aussteigen ist erst nach vollständiger Öffnung möglich.

Nach der Eigentümerkorrektur sitzt das Panel auf der rechten Seitenwand
beim Eintritt aus den Obergeschossen, nahe diesem Türende. Im Gebäuderahmen
ist dies die südliche Wand am westlichen Ende. Der obere Handlauf ist dort
verkürzt. Das Telefon bleibt im Nordosten. Abmessungen bleiben
Darstellungsannahmen. Panel, Etagenknöpfe und Telefon fahren mit der
Kabine; ihre Türblätter kombinieren Kabinenhub und seitliche Türbewegung.
Die Etagenwahl erfolgt weiterhin über die vorhandenen Bedienknöpfe des
Rundgangs. Das Telefon ist ein sichtbares Ausstattungsmodell.

<a id="merged-walkthrough-mechanisms--gemeinsame-quellen-und-prüfung"></a>

### Gemeinsame Quellen und Prüfung

`model/building-walkthrough.shared.json` enthält unter `mechanisms` ausschließlich
typbezogene Beschriftungen, Darstellungszeiten und Betrachtungsabstände.
`scripts/walkthrough_mechanisms.py` bindet die vorhandenen Raumtürflächen und
die Gelenke der referenzierten Geräte. Die native Referenzstellung bleibt
erhalten, auch beim zunächst ausgezogenen vierten Gefrierfach und bei den
teilweise geöffneten Gerätehebeln. Die Browsertransformation wird relativ zu
dieser Stellung ausgewertet.

Der Türtest in `tests/check_walkthrough_cold_storage_browser.cjs` prüft den
normalen und den kombinierten Rundgang im Browser. Beide Modellfassungen
enthalten 571 manuell bedienbare Türen und Klappen, darunter 133 Raumtüren.
Der Test sendet Öffnen und Schließen über den gemeinsamen Objektbefehl und
prüft für jedes gebundene Blatt und Zubehör die tatsächlich erreichte
Gelenkstellung. In der Einzelprüfung ließen sich alle 133 Raumtüren auch
direkt im Bild per Maus oder Leertaste in beide Richtungen betätigen.
Bei den engen Kellerzugängen `DK008` und `DK018` erreicht man die freie
Türseite vom benachbarten Zugang `DK007` beziehungsweise `DK017` aus.
Die beiden Türen vom Flur nach Labor 3.003 (`D3_003A` und `D3_003B`)
und die Kühlschranktür lassen sich auch während der Laborvorführung schließen
und wieder öffnen. Der Export prüft die vollständige Drehung von Türblatt,
Griff und Beschlag gegen sämtliche dargestellten Laborbewegungen. Die
konservativen Mindestabstände zum überdeckten TR01 betragen für beide
Raumtüren jeweils 556 mm und für den Laborkühlschrank 408 mm im kombinierten
Modell. Nur bei ausreichendem geometrischem Abstand darf eine Tür von der
für den Laborablauf vorgesehenen Startstellung abweichen. Eine geschlossene
Flotten-Routentür sperrt weiterhin die entsprechende Flottenwiedergabe.
Für die vier Kühlgerätetüren kommen Klicks und Leertaste
sowie die beiden Gefrierschranksperren hinzu. Die 16 Schiebeelemente von
Kabine und Schacht werden über Ruf und Zielwahl betätigt. Andockung,
Türschwelle und aktive Türseiten bleiben Bedingungen der Aufzugsteuerung.

Die Gefrierschrankbedingungen werden aus der bestehenden `validate_pose`-Prüfung
des Geräteproviders abgeleitet. Der Compiler vergleicht die abgeleiteten
Zustandsbedingungen mit sämtlichen Kombinationen der Endstellungen. Die
Bedienung verlangt konservativ die vollständig erreichte Zugangsstellung.

Die Aufzugausstattung entsteht aus `circulation.elevator.fittings` der
Gebäudequelle über `scripts/lift_fittings.py` als portable CAD-Geometrie.
Öffnungsweiten und Schiebewege stammen aus den bestehenden Geschossöffnungen.
`scripts/walkthrough_elevator.py` bindet dieselben Körper und Gelenke an den
Rundgang. `scripts/walkthrough_interaction.js` führt Türfolge, Verriegelung und
absolute Kabinenbindung aus. Bewegungen verwenden weiterhin die gemeinsame
quintische Darstellung mit ruhigem Beginn und Ende; reduzierte Bewegung
führt dieselben Zustandsprüfungen in identischer Reihenfolge aus.

```sh
python3 -m unittest discover -s tests -p 'test_*walkthrough*.py' -v
node tests/check_walkthrough_interaction.cjs
node tests/check_walkthrough_lift.cjs
node tests/check_walkthrough_mechanisms.cjs
node tests/check_walkthrough_mechanisms_browser.cjs <index.html> <playwright> <chrome>
```

Die Browserprüfung betätigt alle Raumtüren, prüft jede Gefrierschublade als
einzelne Sperrbedingung und verwendet Maus-/Tastaturereignisse auf den nativen
Flächen. Ein zeitlich ausgeführter Aufzuglauf prüft geschlossene Türen während
der Fahrt, mitfahrende Kabinentüren und die Zielseiten. Native Gebäudeprüfung,
Browserbedienung und reale Ausführung bleiben getrennte Nachweise: Die native
Gebäudedatei enthält eine statische Referenzstellung; Schwenkfreiheit,
Quetschschutz, reale Aufzugsteuerung und Gerätehardware sind nicht qualifiziert.

Der lokale Nachweis `exports/building-walkthrough/building-walkthrough-65c15de308d5/`
enthält den geprüften Rundgang, `browser-check.json` für die bestehenden
Bedienwege und `mechanisms-browser-report.json` für die neuen Funktionen.
Beide Browserprüfungen bestehen, ebenso alle 49 Modell-/Rundgangtests und die
drei JavaScript-Prüfungen für Picking, Kabinenbindung und Verriegelungen.
Der native FreeCAD-Gebäudebericht
`exports/generated/building-stack-7eed558ca997/build-report.json` bestätigt
2.388 gültige Körper, 509 Geometrieprüfungen und 16 Höhenprüfungen.
`exports/lift-fittings-7eed558ca997/validation.json` prüft die 26 neuen
Aufzugbauteile unabhängig in SolidCraft gegen ihre abgeleiteten Maße;
dies ist kein vollständiger SolidCraft-Gebäude- oder Kollisionsnachweis.
Die linearen Kabinentürwege halten in der Modellprüfung Abstand zu Endwänden,
Panel und Telefon. Der bestehende Circulation-Fixture-Test
`test_stack_integration_preserves_source_floor_ids_and_separates_blue_marker`
scheitert weiterhin am fehlenden Eintrag `D3_002_003`; derselbe Fehler wurde
auch auf dem unveränderten Ausgangsstand bestätigt.

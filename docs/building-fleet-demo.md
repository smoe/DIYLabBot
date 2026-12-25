# BF01 · synthetische Gebäudeflotte

Die aktive BF01-Simulation verwendet sechs leere TR01-Instanzen `BF01` bis
`BF06`. Die bestehende L01-Aufstellung einschließlich
ihres statischen TR01 und ihrer Bewegungsnachweise bleibt unverändert.
Es gibt keine Probenübergabe, Materialbuchung, T1/T2/T3-Bindung, ROS-,
Gerätenetzwerk- oder Hardwareausführung. Ein normaler Rundgang aktiviert keine Flotte.
Die aktive Browserfassung und der lokale Dienst verwenden denselben Motor;
die frühere zeitlich begrenzte Teilvorschau bleibt ein historischer Prüfstand.

## Fahren auf Sicht

Das Patrouillenprofil wählt mit `patrol.traffic_policy = local_sight` die
Fahrweise für die lokale Simulation und den Browser. BF01 bis BF06 dürfen
gleichzeitig aus dem Depot ausfahren, denselben Raum nutzen und denselben Flur
befahren. Jedes Fahrzeug entscheidet aus der eigenen Bahn, seiner Fahrbewegung
und seinem zeitverzögerten 360°-Scan. Andere Fahrzeuge erscheinen als anonyme
Oberflächen. Auch ein Transporter am Heimplatz kann jederzeit anfahren und
bleibt deshalb für seine Nachbarn ein Hindernis.

Beim Start wählt die aktive Sechserflotte sechs der 20 geprüften Heimplätze.
Sie vergleicht die Abstände gleichgerichteter Einfahrten und Ausfahrten und
verteilt die Fahrzeuge auf zwei Depotgassen. Bei einem durchfahrbaren Platz
weist die Ausfahrt entlang der kürzeren der beiden vorbereiteten Verbindungen
zum Flurknoten. Die Rückfahrt nutzt die Gegenseite desselben Platzes.
Das lässt beim Anfahren Platz für die Messunsicherheit. Jedes Fahrzeug
behält seinen zugewiesenen Platz auch für die Rückkehr. Die statische
Depotprüfung hält die Fahrbahnen von den übrigen zugewiesenen Parkflächen frei.

Im EG schlägt der Planer auf gemeinsamen Wegen eine rechte Fahrspur vor.
Er prüft den Platzbedarf des gesamten Fahrzeugkörpers einschließlich der
Wandabstände. Die 835 mm breite Öffnung zu 0.002 reicht für Gegenverkehr
zweier 412 mm breiter Fahrzeuge bei 85 mm Abstand zwischen den Fahrzeugen
und zu beiden Türpfosten nicht aus. Für Besuche der Räume 0.001 bis 0.003
führt das Patrouillenprofil die Einfahrt über 0.002 und die Ausfahrt über
0.003. Die Verbindung zwischen den beiden Räumen wird aus dem Gebäudeplan
übernommen. Auch diese Fahrt benötigt die Prüfungen der tatsächlichen Kurve,
der Bodenunterstützung und des Abstands.

Die 1.169,95 mm breite Depottür D0_013 zwischen R0_013 und dem Südflur
können zwei Fahrzeuge gleichzeitig passieren. Das Patrouillenprofil wählt
diese Öffnung ausdrücklich aus. Die Spurachsen liegen jeweils 283,98 mm
rechts der Mitte in Fahrtrichtung. Bei paralleler Ausrichtung verbleiben
155,95 mm zwischen den Fahrzeughüllen. Auf der Depotseite reicht die gerade
Spur über das offene Türblatt hinaus. Der Planer prüft beide Zufahrten und
kann belegte Parkflächen innerhalb der jeweiligen Raumkontur umfahren.
Türereignisse, Besuchsziele und Geschwindigkeitszonen bleiben an die
ursprünglichen Türöffnungen, Orte und Raumgrenzen gebunden.

Im lokalen Begegnungstest entschieden BF02 und BF06 alle 400 ms anhand
ihrer eigenen verzögerten Scans. Von der beobachteten Wartesituation aus
fuhren sie auf ihren Missionskurven durch die Depottür. BF06
erreichte den Prüfpunkt im Depot nach 30,0 Modellsekunden, BF02 den im
Südflur nach 41,2 Modellsekunden. Die unabhängige zeitdurchgängige
Hüllenprüfung ergab mindestens 87,74 mm Abstand. Bei 100-ms-Entscheidungen
erreichten BF06 und BF02 dieselben Prüfpunkte nach 36,6 und 43,2 s mit
mindestens 91,72 mm Abstand. Die fünf geänderten Missionskurven bestanden
die statische Hüllen- und Bodenprüfung über 3.487 Intervalle. Beide Nachweise gelten für den synthetischen Modellstand.

Vom Stellplatz 6 in R0_013 fädelt die Ausfahrt hinter dem geöffneten
Türblatt in die vorhandene Ausgangsspur ein. Die Lage des Bogens ergibt
sich aus der Türbreite, der Fahrzeughülle und der Abstandsreserve. Der
native Vergleich des Innenanschlusses startet den regulären Regler für BF02,
BF03 und BF05 an den bei 1.243,6 Modellsekunden beobachteten Positionen.
Mit 100-ms-Entscheidungen und eigenen Scans verlassen BF02 und BF05 das Depot
nach 40,6 und 156,4 s vollständig. BF03 ruht nach 157,9 s am eigenen
Stellplatz. Der zeitdurchgängige Hüllenabstand beträgt mindestens 87,50 mm.
Beim früheren Innenanschluss fährt BF02 nach 195,8 s vollständig aus. BF05
steht am Ende des 288-s-Vergleichs seit 90 s innerhalb des Depots.

Im Südflur `C0_South` nutzen ausfahrende Fahrzeuge die äußere Kurve, wenn
ihr Weg an dieser Tür in die passende Richtung abbiegt. Der reguläre
Dreifahrzeugversuch beginnt an den bei 1.601,2 Modellsekunden beobachteten
Positionen mit BF02s eigener gebuchter Aufzugbucht. BF02 und BF05 sind
nach 3,7 und 48,5 s vollständig draußen, BF06 nach 78,7 s vollständig
im Depot. Mit der früheren Außenkurve beendet im selben 80-s-Fenster keines
der drei Fahrzeuge die jeweilige Türquerung. Über die 787 Intervalle der
geänderten Fahrt beträgt die bestätigte Untergrenze 85,27 mm
zwischen Fahrzeugen und 85 mm zur Umgebung. Die fünf EG-Ausfahrten mit
ihren ursprünglichen Zielen bestehen die native Boden- und Hüllenprüfung in
3.499 Intervallen bei einzeln aktivierter Außenkurve und 3.405 Intervallen
mit beiden Anschlüssen. Davon entfallen 847 beziehungsweise 753 auf BF05.

Beide Begegnungsversuche setzen die Teilnehmer an den beobachteten Posen
in Ruhe ein und beginnen mit frischen Scans. Der native Prüfer verwendet die
ursprünglichen Baumodelle und Missionsaufträge. Mit einem lokal aufgebauten
statischen Flottencache lässt sich der Innenversuch über
`python3 tests/check_building_fleet_depot_passing.py --cache <cache-report.json>`
wiederholen. `--outer` prüft die äußere Begegnung. Für den jeweiligen Vergleich
mit der früheren Ausfahrt zusätzlich `--reference` angeben.
Die vollständigen Zielbesuche der sechs Fahrzeuge im Browser und die
reale Fahrsicherheit haben separate Prüfgrenzen.

Zwischen den modellierten Fahrzeughüllen gelten **85 mm Mindestabstand**
(75 mm aus dem Verkehrsprofil plus 10 mm Ortungstoleranz). Bei Fahrt können
deutlich größere Abstände nötig sein. Der Regler berücksichtigt die
Annäherung während der Reaktionszeit und muss den nächsten Fahrtabschnitt
einschließlich der anschließenden Bremsung mit dem vorliegenden Scan abdecken.
Reicht die Sichtweite schon für die rechnerische Mindestbremszeit am Ende
dieses Abschnitts nicht aus, verwirft er den Vorschlag frühzeitig. Diese
Untergrenze ergibt sich aus der verbleibenden Geschwindigkeit und Beschleunigung
sowie den zulässigen Beschleunigungs- und Ruckgrenzen.
Ein fehlender oder veralteter Scan sperrt das Anfahren. Die unabhängige
Weltprüfung kontrolliert den Abstand der bewegten Fahrzeughüllen über das
gesamte ausgeführte Zeitintervall.

Bei Querverkehr vergleicht der Regler anonyme Oberflächen in aufeinanderfolgenden
Scans im eigenen Ortsbezug. Er berücksichtigt Annäherungen von beiden Seiten
und gewährt einem von rechts kommenden Fahrzeug früher Vorfahrt. Nach einem
Halt benötigt er erneut freie Sicht und einen geprüften Bremsweg. Zum
Wiederanfahren kann er an einem früheren Punkt der eigenen Sollbahn
anschließen, auch wenn das Fahrzeug dort beschleunigt. Am Anschluss müssen
Position, Geschwindigkeit und Beschleunigung übereinstimmen. Für die gesamte
neu berechnete Bewegung gelten die bisherigen Grenzen. Liegen die Stützpunkte
in einer engen Kurve weniger als 5 mm auseinander, können der lokale Regler
und der Planungsworker aus dem bestätigten Stillstand auch dort wieder
anschließen. Als Startwert für die Zeitberechnung verwenden sie die
Geschwindigkeit am Zielstützpunkt. Der Worker prüft die erzeugte Verbindung
auf Bodenunterstützung und Hüllabstand und erhält die folgenden Stützpunkte
der geprüften Sollbahn.

Im Keller können die Rückfahrt zur Bucht 0 und die Fahrt von Bucht 1 nach
`K0_012` im Flur `K0_019` aufeinandertreffen. Am ursprünglichen
Anschluss blieben BF01 und BF02 bei mehr als 1,88 m Abstand stehen.
Beide konnten aus ihren eigenen Scans den nächsten Fahrabschnitt samt
anschließender Bremsung nicht bestätigen.

Für die Abfahrt von der bestätigten Bucht 1 zu diesem Ziel wählt das
Patrouillenprofil deshalb die Spur entlang der Ostwand `KG__Wall_KW072`.
Ihre Lage ergibt sich aus der tatsächlichen inneren Wandfläche, der rotierenden
Fahrzeughülle, der 85-mm-Reserve und den Modellfehlergrenzen. Sie beginnt
hinter der unveränderten Buchtenabfahrt und dem gemeinsamen Flurknoten.
Türdurchgänge, Geschwindigkeitszonen und der ursprüngliche Inspektionspunkt
bleiben erhalten. Der Planer prüft die veränderten Geraden. Der reguläre
Lauf prüft zusätzlich die ausgeführte Kurve, Bodenunterstützung und Abstände.

Der örtliche Begegnungstest lässt die beiden ursprünglichen Fahrzeuge mit
frischen anonymen Scans im 100-ms-Takt fahren. Die Kellerkabine steht dabei
mit offenem Innenport. Nach 80,1 Modellsekunden hatten beide die Begegnung
passiert. Bei 245,7 Modellsekunden bestätigte der Runner den bewegten
Inspektionspunkt von BF02 in `K0_012`. Der zeitdurchgängige Fahrzeugabstand
betrug mindestens 284,6 mm. Die vollständige Boden- und Hüllenprüfung der
abgeleiteten BF02-Kurve umfasst 257 Intervalle. Der Vergleich am selben
Start mit der ursprünglichen Strecke enthält einen
beidseitigen Stillstand von mindestens 90 Modellsekunden. Der Test mit dem
geprüften statischen Gebäudecache ist über
`python3 tests/check_building_fleet_kg_passing.py --static-runtime-cache <cache-report.json>`
wiederholbar, der Vergleich über dieselbe Zeile mit `--reference`.
Die Prüfung gilt für diese synthetische Begegnung. Der vollständige
Sechserrundgang, reale Sensoren und die Personensicherheit benötigen
eigene Nachweise.

Im EG führt der Durchgangsverkehr im Aufzugsvorraum `C0_016` auf zwei
Richtungsstreifen an den reservierten Wartebuchten vorbei. Ihre Lage ergibt
sich aus den beiden offenen Raumgrenzen, den Buchten und der Fahrzeughülle.
Die Kurven zum Ein- und Ausfädeln liegen in den angrenzenden offenen Flächen.
Führt ein öffentlicher Weg durch dasselbe offene Ende zurück in denselben
Flur, kann er direkt im Flur weiterführen. Dafür muss die vollständige
Gerade innerhalb der Flurfläche liegen und die Fahrzeughülle dort Platz
haben. Zonengrenzen, Ereignisse und funktionale Ziele im Abstecher erhalten
ihre ursprüngliche Zufahrt. BF02 fährt so weiterhin zur zugewiesenen Aufzugbucht.
BF06 bleibt auf dem Weg nach R0_014A im Südflur.
Im geraden Teil zwischen den beiden offenen Enden
liegen die Spurachsen der drei vollständigen EG-Durchfahrten 657,18 mm
auseinander. Bei längs ausgerichteten, 412 mm breiten Fahrzeugen ergibt das
245,18 mm seitlichen Abstand. An den Ein- und Ausfädelkurven sowie an Türen
entscheidet die lokale Sichtfahrt anhand des verfügbaren Bremswegs. Die
tatsächlichen Begegnungen werden für jedes gefahrene Zeitintervall gegen den
unveränderten Mindestabstand von 85 mm geprüft.

Das aktive Patrouillenprofil gibt die Beobachtung der Schachttür über
`booked_landing_observers` für BF02 frei. Auf der Anfahrt zur gebuchten
Startbucht kann dieses Fahrzeug die Stellung der
beiden Schachttürblätter seines eigenen Aufzugzugangs berücksichtigen. Der
Aufzug bestätigt die geschlossene Stellung zum Aufnahmezeitpunkt des Scans.
Bei der Auswertung prüft der Regler erneut die Missions- und Buchungszuordnung,
den Zugang, das Alter des Scans und die Türstellung. Fehlt eine dieser
Bedingungen, behandelt er den Treffer wie jeden anderen anonymen Rücklauf.

Der Regler vergleicht die gemessene Entfernung mit dem ersten Schnitt des
Strahls mit den endlichen Türblättern im Modell. Ein passender Treffer bleibt
für den Abstand zur eigenen Bahn und für die Bremsprüfung wirksam. Er löst
lediglich die zusätzliche Warnung vor seitlich querendem Verkehr nicht aus.
Ein näherer Transporter und ein durch den Türspalt gemessener Gegenstand
bleiben Hindernisse. Dieser Vergleich verwendet die Entfernungen des
synthetischen Scanners. Die Erkennung an einem realen Sensor ist ungeprüft.

Für den Geschosswechsel werden weiterhin konkrete Start- und Zielbuchten,
Kabinenplätze, die vollständige Türöffnung und die freie Schwelle geprüft.
Eine geschlossene Fahrwegtür, ein tatsächlich belegter Weg oder eine fehlende
Boden- oder Kurvenprüfung können die Fahrt anhalten. Die Routenplanung
garantiert keine Ausweichmöglichkeit bei einer Begegnung in einer einspurigen
Engstelle. Sicht, Ortung und Bremsverhalten sind synthetische Modellannahmen.

Die Reglerfälle stehen in [den Sichtfahrttests](../tests/test_building_fleet_sight_control.py),
die Abgrenzung zu Buchten und Aufzug in [den Verkehrstests](../tests/test_building_fleet_sight_traffic.py).
Der [WebGL-Prüfer](../tests/check_building_fleet_live_continuity.cjs) bietet dafür
`sight-departures`. Er startet eine neue Sitzung und prüft die Abfahrt aller
sechs Fahrzeuge, zeitlich überlappende Bewegungen auf derselben Etage und die
zugehörigen Bremsbelege aus dem WASM-Worker. Mindestens zwei Fahrzeuge müssen
auch über ihre ursprünglich geprüfte Ausfahrgerade hinausfahren.

Im synthetischen Gebäudetest fuhren alle sechs Transporter im selben 400-ms-Schritt
an unterschiedlichen Stellen im EG. Über 22 Modellsekunden und 55 geprüfte
Intervalle betrug die Abstandsuntergrenze zwischen Fahrzeugen 223,4 mm. Im
separaten WebGL-Lauf fuhren alle sechs aus ihren Stellplätzen. Nach 59,2
Modellsekunden waren BF01 und BF03 über ihre erste geprüfte Gerade hinaus.
BF02, BF04, BF05 und BF06 warteten zu diesem Zeitpunkt am gemeinsamen
Ausgang auf ausreichend freien Bremsweg. Für die gesamte Sitzung war keine
Fahrwegreservierung nötig.

Im Gegenverkehr vergleicht der Regler die seitliche Lage der nächsten
beobachteten Fahrzeugkante über mehrere Scans. Dadurch kann ein entgegenkommendes
Fahrzeug auf seiner Spur vorbeifahren, wenn sich nur seine sichtbare Kontur
ändert. Beim eigenen Einlenken kann sich auch die sichtbare Länge einer links
stehenden Fläche ändern. Der Regler vergleicht dafür die Lage der gemessenen
Geraden und ihrer Enden über aufeinanderfolgende Scans. Eine neu sichtbare
Kante, die sich keiner der Flächen zuordnen lässt, löst die Querverkehrsprüfung
aus. Kommt eine vorher als herannahend beobachtete Fläche zum Stillstand,
benötigt der Regler ein vollständiges neues Beobachtungsfenster mit eindeutig
zugeordneten, ortsfesten Rückläufen. Wiederholungen derselben Aufnahme zählen
dabei nicht. Bei einer zuvor von rechts herannahenden Fläche lässt er zusätzlich
Zeit für die freie Beobachtung und den Fahrtbeginn des anderen Fahrzeugs sowie
für die Übermittlung des nächsten Scans. Ein querendes Fahrzeug hat das Heck
erst passiert, wenn jeder gemessene Punkt der Fläche einschließlich Mess- und
Ortungstoleranz hinter der Heckkante liegt und den Hüllabstand einhält.
Die Prüfung der eigenen vorausliegenden Kurve gilt auch dann weiter.
Für das Wiederanfahren hinter einem Hindernis wird der unmittelbar
bevorstehende Fahrabschnitt zusammen mit seiner vollständigen Bremsbahn geprüft.
Für erkannten Querverkehr gilt weiter die größere Wiederanfahrreserve.

Sobald die Fahrzeugfront den Beginn einer Kurve erreicht, kann der Regler eine
ruhende Fahrzeugecke trotz wechselnder Strahltreffer wiedererkennen. Über das vollständige Wartefenster
für Rechtsverkehr müssen zwei rechtwinklige Flächen denselben Eckpunkt und
dieselbe Ausrichtung zeigen. Die Zuordnung muss in beiden Zeitrichtungen
eindeutig sein. Die gesamte vorausliegende Bahn muss samt Fahrzeugradius
und Messreserve außerhalb mindestens einer der beiden Ebenen liegen. Im
isolierten EG-Fall parkte BF01 bei dauerhaft wartendem BF03 aus 2.014 mm
Restweg nach 19,8 s vollständig in der Kabine. Die unabhängige Prüfung ergab über
alle Zeitintervalle eine Abstandsuntergrenze von 548,14 mm zwischen den sechs
Modellhüllen.
Die 100-ms-Fahrabschnitte und ihre vollständigen Bremskurven wurden mit
synthetischen Scans bei 50 ms Latenz geprüft. Im zweiten EG-Ausschnitt stand
BF05s Mittelpunkt 9,31 mm vor dem Kurvenbeginn. Nach 19,8 s hatte das gesamte
Fahrzeug einschließlich der 85-mm-Reserve den Depotraum verlassen. Bei
einem separaten Versuch auf zwei gebogenen, sich kreuzenden Wegen standen die
Fahrzeuge mit beiden Reglerfassungen nach 170 s an denselben Positionen vor
ihren Zielen. Reale Sensorik bleibt ungeprüft.

Auf der geraden Zufahrt kann eine ruhende Ecke links vollständig im Sichtfeld
liegen, während der eigene Weg an ihren beiden Flächen vorbeiführt. Auch hier
müssen Eckpunkt und Ausrichtung über das gesamte Beobachtungsfenster eindeutig
wiederkehren. Für jedes vollständige Bézierstück im Sichthorizont prüft der
Regler die vollständige Kontrollhülle einschließlich Fahrzeugradius und
bestehender Abstands- und Messreserve gegen eine der beiden Flächen. Die Ergänzung greift nur, wenn
der Weg dafür beide Flächen braucht und sämtliche Treffer der Ecke sicher
links liegen. Drift, Drehung, eine mehrdeutige Zuordnung oder eine Lücke im
Beobachtungsfenster heben den Nachweis auf. Jeder Rohpunkt bleibt für die
vorausliegende Fahrkurve und den unmittelbaren Hüllabstand wirksam.

Im EG-Ausschnitt bei Modellsekunde 537,2 von `cb049a345dc3` erfasste BF02
48 Strahlen des stehenden BF05. Kleine Eigenbewegungen verschoben die
Treffer auf dessen zwei Flächen. In 32 s kam BF02 mit der vorherigen
Reglerfassung 0,24 mm voran, mit der ergänzten Beobachtung 3,36 m.
Die Hülle hatte die Tür `D0_013` einschließlich der 85-mm-Reserve vollständig
passiert. Über 320 aufeinanderfolgende Fahrintervalle blieben mindestens
105,96 mm zwischen den Fahrzeugen. Die vollständige native BF02-Route
erfüllte die Bodenprüfung über 341 Intervalle bei mindestens 86,39 mm
Abstand zum Gebäude.
Der Prüfer rekonstruiert die originalen Fahrzeuglagen aus den
Missionskurven und hält die vier anderen EG-Fahrzeuge für den Vergleich
an ihren beobachteten Positionen. Drei Sekunden interpolierte
BF02-Wegmessungen liefern die Beobachtungsvorgeschichte.
`python3 tests/check_building_fleet_left_corner.py --static-runtime-cache <cache-report.json>`
wiederholt den lokalen Versuch. Die reale Wahrnehmung und der vollständige
Sechserrundgang benötigen eigene Nachweise.

Nach einem bestätigten Stillstand suchen Fahrzeugregler und Hintergrundworker
einen Anschluss an die eigene Nominalbahn. Bei Geschwindigkeit und Beschleunigung
null kann die Ruckgrenze `J` nach der Zeit `t` höchstens die Geschwindigkeit
`J·t²/2` und den Weg `J·t³/6` zulassen. Die Suche verwendet ihr Zeitraster für
Dauern, die beide Bedingungen erfüllen. An der gemessenen EG-Kurve von BF03
reichte ein Anschluss über 26,90 mm in 0,818 s. Er traf die Nominalbahn bei
62,91 mm/s und −29,43 mm/s². Der native Modelltest bestätigte die Bodenauflage
und eine statische Abstandsuntergrenze von 85,62 mm für diesen Anschluss.
Die Freigabe des nächsten Fahrabschnitts braucht weiterhin einen frischen Scan
und die vollständige Bremsbahn.

Die Begegnungstests verwenden zwei Modellfahrzeuge, verzögerte Scans und
eigene Teststrecken. Die Zeit endet, sobald beide Fahrzeuge ihr Ziel erreicht
haben. Die Abstandsuntergrenze gilt jeweils über alle geprüften Intervalle.

| Strecke | Reglertakt | Modellzeit bis zu beiden Zielen | Hüllabstand mindestens |
|---|---:|---:|---:|
| Gegenverkehr, je 8 m, 650 mm Mittellinienabstand | 50 ms | 14,65 s | 86,54 mm |
| Rechtwinklige Kreuzung, je 12 m | 50 ms | 43,2 s | 3 875,04 mm |
| Dieselbe Kreuzung mit 300 mm/s Zonenlimit | 100 ms | 74,1 s | 2 668,58 mm |
| Dieselbe Kreuzung mit 300 mm/s Zonenlimit | 400 ms | 99,6 s | 2 474,06 mm |

Im 100- und 400-ms-Test werden die Scans während der Bewegung alle 100 ms
aufgenommen und erst nach 50 ms übermittelt. Die Zielankünfte aller sechs
Fahrzeuge im Gebäude benötigen einen eigenen Rundganglauf.

### Zielankunft im Rundgang prüfen

Der [Zielankunftstest](../tests/check_building_fleet_destinations.cjs) beobachtet
eine frisch gestartete WebGL-Sitzung. Er verfolgt für BF01 bis BF06 jeweils den
ersten quittierten Inspektionsauftrag außerhalb der Depoträume. Dafür müssen die
Fahrzeugkennung, die Missionskennung, das Geschoss und der Raum in der
empfangenen Abschlussmeldung zum Auftrag passen. Der Laufzeitkern erzeugt
`inspection_completed` beim Durchfahren des Zielraums und prüft dabei die
tatsächliche Position gegen dessen Polygon. Eine Ausfahrt aus dem Stellplatz
oder eine freigegebene Strecke allein erfüllt dieses Kriterium nicht.

```sh
node tests/check_building_fleet_destinations.cjs "$RUNDGANG_URL" "$NEUER_BERICHT" "$PLAYWRIGHT" "$CHROME" "$WANDZEIT_SEKUNDEN"
```

Der Bericht enthält die letzte beobachtete Position und den Wartegrund jedes
Fahrzeugs, die quittierten Ziele und die empfangenen Ankünfte. Für einen
erfolgreichen Lauf müssen außerdem die über sämtliche ausgeführten Intervalle
geprüften Abstandsuntergrenzen zwischen Fahrzeugen und zur statischen Geometrie
jeweils mindestens 85 mm betragen. Bei Ablauf der
Frist mit fehlenden Ankünften schlägt der Test fehl. Im öffentlichen Stand
`9ec7a51` lag nach 161,6 Modellsekunden für keines der sechs Ziele eine
Ankunftsbestätigung vor.
BF02, BF04 und BF06 standen zu diesem Zeitpunkt jeweils 821 mm entlang der
eigenen Ausfahrbahn am gemeldeten Hindernis. Die beiden Kelleraufträge und
vier EG-Aufträge bleiben anhand ihrer ursprünglichen Missionskennungen prüfbar.

#### Beobachtete Zielankünfte mit der Depottür D0_013

Im lokalen WebGL-Lauf vom 29. November 2026 mit Modellstand `134d0bb`
erreichten fünf der sechs Fahrzeuge ihr erstes quittiertes Inspektionsziel
außerhalb des Depots. Die Tabelle gibt die Modellzeit der jeweiligen
`inspection_completed`-Meldung an. Der Leitstand empfing alle fünf Meldungen
mit passender Fahrzeug-, Missions- und Raumkennung.

| Fahrzeug | Auftrag | Ziel | Ankunft in Modellsekunden |
| --- | --- | --- | ---: |
| BF01 | `mission-1` | KG · `K0_009` | 411,9 |
| BF02 | `mission-2` | KG · `K0_012` | offen |
| BF03 | `mission-3` | EG · `R0_002` | 324,6 |
| BF04 | `mission-4` | EG · `R0_001` | 447,7 |
| BF05 | `mission-5` | EG · `R0_003` | 733,2 |
| BF06 | `mission-6` | EG · `R0_014A` | 401,8 |

BF02 blieb auf der Zufahrt zur Aufzugwartebucht im EG stehen. Zwischen den
Stichproben bei 1.658,8 und 2.168,8 Modellsekunden blieb sein gemeldeter
Bahnfortschritt bei 12.531,16 mm. Bis zur Wartebucht fehlten entlang der
geplanten Bahn 2.404,62 mm. Der Regler meldete `crossing_approach`.
Nach diesem Stillstand wurde die Sitzung bewusst beendet. Die Ankunft von
BF02 in `K0_012` blieb offen, der Zielankunftstest endete mit `passed: false`.

Für die gefahrenen Abschnitte meldete die Intervallprüfung über 20.794
Intervalle mindestens 85,05 mm zwischen Fahrzeugen und 85,00 mm zur
statischen Geometrie bei 85 mm gefordertem Mindestabstand. Die Werte gelten
für diese synthetische Sitzung. Der lokale Prüfbericht liegt unter
`exports/qa/fleet-destinations/depot-port.json` (SHA-256
`1dc5b922d75cf699aadbd81fff89d7b24a43fc778522c1e32b97d3cbcab7fecd`).

Der Stillstand war im leeren EG mit geschlossener Schachttür reproduzierbar.
Ein um 50 mm versetzter Warteplatz ergab im 100-ms-Regler dieselben 1.620
Entscheidungen wie der ursprüngliche Platz. Auf einer alternativen Fahrt
über den Nordzugang erreichte BF02 allein dieselbe gebuchte Bucht in
163,6 Modellsekunden ab Depottür. Im Begegnungstest mit BF03 und BF06
erreichte in 270 Modellsekunden keines der drei Fahrzeuge sein Abschnittsziel.
Diese isolierten Versuche erklären die Grenzen der erprobten Anfahrten.

#### Sechs bestätigte Erstziele im gemeinsamen Rundgang

Im gemeinsamen Rundgang von Flotte und Labor 3.003 mit Modellstand `acb88dd`
bestätigte der WebGL2-Lauf ab Modellzeit null alle sechs ursprünglichen
Inspektionsziele außerhalb des Depots. Der Leitstand empfing jede
`inspection_completed`-Meldung mit derselben Fahrzeug-, Missions- und
Raumkennung wie beim zugehörigen quittierten Auftrag.

| Fahrzeug | Auftrag | Ziel | Ankunft in Modellsekunden |
| --- | --- | --- | ---: |
| BF01 | `mission-1` | KG · `K0_009` | 416,3 |
| BF02 | `mission-2` | KG · `K0_012` | 2.944,3 |
| BF03 | `mission-3` | EG · `R0_002` | 336,0 |
| BF04 | `mission-4` | EG · `R0_001` | 468,1 |
| BF05 | `mission-5` | EG · `R0_003` | 2.043,9 |
| BF06 | `mission-6` | EG · `R0_014A` | 449,5 |

Bis zum Prüfende bei 2.944,8 Modellsekunden lagen die Abstandsuntergrenzen
über 28.575 Intervalle bei 86,08 mm zwischen Fahrzeugen und 85,00 mm zur
statischen Geometrie. BF02 verwendete für `mission-2` eigene Beobachtungen
der geschlossenen inneren EG-Schachttür (`LiftPort_EG_inward`) mit `booking-2`
und Bucht 1. Diese synthetischen Scanbelege waren ab Zustellung nach 50 ms
bis höchstens 450 ms nach Aufnahme gültig. BF02 und BF05 benötigten deutlich
länger für ihre Erstziele. Der Nachweis gilt für diese Sitzung und diese sechs
Erstziele. Reale Fahrzeiten, Sensorik und Fahrsicherheit erfordern eigene
Prüfungen. [WebGL-Prüfbericht](https://smoe.github.io/DIYLabBot/evidence/fleet-destinations-acb88dd81ec2/first-destinations.json)

Nach der Bestätigung von `mission-4` verwarf die geometrische Prüfung bei
BF04 eine spätere Bahnfortsetzung (`midpoint_mesh_or_exclusion_clearance`).
Der Regler behielt den bereits geprüften Fahrabschnitt samt Bremskurve bei.
BF04 stand ab 1.950 Modellsekunden in den beobachteten Zuständen bis zum
Prüfende. Die Fortsetzung seiner Patrouille blieb offen.

Der separate native CPython-Lauf desselben geprüften Pakets endete an der
vorgegebenen Grenze von 1.500 Modellsekunden mit vier bestätigten Erstzielen.
Die Ziele von BF02 und BF05 waren zu diesem Zeitpunkt offen. Über 14.301
Intervalle betrugen die Abstandsuntergrenzen 86,02 mm zwischen Fahrzeugen und
85,00 mm zur statischen Geometrie.
[Nativer Prüfbericht](https://smoe.github.io/DIYLabBot/evidence/fleet-destinations-acb88dd81ec2/native-first-destinations.json)

## Aktive Browserfassung

`model/building-fleet-browser.shared.json` beschreibt den zusätzlichen
Browseradapter. Jede geöffnete Seite startet eine **neue, unabhängige aktive
Sitzung** mit sechs leeren Fahrzeugen. Es wird keine frühere Fahrt abgespielt;
ein Rückfall auf die alte Aufzeichnung ist ausgeschlossen. Die laufende
Patrouille und neue Testaufträge werden in dieser Sitzung berechnet. Das
Schließen der Seite beendet sie; eine neue Seite übernimmt weder Aufträge
noch Fahrzeugzustände einer früheren Sitzung.

Der Browser benötigt dafür keinen lokal gestarteten Simulationsdienst und
keinen gemeinsam betriebenen Simulationsserver. Er lädt den in der Quelle
festgelegten Python-Laufzeitkern sowie das quellgebundene Laufzeitpaket und
führt den vorhandenen `PatrolWorldRunner` in einem eigenen Worker aus. Die
übrige Seite bleibt während längerer Berechnungen bedienbar. Physik, anonyme
Scans, Bremsnachweise, Rekrutierung, Buchten-, Aufzug- und Bench-Regeln
kommen aus denselben Python-Modulen wie beim lokalen Dienst. BF01–BF06
verwenden im Browser 400-ms-Reglerschritte, solange alle Fahrzeuge im
Erdgeschoss fahren oder warten und der Aufzug weder belegt noch angefordert
ist. Andernfalls verwendet das aktuelle Sechserprofil 100-ms-Reglerschritte.
Der archivierte Rohvertrag `/2` verwendet weiterhin 50 ms.

Der synthetische Lidar-Abstand zwischen zwei Aufnahmen bleibt 100 ms.
Die Zustellung erfolgt nach 50 ms. Ein neuer Fahrtbeleg prüft den vollständigen
Schritt samt Bremskurve gegen genau den Scan, der am geprüften Schrittende
höchstens 450 ms alt ist. Innerhalb längerer Schritte entstehen Scans aus den
tatsächlich ausgeführten simultanen PVA-Kurven und der Aufzugstellung zum
Erfassungszeitpunkt. Der Browser verarbeitet Aufzugbefehle und
Routenergebnisse nach jedem geprüften Schritt, auch zwischen den
100-ms-Schritten. Er veröffentlicht den Stand im gewählten Kameratakt und
an den Grenzen des 400-ms-Rasters. Liegt die letzte Ausgabe mindestens
250 ms zurück, folgt die nächste direkt nach dem geprüften Schritt.
Kurze Rechenverzögerungen gleicht der Browser nur mit weiteren vollständig
geprüften Schritten aus.
Die Anzeige puffert bereits ausgeführte Kurven und vermeidet eine
Fortschreibung über das letzte ausgeführte Intervall hinaus.

Für reguläre Patrouillen auf einem Geschoss vergleicht der Planer die
vorhandenen Varianten für Rundenausrichtung und Anfahrt zur eigenen Bucht.
Die Schätzung addiert Fahrzeiten aus Weg und Zonengeschwindigkeit sowie
Zeit für jeden Richtungswechsel. Fast vollständige Kehrtwenden erhalten
einen höheren Zeitaufschlag, weil die enge Verrundung langsamer gefahren
werden muss. Die ausgewählte Variante
durchläuft die regulären Kurven-, Geometrie-, Ressourcen- und Bremsprüfungen.

Bei der Einfahrt aus EG-Wartebucht 0 in Kabinenplatz 0 verlagert eine
durchgehende S-Kurve die Fahrspur vor der Schwelle. Die Mittellinie setzt
mit derselben Richtung wie die Warteposition an und läuft achsparallel
durch die Tür bis zum unveränderten Kabinenplatz. Die bisherige
3-mm-Gerade mit unmittelbar anschließender enger Verrundung entfällt.
Diese Einfahrt behält die gebuchte Bucht und den freigegebenen Port.

Der unmittelbare Vergleich der Einfahrt ergibt nominal 25,314 s für die
frühere Diagonale und 23,120 s für den Bogen. Im Browser erreichte BF01 mit
dem neuen Bogen die erste Richtungsänderung von mindestens 50° nach 5,2 s
Modellzeit und 16,1 s Wandzeit ab der ersten Bewegung. Im archivierten
Lauf mit dem bisherigen veröffentlichten Paket waren es 7,2 s und 56,8 s.
In diesem Abschnitt bewegte sich das Fahrzeug im neuen Lauf rund 172 mm
statt rund 3 mm. Alle 36 im neuen Lauf beobachteten Fahrfreigaben an der
Einfahrt enthalten den vollständigen 100-ms-Schritt mit Anschlussbremsung.
Das Scan-Alter am Schrittende lag bei höchstens 150 ms.

Beide Browserpakete luden jeweils sechs Fahrzeuge. Im neuen Lauf blieb die
Geometrieprüfung vor Einfahrt mit 208 s Wandzeit der längste Anteil der
Vorbereitung. Der erneute Referenzlauf wartete rund 81 s auf die
Einfahrfreigabe. Die unterschiedlichen Ausführungsbedingungen erlauben
keinen belastbaren Gesamtzeitgewinn. Der neue Browserlauf erfasste die
Lenkbewegung über 0,8 m Fahrt. Die Beobachtung endete vor dem Kabinenparkplatz.
Die lokalen Berichte liegen unter `exports/qa/bf01-boarding-cadence/`
als `combined-live-r2.json` und `paired-browser-segments.json`.

Bei der Aufzugprüfung werden für vorläufig abgelehnte Teilintervalle
die exakte Flächenprüfung und die zulässige Spaltschließung ausgewertet.
Die ausführliche Spaltmessung folgt bei einem endgültigen Fehler.
Erfolgreiche Prüfungen erfassen weiterhin ihre vollständigen Belege
einschließlich der angewandten Spaltregel und der Tür- und Kabinenstellungen.

Zwei aufeinanderfolgende Chromium-Läufe mit sechs Live-Fahrzeugen
bestätigten BF01 am selben Kabinenplatz. Vom Laden der Seite bis zum
beobachteten Parken vergingen 615,54 s vor und 557,86 s nach der Optimierung.
Die Geometrieprüfung im Planer sank von 245,05 auf 168,92 s Wandzeit. Der
abschließende Reglertakt mit der Prüfung der gefahrenen Kurve sank von
181,35 auf 127,91 s. Beide Fahrten enthalten je 58 beobachtete
100-ms-Fahrfreigaben an der Einfahrt, jeweils samt Anschlussbremsung und
mit höchstens 150 ms Scan-Alter am Schrittende. Beide Läufe verwendeten
dieselbe physische Geometrie und denselben Kabinenplatz. Die Anfahrt bis
zur Wartebucht war im zweiten Lauf langsamer.
Der lokale Vergleich steht in
`exports/qa/bf01-geometry-speed/full-parking-comparison.json`.

Auf ausreichend langen, freien Geraden ist die leere Flotte auf Schritttempo
ausgelegt. Das BF01-Profil begrenzt die Geschwindigkeit dort auf 1,45 m/s und
verwendet einen synthetischen Rundumscan mit 12 m Reichweite und 1.000 Strahlen.
Die Bremsrechnung berücksichtigt ein entgegenkommendes Fahrzeug mit bis zu
1,45 m/s. Die baulichen Abstände für Begegnungen und Aufzugbuchten basieren
weiter auf der etwas größeren Winkelunsicherheit des E5-Rundumscans. Die
bestehende Begrenzung auf 0,30 m/s in geschützten Bereichen wie
Räumen, Durchgängen und der Aufzugkabine sowie die Beschleunigungs- und
Ruckgrenzen gelten weiter. Kurven und der jeweils verfügbare Bremsweg können
das Tempo zusätzlich begrenzen. Die Scan- und Fahrwerte gelten für die
Simulation. Eine Fahrwerks- oder Sensorqualifikation für TR01 steht aus.

`scripts/build_building_fleet_browser.py` erzeugt HTML, Workerdateien und ein
deterministisches ZIP. Der Browservertrag `/2` enthält originale Module und
Modellquellen sowie ausdrücklich abgeleitete, quellgebundene statische Daten.
Die originalen CAD- und vollständigen Weltdateien werden beim Cacheaufbau
geprüft und als Ableitungsnachweis gebunden; sie sind keine notwendigen
Browserdownloads mehr. Der Browser startet kein natives CAD. Das Laufzeitmanifest bindet
jede Datei mit Größe und SHA256. Aufgezeichnete Programme, Laufjournale,
Controller-Beobachtungen und alte Sitzungssnapshots gehören nicht in dieses
Paket. Das 400-ms-Update verwendet die bisherige, separat geprüfte
Geometrie der öffentlichen BF01-Seite. Die statischen Daten beschreiben Wege
und Körper, keine ausgeführte
Mission. Download-, Quellen- oder Rechenfehler bleiben sichtbar, statt eine
gespeicherte Fahrt als aktive Simulation auszugeben.

Die sechs aktiven Transporter belegen standardmäßig die Atrium-Monitore
M01 bis M06. Die übrigen 14 Monitore bleiben als Anzeigeflächen verfügbar.
Jeder Fahrzeugfeed zeigt die tatsächlich im synthetischen Funkmodell empfangene
Kamerareferenz samt Aufnahmezeit, Aufnahmepose und damaliger gemeinsamer Szene.
Es handelt sich um lokal gerenderte Modellansichten. Die Hauptansicht zeigt
ausschließlich bereits ausgeführtes PVA, mit begrenztem Darstellungsverzug
und ohne Vorhersage über das berechnete Ende hinaus. Ein Testauftrag und die
auftragsbezogene Bestätigung gehören ausschließlich zu dieser Browsersitzung.
Reale Lasten, Geräteübergaben und Video-Netzwerklastmessungen bleiben offen.

Der Browseraufbau ist eine zusätzlich implementierte Zielunterstützung. Ein
erfolgreicher Paketaufbau ist noch keine Prüfung des öffentlichen Deployments,
der vollständigen Zielabdeckung oder einer realen Schutzfunktion. Die
separaten Browser- und Veröffentlichungsberichte binden jeweils die konkret
geprüften Bytes. Der normale manuelle Rundgang bleibt ohne aktive Flotte.

### Optionale gemeinsame Ansicht mit Labor 3.003

Der kompakte Browserbuild kann über `--lab3003-preview` den separat geprüften
ArmC-/CF01-Zyklus mit Rückgabe beider Gefäße und anschließender TR01-Laborrunde
in dieselbe Ansicht aufnehmen. Der Vorschauordner enthält `index.html`,
`preview-report.json` und `transfer-browser-check.json`. Der Build prüft die
exakten Vorschau- und Quellenprüfsummen sowie die gemeinsame Gebäude- und
Gerätebasis. Veraltete Nachweise sperren den Aufbau der gemeinsamen Ansicht.

Die Sitzung reserviert das Patrouillenziel OG3/R3_003. Patrouillen und
Testaufträge mit diesem Ziel warten. Andere Ziele bleiben verfügbar. Der
Laborzyklus startet erst bei aktiver Flotte, geladener Geometrie für OG3 und
bestätigten Modellstellungen der Laboreinrichtung. Erst nach der Rückgabe
beider Gefäße und dem erneuten Andocken von TR01 am Ende der Laborrunde
beantragt die Ansicht die Freigabe. Der Worker bestätigt sie mit der
Reservierungskennung der laufenden Sitzung. Die Ansicht meldet eine fehlende
oder abgelehnte Bestätigung und erlaubt keinen Neustart des Laborzyklus
innerhalb derselben Sitzung.

Im kombinierten Rundgang können Besucher den Aufzug an einem aktiven
Zugang rufen. Der gemeinsame Aufzugdienst reiht den Besucherruf zwischen
den Flottenaufträgen ein. Eine begonnene Flottenfahrt läuft bis zur
Freigabe der Kabine weiter. Sobald die Kabine für den Besucher bereitsteht
und die Türen vollständig geöffnet sind, kann man hineingehen, ein Geschoss wählen und
nach der Ankunft aussteigen. Im EG stehen dann beide aktiven Seiten offen.
Ein ausstehender Ruf lässt sich bei freier Schwelle zurücknehmen.

Während die Kabine für einen Besucher reserviert ist, warten Fahrzeuge
mit Aufzugbedarf auf ihre eigene Freigabe. Fahrten auf verfügbaren Wegen
und die Labordemo laufen weiter. Die Kamera bleibt während der Fahrt an
die berechnete Kabinenposition gebunden. Die Besuchsreservierung endet
erst mit beobachteter freier Türschwelle. Eine Pause im Flottenbedienfeld
pausiert auch den gemeinsamen Aufzug.

Python- und JavaScript-Tests prüfen die Quellbindung, Zielreservierung und
Freigabebestätigung. `tests/check_building_fleet_lab3003_browser.cjs` prüft das
vollständige lokale Paket in Chromium mit realer Browserzeit. Es protokolliert
gleichzeitige dargestellte Bewegung von ArmC beziehungsweise TR01 und der
Flotte, die Rückgabe beider Gefäße, die Wende und das erneute Andocken von TR01
sowie die quittierte Freigabe durch den Worker. Der Test legt einen mit der
WebGL-Prüfung prüfsummengebundenen Bewegungstrace ab.

`scripts/building_fleet_lab3003_clearance.py` verwendet den Trace für einen
eigenständigen geometrischen Nachweis. Die beiden Modelluhren laufen unabhängig.
Der Prüfer vergleicht daher jedes ausgeführte Flottenintervall mit der gesamten
Bewegungshülle von ArmC einschließlich Greifer und getragenen Gefäßen, CF01
einschließlich unterstützter und rotierender Gefäße, sowie dem TR01 mit Haube
und Kassette. Die Bewegungshüllen verwenden die Geometrie des Browserpakets
und begrenzen die PVA-Kurven über ihre Bézier-Kontrollpunkte. Für ein Fahrzeug
in der Kabine fließt die tatsächliche Aufzugbewegung ein. Zeitlücken im
ausgeführten Verlauf sperren den Nachweis. Überlappende Hüllen lassen das
Ergebnis offen. Die Abstandsuntergrenzen gelten für die Modellgeometrie der
beobachteten Sitzung und die darin erreichten Geschosse.

Der lokale Lauf am Gebäudemodell `building-stack-c031b24585f3` bestand in
Chromium 158 mit WebGL 2 und ANGLE Metal. Sechs leere Flottenfahrzeuge wurden
dargestellt. Beide Gleichzeitigkeitstests, die geordnete Rückgabe (`B2_Tube07`,
`B2_Tube01`), die 180°-Wende und die Freigabequittung bestanden. Seit Laden
der Seite bis zur bestätigten Freigabe vergingen 211,93 s Browserzeit. Die
Modelluhren erreichten 455,482 s für CF01, 733,348 s für TR01 und 114,800 s
für die Flotte. Dabei galten die Darstellungsfaktoren 4× für den Laborzyklus
und 8× für die Laborrunde.

Die geometrische Prüfung wertete 2.357 durchgehende Fahrzeugintervalle über
die gesamte aufgezeichnete Modellzeit aus. Die kleinsten konservativen
Abstände zur jeweiligen Laborbewegung betrugen 12,192 m für ArmC samt
getragenen Gefäßen, 13,152 m für CF01 samt unterstützten Gefäßen und 11,8838 m
für TR01 samt Haube und Kassette. In dieser Sitzung fuhren alle sechs
Flottenfahrzeuge im Erdgeschoss, während sich ArmC, CF01 und TR01 im
3. OG bewegten. Begegnungen auf derselben Etage waren kein Bestandteil des
Laufs. Die archivierten Dateien binden den Prüflauf an genau das verwendete
Paket und an den vollständigen Bewegungstrace. Die SHA-256-Angabe in den
Prüfberichten gilt für die entpackten JSONL-Bytes. `gzip -dc` stellt sie für
`--trace` des Prüfers wieder her. Das vollständige Browserpaket und die
zusätzlichen nativen Prüfberichte liegen lokal unter
`exports/qa/fleet-lab3003-f966bab/`.
[WebGL-Bericht](evidence/fleet-lab3003-f966bab/live-webgl-report.json) ·
[Kollisionsnachweis](evidence/fleet-lab3003-f966bab/dynamic-clearance.json) ·
[Bewegungstrace](evidence/fleet-lab3003-f966bab/live-motion-trace.jsonl.gz) ·
[Build-Bericht](evidence/fleet-lab3003-f966bab/browser-build-report.json) ·
[Laufzeitmanifest](evidence/fleet-lab3003-f966bab/runtime-manifest.json)

Der Laborzyklus ist synthetische Wiedergabe. Abnahme und Aufsetzen der Haube
bleiben abstrahiert. Abweichungen realer Geometrie, gemeinsame Geräteausführung,
Materialbuchung, Hardware, Schutzfunktionen und vollständige Abdeckung der
Flottenziele bleiben außerhalb dieses Nachweises.

### Rechenlast mit sechs Fahrzeugen

Ein lokaler Vergleich mit Seed `20261120` verwendete identische statische
Geometrie und dieselbe Laufzeit für beide Flottengrößen. Über 8,4 s Modellzeit
sank die Zahl der Fahrzeugscans von 1.680 auf 504. Die Scan-CPU-Zeit sank von
10,06 auf 4,77 s und die CPU-Zeit der gesamten Simulationsschritte von 33,90
auf 28,39 s. Die getrennt gemessene CPU-Zeit der Routenplanung sank von
13,02 auf 10,63 s. In je einem frischen Chrome-Lauf erreichte die Simulation
nach 55 s Wandzeit 3,6 Modellsekunden mit 20 und 4,8 Modellsekunden mit sechs
Fahrzeugen. Die erste sichtbare Fahrt begann nach 19,3 beziehungsweise 14,4 s.
Der Browserlauf mit sechs Fahrzeugen bestätigte zwei gleichzeitige Abfahrten
mit getrennten Bremsnachweisen und genau sechs Fahrzeugfeeds. Die Messungen
beschreiben die Startphase dieser lokalen Läufe.

### Fahrtempo in Kurven

Bei der ersten Patrouille von BF06 ab R0_013 (Seed `20261120`) begrenzte die
engste Stelle eines Bogens bisher das Tempo im gesamten Bogen. Für die leere
Patrouille kann der Planer jetzt am Ein- und Ausgang schneller fahren und am
Scheitel langsamer lenken. Dazu berechnet er auf derselben Mittellinie die Zeit
aus zurückgelegtem Weg und Richtungsänderung. Unter den zulässigen Vorschlägen
verwendet er eine schnellere Kurvenuhr nur dort, wo sich Zeit gewinnen lässt.
Die 1-ms-Ausgabe wird auf Geschwindigkeit, Beschleunigung und Ruck geprüft.
Der Regler prüft anschließend für jeden gefahrenen Schritt den aktuellen Scan
und eine vollständige Bremsung. Die Anzeige spielt weiterhin höchstens mit 1×.

Wenn die getrennten Ableitungsgrenzen eine Bremsung in der Kurve nicht
bestätigen, prüft der Regler die quantisierte kartesische Bahn dieses
Kandidaten, bevor er den nächsten betrachtet. Auch dann müssen die
Beobachtungsgrenzen und die Prüfung des gesamten Folgeschritts erfüllt sein.

| Abschnitt auf BF06s erster Route | Bisherige Modellzeit | Neue geplante Modellzeit |
| --- | ---: | ---: |
| Erster Bogen, 103° | 21,29 s | 10,87 s |
| Darauffolgende Gerade | 6,60 s | 6,08 s |
| Kehre, 160° | 101,35 s | 14,12 s |
| Vollständige nominale Route | 533,37 s | 385,53 s |

Ein früherer Entwurf plante die Kehre in 9,98 s. Im ersten Bogen erreichte BF06
aber einen Zustand, aus dem der Regler trotz 11,57 m freier Sicht keine
zulässige Bremsung nach dem nächsten Schritt fand. Die gewählte Kurvenuhr
lässt deshalb Reserve für die Beschleunigungs- und Ruckanteile beim Bremsen
in der Kurve. In Räumen und Türen gilt weiterhin die Zonengrenze von 0,30 m/s.
Eine separate Prüfung umfasste alle 28 Bögen und jeweils 80 mm vor und nach
jedem Bogen. An allen 4.637 Kontrollzeitpunkten des nominalen 50-ms-Rasters
(Phase 0) fand der Regler bei synthetisch freier Sicht eine zulässige
Anschlussbremsung. Die größte erforderliche Sichtweite betrug 9,31 m im
Kurvenabschnitt mit der Kennung 23. Die Stichproben decken mögliche
Zeitverschiebungen nach einem C2-Anschluss nicht ab.
Der vollständige Nominalverlauf bestand aus 1.084 Knoten. Die 33 Prüfintervalle
erfüllten die native projizierte Abstands-, Boden- und Heimplatzprüfung mit
1 mm zusätzlicher Reserve. Die berechnete Abweichung der Fahrzeughülle zwischen
Mittellinie und kartesischem Export blieb unter 0,992 mm. Bei der 160°-Kehre
folgt der Fahrzeugmittelpunkt einer sehr engen Kurve. Man sieht dort vor allem
die Drehung. Der lokale Regler durchfuhr sie mit freien synthetischen Scans in
306 aufeinanderfolgenden Schritten ohne Schutzstopp.

Die Tabelle umfasst auch die späteren geplanten Bögen. Die Dauer einer
tatsächlich abgefahrenen Mission hängt von Scans, Ressourcen und Freigaben ab.

Im früheren Profil mit exklusiver Flurfreigabe konnte BF06 als Inhaber der gemeinsamen Depotressource auf den ersten
3,039 m der ursprünglichen Route losfahren. Dieser vorab geprüfte Abschnitt
enthält den Bogen und die anschließende Bremsgerade. Die Übernahme der
vollständigen Route erfolgt auf der Geraden bei übereinstimmender Position,
Geschwindigkeit und Beschleunigung. BF01 darf gleichzeitig innerhalb seines
eigenen Depots bis 0,821 m vorfahren. Erst die spätere Ressourcenzusage erlaubt
ihm die Fahrt in den gemeinsamen Bereich. In der lokalen Ausführung mit dem
veröffentlichten Laufzeitpaket übernahm BF06 den Anschluss bei 2,236 m mit
0,299 m/s und erreichte den Beginn des nominalen Folgeabschnitts nach 20,70 s
Modellzeit. Nach 35,65 Modellsekunden hatte BF06 die ersten vier Meter ohne
Zwischenhalt zurückgelegt. BF01 und BF06 fuhren in 80 geprüften Schritten
gleichzeitig. Der beobachtete Lauf endet bei vier Metern.

Bei der Scanberechnung überspringt ein Strahl den Zellindex eines Körpers,
wenn sein gesamtes Reichweitensegment außerhalb des erweiterten umschließenden
Rechtecks auf derselben Seite liegt. In vier abwechselnd ausgeführten Läufen
mit je 70 Schritten sank die mediane CPU-Zeit von 12,40 auf 8,15 s. Alle
700 Scans je Lauf, Fahrzeugzustände, Planungsaufträge und Quittungen stimmten
im Vergleich überein. Diese Messung erfasst den nativen Simulationsmotor.
Die Browser-Wandzeit ist zusätzlich vom WebAssembly-Worker und der Darstellung
abhängig.

Im lokalen Chromium-Test des Veröffentlichungspakets bewegte sich BF06 nach
13,59 s Wandzeit (vorher 14,53 s). Bei 4,60 s Modellzeit fuhr es an der
früheren Haltestelle vorbei. Bei 4,80 s fuhr es mit 154 mm/s, der bisherige
Stand lag zu diesem Zeitpunkt bei 0,5 mm/s. BF01 und BF06 hatten bereits im selben
50-ms-Intervall getrennte Weiterfahrfreigaben. Alle 20 Fahrzeuge und
Kamerazuordnungen waren vorhanden. In den ersten 55 s erreichte die Fassung
4,60 s Modellzeit und zeigte 4,29 s an. Der frühere Stand erreichte 5,20 s
und zeigte 5,01 s an. Die Browsermessungen liefen auf einem auch für native
Prüfungen genutzten Rechner. Ein höherer Browserdurchsatz oder Echtzeitbetrieb
ist damit weiterhin offen.

Der [Prüfauftrag für Claude](building-fleet-speed-review.md) benennt den
Ausgangsstand, die Gegenbeispiele und die zu prüfenden Stellen.

### Statische Prüfmetadaten zwischen Python-Laufzeiten

Bei der ersten WebAssembly-Rekonstruktion der 3314 festen Routen unterschieden
sich 269 Felder ausschließlich in `portal_certificates[].yaw_rad`, jeweils
um höchstens eine binary64-ULP. Alle übrigen Routenfelder, Punkte, Ressourcen,
Typen und Vorzeichen von Null waren identisch. Diese Winkel sind
Prüfmetadaten; sie sind keine neue Fahrkurve. Die ursprünglichen Bytes und
der Hash der vollständigen Routenbank bleiben maßgeblich.

`building_fleet_browser_navigation.py` verwendet deshalb einen ausdrücklich
gebundenen Browseradapter. Zuerst führt er die unveränderte geometrische
Ableitung und deren frische Prüfungen aus. Er übernimmt anschließend nur
die ursprünglichen, gepinnten Winkelzeugnisse eines ansonsten bis auf diese
Felder bitidentischen statischen Routenobjekts. Jeder andere Unterschied
oder ein unbekanntes Objekt sperrt die Wiederverwendung. Der gewöhnliche
vollständige Routenbank-Hash und der bestehende Ressourcencache-Vertrag
werden danach unverändert geprüft. Alte Berichte werden nicht umgepinnt;
der Browserbericht hält die ursprünglichen und neu berechneten Hexwerte
dieser eng begrenzten Metadatenbindung separat fest. Die Quellenregel
`static_route_witnesses` benennt diese Ausnahme ausdrücklich. Fahrzeugmaße,
Punkte, PVA, Stützung, Abstände und Grenzwerte werden dadurch nicht geändert.

### Start und laufende Bahnvorbereitung

Der Browser zeigt den Ladebalken vor den eingebetteten Gebäudedaten und
startet dort den einzigen Sitzungsmotor. Beim Laden der Laufzeit zeigt der
Balken die empfangenen Bytes und die Zahl der geprüften Dateien. Beim Aufbau
der ersten 3D-Ansicht zeigt er die abgeschlossenen Arbeitsschritte. Danach
bleibt der Startstatus in der Szene sichtbar, bis sich der erste Transporter
nachweislich von seinem Startort bewegt. Bei Arbeitsschritten ohne bekannte
Gesamtmenge zeigt die Anzeige die laufende Tätigkeit.
Die erste Ansicht enthält die vollständige native Geometrie des EG und die
gemeinsamen Gebäudekörper. Die übrigen Geschosse werden nach tatsächlichem
Fahrtbeginn im Hintergrund geladen; die Vereinigung enthält dieselben
Körper und Dreiecke wie die vollständige Welt. Ein Wechsel oder freier
Kameragang in ein noch nicht geladenes Geschoss wartet auf dessen geprüfte
Geometrie. Die Physik verwendet ihren eigenen vollständigen, quellgebundenen
Geometrievertrag.

`building_fleet_runtime_cache.py` stellt die bisherigen Geometrieklassen aus
offenen JSON- und Zahlenfeldern wieder her. Ganze native Körper bleiben
erhalten; nur unbewegte Körper außerhalb sämtlicher erreichbarer
Fahrzeughöhenbänder dürfen entfallen. Bewegte Körper, Bodenflächen,
Rasterbezug, native Hindernisflächen und exakte Strahlindizes bleiben gebunden.
Geschossdaten werden vor ihrer ersten Verwendung geprüft und materialisiert.
Die statische Wahrnehmungsgrenze darf mit ihren unveränderten mathematischen
Operationen wiederverwendet werden; sie ist kein Scan und keine Fahrfreigabe.
Ein aufgezeichneter Fahrzeugzustand, Auftrag oder Transfer gehört nicht in
diesen Cache.

Die längere Bahnvorbereitung läuft in einem zweiten Worker ohne eigene
Weltzustandsmaschine. Er erhält ausschließlich den eigenen, bereits
zugesagten Auftrag mit Quell-, Aktions- und Freigabebindung. Der Sitzungsmotor
läuft währenddessen weiter. Sobald der Sitzungsmotor die gemeinsamen
Laufzeit- und Paketdateien geladen und geprüft hat, beginnt der Planer
parallel zum Aufbau der Simulationswelt mit dem Depotgeschoss.
Die weiteren Geschosse werden bei ihrem ersten Zugriff geprüft.
Eine erste gerade Teilstrecke darf nur innerhalb
der bereits eigenen Ressource beginnen und benötigt ihre eigenen Grenz-,
Boden- und nativen Abstandsprüfungen. Sie behält die vollständige ursprüngliche
Fahrt und deren Ziel; ihr Planungshorizont ist kein Missionsabschluss.
Alle ausgeführten Schritte benötigen weiterhin den vollständigen nächsten
Fahrabschnitt des aktiven Reglertakts samt anschließender Bremskurve gegen
denselben Scan.
Auch die gesamte Rückfallbremsung muss innerhalb des geprüften Horizonts liegen.

Eine Fortsetzung während der Fahrt benötigt einen geprüften C2-Anschluss am
tatsächlich beobachteten PVA-Zeitpunkt. Ein verspätetes oder inzwischen
unpassendes Ergebnis ersetzt die bestehende Bremsfreigabe nicht. Ohne
rechtzeitige Fortsetzung bremst das Fahrzeug innerhalb des Horizonts und
wartet; ein erneuter Anschluss aus bestätigtem Stillstand kann danach
geprüft werden. Aufträge, Buchten, Aufzugbeobachtungen, Türfreigaben und
Bench-Sperren bleiben beim Sitzungsmotor. Die Worker übertragen die inneren
JSON-Nachrichten unverändert als Text, damit Zahlenarten und vorzeichenbehaftete
Nullen in den exakten Prüfbindungen erhalten bleiben.

Für eine Fahrt mit geprüfter Startgerade berechnet der Planer die gesamte
Nominalkurve einmal. Seine erste Antwort enthält den Fahrverlauf und die
Tür- und Ressourcenbezüge bis zum Ziel sowie den Geometrienachweis für den
ersten Abschnitt. Jeder weitere Nachweis beginnt genau am zuletzt bestätigten
Knoten und umfasst höchstens 32 ursprüngliche Kurvenintervalle. Die native
Abstands- und Bodenprüfung gilt für jeden Abschnitt. Im Depotgeschoss prüft
der Planer außerdem die Abstände zu den festen Heimplätzen. Die Freigabe
wächst erst, wenn Quellstand, Fahrzeug, Aktion, Generation, Geschoss,
Programmprüfsumme, Knotenbereich und ursprüngliche eigene Zusagen stimmen.
Bis zur Freigabemarke verwendet die Geometrieprüfung die Wartebucht und die
Aufzugstufe vom Aktionsbeginn. Hinter der Marke prüft sie die freigegebene
Bucht als Hindernis, auch wenn der Planer den Abschnitt vor der Freigabe
berechnet. Der Sitzungsmotor akzeptiert die geänderte Zusage erst, nachdem
der Fahrzeugkörper nachweislich aus seiner Bucht ausgefahren ist. Der Nachweis
bindet dieselbe Fahrt, Aktionsgeneration und Freigabemarke sowie den vollständigen
Wechsel dieser einen Buchtenzusage. Der vollständige Erstbescheid und
Aufzugaktionen benötigen weiterhin ihre ursprünglichen Zusagen.
Wechselnde Durchfahrtszusagen prüft `ResourceGate` bei jedem Fahrschritt
anhand des aktuellen Zustands.

Je Fahrzeug ist höchstens ein Prüfauftrag gleichzeitig ausstehend. Anschlüsse
an den beobachteten Fahrzustand haben Vorrang. Unter den weiteren Abschnitten
wird zuerst das Fahrzeug mit dem bei Anforderung kleinsten Abstand zwischen
Bremsende und geprüftem Horizont bedient. Ein abgelehnter Abschnitt erscheint
mit Grund in der Fahrzeugtabelle. Der letzte gültige Horizont begrenzt
weiterhin die Fahrt und die gesamte Rückfallbremsung. Ein Wiederanlauf aus
Ruhe erfordert einen geprüften Anschluss, eine freie Ressource und einen
frischen freien Scan. Aufzugaktionen benötigen vor Fahrtbeginn den bisherigen
vollständigen Einzelnachweis.

Die Darstellungsnachrichten folgen der gewählten Bildrate; die internen
Reglerschritte laufen auch ohne neue vollständige Darstellungsnachricht.
Die Anzeige schätzt aus neu eingetroffenen Modellzeiten und ihrer tatsächlichen
Ankunftszeit, wie schnell sie die ausgeführte Bewegung abspielen kann.
Der Regler der Anzeige strebt 0,3 Modellsekunden Puffer an. Er spielt mit
höchstens einfacher Echtzeit und nur bis zum Ende der empfangenen Kurve.
„Simulation rechnet“ kennzeichnet einen aufgebrauchten Puffer. Modellzeit,
Anzeigezeit, vergangene Wandzeit und Wiedergabefaktor sind getrennt ablesbar.
Der Diagnosezustand enthält zusätzlich die gemessenen Rechenzeiten des
Sitzungsmotors und der einzelnen Planerphasen.
Unveränderte geometrische Abstände werden nur mit exakten Eingaben
wiederverwendet. Besitz, Stillstand, aktuelle Bewegungshüllen und die
Weiterfahr-/Bremsprüfung werden weiterhin bei jedem Schritt ausgewertet.
Optional erzeugt `--python-bytecode-compiler` aus den mitgelieferten Originalen
quellhashgeprüfte Python-Importdateien. Größe, Prüfsumme, Quellhash,
Bytecodeversion und Laufzeitkompatibilität werden vor dem Import geprüft.

Die frühere vollständige lokale Browserprüfung beobachtete die erste Bewegung
nach **7,56 s** und ihre erste native Bildschirmdarstellung nach **7,80 s**
ab Seitenaufruf. Alle 20 Kamerazuordnungen und physischen Monitorflächen,
das Laden aller Geschosse, Pause/Fortsetzung, Testrekrutierung und ein
tatsächlich übernommener C2-Anschluss aus der Hintergrundberechnung bestehen.
Die zusätzlich gesetzte 5-Sekunden-Marke wurde verfehlt und bleibt offen;
dies ist kein vollständiger Missions- oder Hardware-Nachweis. Originalbericht
und unveränderte Messwerte liegen unter
`exports/building-fleet/background-startup-0b10fe1/full-r7/`.

**Lokaler Kontinuitätstest mit Seed 20261120.** Ein neuer Chromium-Prozess
öffnete je Fassung den vollständigen Rundgang mit leerem Browsercache.
Ein Beobachter erfasste die Workerzustände und die dargestellte Modellzeit
pro Browserbild. Als erste Bewegung zählt eine Ortsänderung von mindestens
1 mm. Ein Anzeigestillstand bei vorhandener Bewegung im Puffer
(`display_freeze`), ein aufgebrauchter Puffer (`buffer_underrun`) und ein
im Modell tatsächlich ruhendes Fahrzeug (`real_stop`) sind getrennt messbar.
Die alte Fassung meldete weder den Haltegrund noch die Warteschlangenposition.

In der Zwischenfassung mit früherem Planerstart stand BF06 nach der Abfahrt
bei 0,821 m. Der vollständige Prüfauftrag war noch offen. Von 66,14 s
Wandzeit entfielen 30,61 s auf die native Geometrie, 3,50 s auf die Heimplätze,
17,57 s auf die Kurvenberechnung, 2,38 s auf deren zeitliche Anpassung und
11,38 s auf Ressourcen- und Türbezüge. Diese Messung begründet die
abschnittsweise Geometrieprüfung. Die synchrone Prüfung der Startgeraden
benötigte 1,02 s im Kontrolllauf und 0,94 s in der Zwischenfassung. Dort
war der Planer erst 1,64 s nach Beginn der Starterarbeit bereit. Daher
verbleibt die Prüfung der Startgeraden beim Sitzungsmotor.

Der Sitzungsmotor benötigte in der Zwischenfassung während aktiver Planung
durchschnittlich 0,165 s Rechenzeit je 50-ms-Schritt (395 Schritte), bei
bereitem, untätigem Planer 0,461 s (20 Schritte). Die Phasen enthalten
unterschiedliche Fahr- und Startzustände. Ein isolierter Einfluss der
Planerlast auf die Schrittzeit lässt sich daraus nicht bestimmen.

Die folgende Tabelle vergleicht die ersten 55 s Wandzeit. Modell- und
Anzeigezeit stammen aus der letzten verfügbaren Beobachtung im Fenster.
Die beiden Faktoren geben den mittleren Zeitfortschritt während der
laufenden Simulation bzw. Darstellung an.

| Messgröße | Ausgangsstand mit Zeitmessung | Früher Planer und gepufferte Anzeige | Zusätzlich abschnittsweise Freigabe |
|---|---:|---:|---:|
| Erste Bewegung ab Seitenaufruf (Wandzeit) | 14,37 s | 16,18 s | 13,17 s |
| Erreichte Modellzeit / Anzeigezeit | 9,20 / 8,99 s | 8,80 / 8,12 s | 6,80 / 6,33 s |
| Modellsekunden / Wandsekunde | 0,189 | 0,193 | 0,142 |
| Angezeigte Modellsekunden / Wandsekunde | 0,187 | 0,179 | 0,133 |
| Anzeigestillstand bei gepufferter Bewegung (Episoden / Wandzeit) | 31 / 4,28 s | 2 / 0,03 s | 4 / 0,17 s |
| Aufgebrauchter Puffer (Episoden / Wandzeit) | 28 / 27,10 s | 3 / 3,48 s | 4 / 2,27 s |

BF06 wartete in der Endfassung zunächst auf einen freien Scan. Ein zweiter,
kurzer Halt blieb an der Grenze der Startgeraden. Vom beobachteten Stillstand
bis zur nächsten beobachteten Bewegung vergingen 1,12 s Wandzeit (5,0 bis
5,2 s Modellzeit). Mit dem früheren vollständigen Prüfauftrag lagen zwischen
diesen beiden Beobachtungen 35,99 s Wandzeit (5,0 bis 20,6 s Modellzeit).
Die übrigen 19 Fahrzeuge warteten auf die von BF06 gehaltene Depotressource.

Die erste Teilfreigabe beanspruchte 30,33 s Planerzeit, ihr C2-Anschluss
weitere 0,56 s. Nach 86,98 s Wandzeit war die gesamte erste Route bis
59,195 m geprüft. Der bestätigte Horizont wuchs von 1,240 m bis zum Ziel
mit durchschnittlich 1,29 m je Wandsekunde. Diese Messung liegt unter der
freien Profilgrenze von 1,45 m/s. Im letzten beobachteten Fahrzeugzustand
nach 90,75 s Wandzeit hatte BF06 1,010 m zurückgelegt. Die Modellzeit betrug
12,20 s, die Anzeigezeit 11,72 s. Der momentane Wiedergabefaktor reichte
von 0 bis 0,897. Es gab keinen Sprung zu einer späteren Anzeigezeit.

Der Kaltstart der Endfassung lag 1,20 s unter dem Kontrolllauf und 5,61 s
über der historischen Messung von 7,56 s. Auslieferung und Rechnerlast
unterscheiden sich zwischen den Einzelmessungen. Der menschliche
Geschwindigkeitsvergleich, die tatsächliche Ankunft am Ziel sowie
Hardware- und Sicherheitsqualifikation bleiben offen. Der lokale Vergleich
und die Zeitreihen liegen unter `exports/building-fleet/bf01-live-continuity/`
in `browser-comparison.json`, `final-live.json` und der zugehörigen
`.trace.json.gz`. Das dabei geprüfte Browserpaket liegt in `final-browser/`.

Der spätere Vergleich der Depotausfahrten verwendete Seed 20261120 und
frische Chromium-Sitzungen. Im seriellen Kontrolllauf fuhr BF06 in
62,40 s Modellzeit 6,867 m (179,60 s Wandzeit). Im Lauf mit zwei
Ausfahrten bewegte sich BF06 nach 5,28 s Wandzeit. Nach 16,13 s
Wandzeit fuhren BF06 in R0_013 und BF01 in R0_004 im selben
Modellschritt von 4,15 bis 4,20 s. Beide Regler bestätigten anhand
ihres eigenen Scans von 4,00 s Modellzeit den folgenden Bremsweg.
BF01 wartete ab der Beobachtung bei 8,20 s Modellzeit an der
0,821-m-Grenze auf BF06. Weitere 18 Fahrzeuge standen am Heimplatz.
Alle 20 Kameras lieferten Bilder. Der Browserlauf endete bei 15,40 s
Modellzeit nach 60,96 s Wandzeit. Der Integrationstest prüft die spätere
Übergabe und das Wiederanfahren derselben Mission an einem kürzeren
Beispiel mit vorgegebenem Geometrieprüfergebnis. Die Messungen stehen in
`exports/building-fleet/bf01-live-followup/merged-180s.json` und
`concurrency-r2.json` im selben Verzeichnis.

Ein separater Lauf desselben Browserpakets in CPython folgte Seed
20261120 bis zur ersten tatsächlichen Flurübergabe. Bei 535,05 s
Modellzeit erreichte BF06 seinen Heimplatz in R0_013 und BF01 erhielt
die Flurfreigabe. Bei 535,30 s fuhr BF01 mit seiner ursprünglichen
`mission-1` und `booking-1` über die bisherige Grenze hinaus. Sein
eigener Scan von 535,10 s deckte den Schritt und die Bremsung bis
829,37 mm bei einem geprüften Horizont von 13,765 m ab. Alle 41
Planergebnisse wurden angenommen. Der Lauf dauerte 895,14 s Wandzeit
und endete beim beobachteten Wiederanfahren. Der Prüfbericht liegt unter
`exports/building-fleet/bf01-live-followup/live-r2-native-handover-through.json`.

Die Browserquelle bindet zusätzlich
`model/building-fleet-browser-python.shared.json`. Dessen fünf unveränderte
Pyodide-Kerndateien werden mit ihren Originalprüfsummen von derselben Website
geladen; Herstellerlizenzen und der in dieser Quelle geführte Hinweis auf den
verfügbaren Quelltext werden mit veröffentlicht. Python und Modellpaket laden
parallel. Inhaltlich adressierte Dateien dürfen den HTTP-Cache nutzen;
Größe und SHA256 werden auch bei einem Cachetreffer geprüft. Das ist weiterhin
eine neue lokale Browsersitzung, kein gehosteter Simulationsdienst.

Der optionale Ressourcencache `/2` bindet die vollständige ursprüngliche
Konstruktion aller statischen `Path`-Objekte mit typ- und bitgenauen
Eingangsprüfsummen. Seine Wiederherstellung rekonstruiert die tatsächlichen
Konfliktflächen und prüft Quellen, Routenbank und Abschlussbedingungen;
ungenutzte Abtasttabellen dieser bereits geprüften statischen Wege werden
nicht nochmals aufgebaut. Der alte Cache `/1` behält seine vollständige
Konstruktion. Neue Kompatibilitätsberichte belegen die Gleichheit der
statischen Daten separat, einschließlich aller 3314 Wege und 2117104
Abtastintervalle. Historische Berichte bleiben unverändert. Ein solches
Ergebnis ist kein neuer vollständiger Flotten- oder Bewegungsnachweis.

Aufzugöffnung, Topologie und Startbelegungsraster werden aus der bereits
quellen- und artefaktgeprüften Welt übernommen. Welt, Fahrzeughöhe,
Bodenbank und Auflösung müssen exakt passen. Die unabhängige
Geometrieprüfung ohne diese Navigation behält ihren eigenen Aufbau.
Tatsächliche native Hindernisflächen, die Prüfung der Anfangsbelegung sowie
die Abstands- und Bodenprüfung jeder neu geplanten Kurve bleiben erhalten.

Die nominale Kurvenanpassung verwendet ihre funktionalen Rampen-,
Geometrie-, Zonen- und Endereignisse sowie die zusätzlichen Knoten in
gekrümmten Abschnitten. Ein regelmäßiger 50-ms-Knoten wird nicht zusätzlich
allein zur Anpassung einer nominalen Kurve eingefügt. Zeitquantisierung,
vollständige Polynomgrenzen und Kein-Halt-Prüfung bleiben verbindlich;
die so neu angepassten Kurven benötigen ihre eigenen Geometrieprüfungen.
Schutzbremsung und Wiederanlauf behalten ihre bisherigen regelmäßigen
Anpassungsknoten. Der Regler beobachtet und prüft weiterhin jeden nächsten
höchstens 50-ms-Schritt samt vollständiger Anschlussbremskurve gegen
denselben vorhandenen Scan. Modellzeit wird nicht beschleunigt.

Die native Intervallprüfung beginnt mit Gruppen von höchstens 32 bestehenden
Kurvenabschnitten. Eine Freigabe benötigt weiterhin die vollständigen
Polynomgrenzen aller enthaltenen Abschnitte, native Abstände und die
vollständige aufgeweitete Bodenstützung. Ein nicht bewiesener Gruppenbereich
wird zunächst an den ursprünglichen Knoten geteilt; anschließend gilt die
bisherige Unterteilungstiefe je ursprünglichem Abschnitt. Das verändert
keine Abstandsschwelle, Bodenregel, Türfreigabe oder Bench-Sperre.
Zusätzlich werden ausschließlich identische, unveränderliche PVA- und
Koeffizienteneingaben in begrenzten Prüf-Caches wiederverwendet. Andere
Eingaben erhalten die ursprüngliche gemeinsame Mathematik; deren Quellen
und die Bewegungsgrenzen werden nicht geändert.

Die frühere Browsermessung vor dieser Hintergrundvorbereitung beobachtete
die erste Ausführungsnachricht nach 31,9 statt 193,5 s, die erste Bewegung
von mindestens 1 mm nach 71,2 statt 475,7 s und die Vorbereitung der ersten
nominalen Kurve in 34,9 statt 278,3 s. Die geplante Modellzeit dieser ersten
Fahrt blieb bei 530,384 s. Das sind einzelne Messungen der minimalen
Worker-Testseite; das Modellpaket kam lokal, die frühere Python-Laufzeit vom
CDN und die neue vom selben Ursprung. Download der vollständigen
Gebäudeansicht, parallele Rechnerlast und öffentliche Auslieferung sind
gesondert zu betrachten. Die Rohdaten und der Vergleich liegen lokal unter
`exports/building-fleet/startup-performance-586ff76/` in
`before/measurement.json`, `after-final/measurement.json` und
`comparison-final.json`. Auch die neue Fassung hat noch eine sichtbare
Vorbereitungsphase; eine sofortige Fahrt oder Echtzeit des Gesamtlaufs ist
damit nicht nachgewiesen. Die öffentliche Fassung wird separat auf
tatsächliche Bewegung und alle 20 physischen Monitorflächen geprüft.

## Experimentelle Teilvorschau

**Historischer Prüfstand:** Die frühere BF01-Seite zeigte eine ausdrücklich
**experimentelle Teilvorschau** der aufgezeichneten Fahrt von 0 bis 1188,1 s mit allen
20 Fahrzeugen. Fahren, Warten und Parken folgen der Aufzeichnung; die
Fahrzeuge sind nicht ständig gleichzeitig in Bewegung. Der Browser berechnet
keine neue Fahrt. Die Aufzeichnung endet mit unvollständiger Zielabdeckung;
ein sichtbarer Hinweis und der Endzustand kennzeichnen diese Grenze.
Zwei Stationsbesuche sind protokolliert.
Die spätere BF09-Fahrt ist darin noch nicht enthalten; deren Ruckkorrektur
ist durch die separate vollständige Kurvenregression geprüft.

Der erneute Seed-Lauf auf `596d801` wurde kontrolliert unterbrochen, um
die Entwicklungsansicht mit begrenzter Funktionsprüfung bereitzustellen.
Alle 20 aufgezeichneten Trajektorien reichen gemeinsam bis 1188,1 s.
Originaldaten, Laufzeitquellen und Unterbrechung bleiben unverändert;
der Darstellungsadapter bindet seine eigenen Quellen separat. Er übernimmt
die vorhandenen PVA-Knoten, empfangenen Meldungen und Kamerareferenzen mit
ihren synthetischen Aufnahmeposen.
Der normale Rundgang und der strenge Vollprogramm-Builder bleiben erhalten.

Diese historische BF01-Seite verbindet die bewegten Fahrzeugmodelle mit den 20
physischen Bildschirmen der [Foyer-Kamerawand](foyer-camera-wall.md#flottenansichten-in-der-experimentellen-bf01-vorschau).
Die Startbelegung ordnet M01 bis M20 jeweils BF01 bis BF20 zu; die vorhandenen
Monitor- und Kamera-IDs werden wiederverwendet. Die Bilder entstehen aus den
gespeicherten Aufnahmeposen der bis dahin empfangenen Kamerareferenzen. Sie
sind historische synthetische Modellansichten, keine realen Videos. Ohne
empfangene Referenz bleibt ein Platzhalter. Aufnahmezeit, Empfangszeit und
Alter in der Wiedergabemodellzeit werden von der Zeit seit der letzten
Browserbildberechnung unterschieden. Die manuell bedienbare Normalansicht
bleibt ohne Flottenbindung und behält ihre bisherige Monitorbelegung.

Für den bisherigen Vorschau-Stand bestehen 385 BF01-Tests und ein separat
ausgeführter nativer Fall sowie alle 22 FreeCAD-Hüllentests. Die neue
Monitoranbindung ist zusätzlich begrenzt im Browser geprüft: 20 native
Bildschirmflächen mit zugeordneten Texturen, empfangene Aufnahmen derselben
Modellzeit, Fahrzeugbewegung, Pause, Rückwärtssuche, Quellenwechsel,
Fahrwegtürsperre und Aufzeichnungsende. Die Kamerapässe erzeugen weder
rekursive Monitorbilder noch WebGL-Texturfeedback.
Dies ist **kein vollständiger Flotten-, Zielabdeckungs-, nativer Bewegungs-
oder unabhängiger Exportnachweis**. Diese Nachweise bleiben offen; ein
Entwicklungsfehler in der Vorschau wird nicht als bestandener Lauf behandelt.
Die lokalen Originale und die Unterbrechungsquittung liegen unter
`exports/building-fleet/jerk-01c7cff/full-seed-r3/` beziehungsweise
`full-seed-r3-interruption-r1/` im selben Ausgabeordner.

Die 60 Körper der Foyer-Kamerawand sind bereits Bestandteil der geprüften
Welteingabe mit 5788 Körpern. Die Monitoranbindung ergänzt nur die Darstellung;
Gebäude, Kamera- und Fahrzeugmesh sowie die 216 Laufzeitpins des R3-Standes
werden unverändert wiederverwendet. Die getrennten Darstellungsquellen werden
neu gebunden. Historische Berichte bleiben bytegleich erhalten; ältere
Freiraum-, Boden- und Fahrtnachweise gelten weiterhin nur für ihren jeweiligen
Quellstand. Der vollständige Flottennachweis bleibt **unproven**.
Die Eismaschine im Labor 3.016 gehört ebenfalls zur Welteingabe. Die gemeinsame
Anzeige erzeugt keinen neuen Flotten- oder nativen Gesamtbewegungsnachweis.

Die separate L01-Verbindung wurde am früheren Gebäudestand geprüft. Mit der
Labormöblierung und den nach außen öffnenden Labortüren sind die Gebäude- und
Rundgangbindungen in beiden BF01-Quellen aktualisiert. Die daraus neu abgeleitete
L01-Verbindung benötigt neue Kurven-, Boden- und native Abstandsnachweise;
die folgenden Messwerte und Prüfberichte beschreiben ausschließlich den alten,
jeweils gepinnten Stand. Historische Berichte werden nicht umgepinnt.

Die anschließend vom Eigentümer angeforderte Schwellenkorrektur ergänzt
Kabinen- und Landeschwellen mit angenommenen 8 mm Trennspalt. Der frühere
breite bodenlose Streifen ist damit ein historischer Befund. Die neue native
Nachmessung am Startstand `84c61cb` bestätigt die 8-mm-Fuge an allen fünf
aktiven Ports. Die neue Stützregel und ihre Grenzen stehen im folgenden
Abschnitt; eine bestandene Portprüfung qualifiziert keinen vollständigen
Flottenlauf.

<a id="aktive-lokale-patrouille-und-transporterrekrutierung"></a>

## Aktive Patrouille und Transporterrekrutierung

`model/building-fleet-patrol.shared.json` ergänzt einen ausdrücklich gewählten
aktiven Testmodus. Die Browserfassung und der optionale lokale Python-Dienst
sind getrennte Laufzeitadapter für denselben Motor. Das Patrouillenprofil
setzt `vehicle_count` auf sechs. Beide Adapter verwenden dieselben
Modellquellen, Fahrgrenzen, anonymen Scans, schrittweisen Weiterfahr- und
Bremsnachweise, Bodenprüfungen und Aufzugdienste.
Die sechs Fahrzeugkennungen nutzen die vorhandenen geprüften Heimplätze.
Die übrigen Plätze sind frei von simulierten Fahrzeugen. Ältere aktive Profile
ohne `vehicle_count` starten die gesamte ursprüngliche Flotte.

Die Patrouille endet nicht nach der ersten Zielabdeckung. Erlaubte Ziele
werden pro Fahrzeug erst vergeben, nachdem dessen erste synthetische
Kameraaufnahme tatsächlich empfangen wurde. Andere Fahrzeuge müssen dafür
noch keine Aufnahme geliefert haben; der Gesamtstatus meldet weiterhin,
ob die Erstaufnahmen aller aktiven Fahrzeuge eingegangen sind. Die erste Wahrnehmungsmeldung
entsteht unmittelbar nach dem tatsächlichen Empfang des ersten verzögerten
Scans; danach bleibt der bestehende Meldetakt erhalten. Sensor- und
Funklatenzen, frische Scans und Weiterfahr-/Bremsnachweise bleiben verbindlich.
Das ältere Profil `first_received_camera_frames` behält seine gemeinsame
Startfreigabe nach allen empfangenen Erstaufnahmen der aktiven Flotte. Danach werden die Ziele
nach dem ältesten **empfangenen** Besuch ausgewählt; bei gleicher
Besuchszeit zählen ausstehende Aufträge und die bestehende Seed-Auswahl.
Geplante Ankünfte setzen das Besuchsalter nicht zurück. Das sind die 19
vorhandenen BF01-Ziele und ihre Verbindungswege, keine Behauptung einer
lückenlosen Sichtabdeckung aller Gebäudeflächen. K0_013, Treppenkern,
Bench-Schutzbereiche und andere ausgeschlossene Zugänge bleiben gesperrt.

### Frühere Patrouille mit exklusiver Flurfreigabe

Die folgenden Abfahrtsnachweise beziehen sich auf das frühere Freigabemodell.
In diesem Modell teilen sich die beiden EG-Depots eine Flurfreigabe. Die Räume R0_004
und R0_013 gehören zur selben exklusiven Ressource
`EG.resource.0e0d9d15541065e1`. Ein nachvollzogener Abschluss ihrer
199 Aliase umfasst zehn Verbindungen aus Raum- und Türnachbarschaft, 187
positive Überlappungen von Schutzflächen und eine weitere Verbindung über
überlappende Fortschrittsintervalle. Die beiden Depots sind bereits über
ihre Türen und die Schutzflächen der Flure miteinander verbunden.
Bei Seed 20261120 belegt BF06 diese Ressource auf seiner gesamten ersten
Route von 59,195 m. Der Endpunkt seiner ersten geprüften Geraden liegt
bereits bei 0,821 m. Im Live-Zustand lässt sich ablesen, welches Fahrzeug
die Ressource hält, welches anfragt und an welcher Stelle der Warteschlange
es steht. Die vollständigen Alias- und Geometriebezüge stehen im lokalen
Prüfbericht `exports/building-fleet/bf01-live-continuity/depot-closure.json`.

Mehrere Transporter können gleichzeitig auf ihrer ersten Geraden im eigenen
Depot vorfahren. Jede Gerade einschließlich Fahrzeughülle und Bremsreserve
muss innerhalb des Depots liegen. Ihr Abstand berücksichtigt die gesamte
Bahn des Flurinhabers und aller vor ihm vorgemerkten Transporter, einschließlich
Rückwegen. Dabei gilt auch die aus der Quelle abgeleitete Sensorreserve.
Auf Geraden lassen sich die rechteckigen Fahrzeughüllen prüfen. An Kurven
und Übergängen umfasst die Hülle den vollen Fahrzeugradius und den aus dem
Geschwindigkeitslimit abgeleiteten Weg zum nächsten Stützpunkt. Der Motor
prüft dieses Limit an den tatsächlich aufgezeichneten 50-ms-Kurven. Weiterhin
braucht jeder ausgeführte Schritt einen eigenen Scan, der den anschließenden
Bremsweg abdeckt. Potenziell verlassene Heimplätze sind bei der Auswertung
verzögerter Scans als feste Oberflächen ausgeschlossen.

Die Flurfreigabe bleibt exklusiv. Wenn ein Transporter vorgerückt ist,
behält der Inhaber die Freigabe bis zur beobachteten Ankunft am Heimplatz
oder an der gebuchten Wartebucht, auch zwischen Abschnitten derselben Ressource.
Der nächste vorgemerkte Transporter setzt dann dieselbe Mission aus seinem
tatsächlichen Bewegungszustand fort. Am Ende einer privaten Geraden wartet
er bei Bedarf im Stillstand. Ab der ersten Übergabe ist die Gruppe geschlossen.
Danach erhält der Kopf der regulären Warteschlange die Flurfreigabe.

Im lokalen Startlauf mit sechs Fahrzeugen und Seed `20261120` fuhren BF01,
BF04 und BF06 in 34 aufeinanderfolgenden 50-ms-Schritten gleichzeitig.
Die unabhängige Intervallprüfung ergab mindestens 85,046 mm Fahrzeugabstand.
BF04 hielt nach 115,321 mm innerhalb seiner geprüften Geraden an. Dieser Lauf
erfasste die Abfahrt bis zum ersten Wartepunkt von BF04.

### Transportaufträge

„Transport anfordern“ erzeugt einen priorisierten **leeren Testauftrag** aus
Testabholung und Testabgabe an zwei vorhandenen Raumzielen. Geeignete
Fahrzeuge geben eigene skalare Ankunftszeitschätzungen ab. Die Auswahl
verwendet die vorhandene Routenlänge, Quellgrenzen und aggregierte
Aufzugzeiten statt des direkten räumlichen Abstands. Die Schätzung ist
keine Ankunftszusage. Fahrzeuge kennen weiterhin keine fremden Positionen.

Ein Fahrzeug wird nur an einer beobachteten stationären eigenen Grenze
rekrutiert: ohne laufende Fahrt, Kabinenbelegung, unbestätigten Auftrag oder
offene fremdgeschossige Buchung. Bereits verpflichtete Fahrten werden zu Ende
geführt; bei fehlendem Kandidaten bleibt der Testauftrag sichtbar vorgemerkt.
Ein ausstehender Testauftrag verhindert neue nachrangige Patrouillenzusagen,
bis ein Kandidat verfügbar wird. Auftragskennung und Fahrzeugzuordnung
bleiben erhalten; ein wiederholter Request erzeugt keinen zweiten Auftrag.
Bereits empfangene, noch nicht gestartete lokale Patrouillen werden mit ihrer
ursprünglichen Kennung und Quittung zurückgestellt. Nach dem Testauftrag
werden sie fortgesetzt. Liegt die Testabgabe auf einem anderen Geschoss,
führt zuerst eine neue regulär gebuchte Rückkehrinspektion zum ursprünglichen
Geschoss; die alte lokale Zusage wird nicht in einen fremdgeschossigen
Auftrag umgedeutet.
Geschosswechsel benötigen unverändert ihre eigenen atomaren Buchtenzusagen.
Erst empfangene Missionsquittungen und Besuchsabschlüsse führen die beiden
Teststufen weiter; danach wird das Fahrzeug wieder für Patrouillen verfügbar.
Die Ankunft ist eine Durchfahrtbeobachtung, kein Halt zum Be- oder Entladen.

Die aktiven Atriumbilder verwenden die tatsächlich empfangenen Kameraposen
mit der damaligen gemeinsamen Fahrzeug- und Aufzugstellung. Ein
Verbindungsfehler lässt die zuletzt ausgeführten Stellungen stehen. Der
Browser extrapoliert keine ungeprüfte Fahrt. Eine geschlossene Fahrwegtür
fordert eine Pause des ganzen Sitzungsmotors an; ein manuell gesetzter
Pausenzustand bleibt beim Wiederöffnen erhalten. Diese Browserbedienung ist
keine qualifizierte Schutzfunktion. Modellzeit und tatsächliche Laufzeit
bleiben getrennt; rechenintensive Prüfungen können langsamer als Echtzeit sein.

Ein lokaler Einstieg mit bereits erzeugten, quellgebundenen Artefakten ist:

```bash
python3 scripts/run_building_fleet_patrol.py \
  --walkthrough-export exports/building-fleet/jerk-01c7cff/walkthrough-r1 \
  --camera-report exports/generated/tr01-awareness-ccd729bbb881-r2/build-report.json \
  --vehicle-mesh exports/building-fleet/support-680652f/native-vehicle-mesh.json \
  --navigation-cache exports/building-fleet/jerk-01c7cff/navigation-r1 \
  --resource-cache exports/building-fleet/jerk-01c7cff/resource-catalog-r2 \
  --output-dir exports/building-fleet/patrol-local-new
```

Der Dienst bindet ausschließlich `127.0.0.1` und meldet seine lokale URL.
Ausgabeverzeichnisse müssen neu sein. Vorhandene Caches werden nur bei
unveränderten Quellen verwendet; sie sind keine neuen Bewegungsnachweise.
Ein optionaler `--graph-cache-report` beschleunigt den erneuten Start anhand
eines separat quellgebundenen statischen Vorbereitungsberichts. Alte Berichte
werden nicht umgepinnt. Der Aufbaubericht, die empfangenen Request-Kennungen
und die eigenen Controllerbelege bleiben im ignorierten Ausgabeordner.
Mit `--initial-request <Datei.json>` lässt sich ein ausdrücklich benannter
leerer Testauftrag vor Beginn der Patrouille über denselben Eingang vormerken.
Die Datei wird dabei als Laufzeiteingabe gebunden. Bei Sichtfahrt kann die
Kurvenvorbereitung beginnen, sobald das Fahrzeug seinen Auftrag empfangen hat.

Für diese Ergänzung bestehen 36 gezielte Python-Tests und die gemeinsamen
JavaScript-Grenz-/Darstellungsprüfungen. Eine getrennte Browserprüfung mit
kontrollierten Aufzeichnungen prüft unter anderem das originale PVA,
Request-Wiederholung, Türpause und Verbindungsausfall. Der kurze tatsächliche
lokale Lauf `patrol-5f4da9d/live-r5` beobachtete BF04-Bewegung von Modellzeit
0,9 bis 1,9 s, 20 empfangene Kameraansichten und die Rekrutierung von BF03
aus 20 eigenen Ankunftszeitangeboten. Die Testabholung wurde quittiert;
eine abgeschlossene Testabgabe wird damit nicht behauptet. Die zusätzliche
echte Browserbeobachtung desselben Dienstes bestätigt 20 native Fahrzeuge,
20 physische Bildschirmtexturen und Bewegung ohne WebGL-Fehler. Die getrennten
Berichte heißen `short-real-run-check.json` und
`active-patrol-browser-observation.json` im genannten lokalen Ausgabeordner.

Dieser Entwicklungsmodus führt keine Last, Probe, Armübergabe, Materialbilanz
oder biologische Prozessbindung aus. Die Kameraansichten entstehen lokal;
ein Video-Netzwerklasttest und dessen Durchsatzmessung sind nicht implementiert.
Der HTTP-Eingang begrenzt die Sitzung auf 100 unterschiedliche Testaufträge.
Der Motor stoppt mit sichtbarem Fehler beim Erreichen der getrennten Speichergrenzen
von 1000 Aufträgen, 100000 empfangenen Meldungen oder 1000000 aufbewahrten
PVA-Punkten; Controllerbelege werden nicht zur
Fortsetzung gelöscht. Diese Grenzen sind Implementierungsgrenzen des Tests,
keine Fahrzeug- oder Netzwerkgrenzen. Ein vollständiger aktiver Flottenlauf,
alle Zielbesuche, neue native Gesamtbewegungen, unabhängiger Gesamtexport und
reale Sicherheit bleiben unbestätigt. Die offenen E4-Entscheidungen bleiben
unverändert.

## Eigentümerregel für Bodenstützung und Aufzug

`support_rule` in der BF01-Quelle führt die Entscheidung vom **20. November
2026** mit Einheiten, Wertebereichen und ihrer Grundlage. Die Gebäudequelle
und die gepinnte TR01-Konstruktion werden dafür nicht geändert;
`floor_threshold_height_mm` bleibt `null`. Die 15-mm-Grenze und der aus der
Aufzugquelle abgeleitete derzeitige +3-mm-Versatz sind **synthetische
Eigentümerannahmen ohne Rad-/Fahrwerksqualifikation**.

- **R1:** Die gesamte aufgeweitete orientierte Fahrzeughülle muss durch die
  native Bodenflächen-Union nach konservativer morphologischer Kreisschließung
  gestützt sein. Der Radius ist die halbe Spaltgrenze (15 mm / 2). Die Regel
  gilt überall in BF01; sie erlaubt keinen Überhang an offenen Kanten.
- **R2:** Nur `LiftCabinFloorFinish`, `LiftCabinSill_<side>` und
  `LiftLandingSill_<level>_<side>` dürfen am Aufzug den aus den tatsächlichen
  Quellflächen abgeleiteten Höhenversatz haben. Andere erhöhte Körper zählen
  nicht als Boden. Eine geänderte Quellhöhe verlangt einen neuen Nachweis.
- **R3:** Portquerungen benötigen über ihr vollständiges Prüfintervall die
  tatsächliche Kabinen-FK am betreffenden Geschoss und vollständig offene
  aktive Türen. Ein schon geparktes Fahrzeug wird starr an die absolute
  Kabinenhöhe gebunden; seine Unterstützung durch den echten Kabinenfinish
  ist ein eigener Invariantennachweis und erlaubt keine Portquerung.

Der gemeinsame Standardbibliothekskern verwendet exakte rationale
Weltkoordinaten und eine Flächenprüfung ohne Akzeptanztoleranz. Eine innen
liegende Polygonscheibe beim Dilatieren und eine außen liegende beim Erodieren
liefern ausschließlich eine Teilmenge der exakten Kreisschließung. Die
Prüfungen bestehen bei 8 und 15,0 mm Spalt und scheitern bei 15,5 mm, beim
historischen 297-mm-Spalt sowie bei Überhang an offenen Kanten. Auch kleinste
positive Flächenfehler werden nicht über eine Flächentoleranz gelöscht.

Jede tatsächlich benötigte Flächenzugabe wird mit Weltkoordinaten, Breite,
angrenzenden Quellkörpern und betroffenen Kurven im jeweiligen neuen
Prüfbericht geführt. Raster und Suchnachbarn sind nur Routenvorschläge;
akzeptierte Verbindungen, Sichtlinienverkürzungen, vollständige Rechtecke und
exportierte C2-Kurven erhalten die kanonische Bodenprüfung. Eine reduzierte
Suchhülle ist keine Freigabehülle. Bench-Zonen und Treppenkern bleiben gesperrt.

### Unabhängige Nachmessung der fünf aktiven Ports

Die native BRep-Prüfung versetzt die vorhandene Kabine per Quell-FK an jedes
Geschoss und untersucht die vollständige Türbreite, die Bodenflächen und den
Anschluss unter der Wand. Die nachstehenden Koordinaten sind abgeleitete
Darstellungs-mm, kein Aufmaß. Die gemeinsame Y-Spanne der Türöffnung beträgt
15608,108108 bis 16529,729730 mm.

| Aktiver Port | X der ungestützten Fuge | Breite | Quellhöhenversatz |
|---|---|---|---|
| KG innen | 12605,702703–12613,702703 | 8,0 mm | +3,0 mm |
| EG innen | 12605,702703–12613,702703 | 8,0 mm | +3,0 mm |
| OG1 außen | 10099,810811–10107,810811 | 8,0 mm | +3,0 mm |
| OG2 außen | 10099,810811–10107,810811 | 8,0 mm | +3,0 mm |
| OG3 außen | 10099,810811–10107,810811 | 8,0 mm | +3,0 mm |

Es wurde kein zusätzlicher breiter dunkler Schlitz gefunden. Die lange graue
Schwelle zwischen Kabinen- und Schachttür ist reale Modellgeometrie; die
Landeschwelle überlappt den Flurboden unter der Wand. Die Messung betrachtet
13 zulässige Stützkörper aus 4616 Gebäudekörpern; sie behauptet keinen
vollständigen Kollisionsnachweis der gebundenen Welt mit insgesamt 5299
Körpern. Der neue lokale Messbericht ist
`exports/building-fleet/support-84c61cb/lift-native-surfaces-r4.json`.
Historische Berichte bleiben unverändert; neue Revisionsnachweise erhalten
eigene Dateien und aktuelle Quellen-/Artefaktpins.

Alle 15 Portkurven (fünf Ports, jeweils Einfahrt und beide
Ausfahrrichtungen) bestanden am jeweils gepinnten Zwischenstand die
kontinuierliche kanonische Stützungs- und Meshprüfung sowie die unabhängige
native Intervallprüfung. Die konservativen
Abstandsuntergrenzen betragen mindestens 87,85855 mm bzw. 86,816 mm bei
geforderten 85 mm. Die native Prüfung verwendet die vollständige gebundene
Welt mit 5299 Körpern und eine geprüfte geschlossene native Hülle aller 34
physischen Fahrzeug-/Kamerakörper; reicht deren konservative Untergrenze
nicht, bleibt die exakte Prüfung der Einzelkörper erforderlich. Der
nichtphysische Sichtkegel zählt nicht zur Fahrzeughülle.

Die lokalen Berichte heißen `lift-c2-support-r4.json` und
`lift-native-curves-r3.json` im selben Ausgabeordner. Sie binden die
tatsächlich exportierten PVA-Kurven, Quell-FK und Artefakte. Sie belegen
Portquerungen, keine ausgeführten Kabinenparkmanöver oder vollständigen
Flottenbegegnungen. Nach einer weiteren BF01-internen Optimierung der reinen
Positionsauswertung ist ihr Modul-Pin historisch; trotz separat geprüfter
bytegleicher Positionen sind frische Kurvennachweise für den endgültigen
Quellstand weiterhin erforderlich. Die unabhängige Flächenmessung und die
Negativkontrollen für falsches Geschoss und geschlossene Türen bleiben
quellaktuell. `lift_operation_implemented` bleibt `false`.

### Kürzere Anfahrt zur EG-Wartebucht 1

Die zeitgesteuerte Flottenpatrouille prüft für die zugesagte Wartebucht 1 im
Erdgeschoss einen kürzeren Bogen. Geschwindigkeitsabschnitte, Ereignispunkte,
Eckengrenzen und die gerade Einfahrt in die Bucht bleiben erhalten. Die
Rechteckhülle wird durchgehend gegen die anderen Wartebuchten geprüft. Bei
einer abgelehnten Kurve bleibt die bisherige Anfahrt verfügbar. Die regulären
Boden-, Abstands-, Scan- und Bremsnachweise gelten weiterhin.

Im früheren, separat gebundenen BF02-Versuch sank die nominale Fahrzeit
bei gleichem Start von 96,394 auf 70,380 Modellsekunden. Die unabhängige
FreeCAD-Prüfung der einzelnen letzten Anfahrtskurve belegte für 388 Intervalle
eine statische Abstandsuntergrenze von 401,324 mm. Der lokale Chrome-Lauf
beobachtete BF02 nach 186,8 Modellsekunden in seiner eigenen Wartebucht.
Diese Nachweise gehören zur früheren Gebäudefassung und liegen lokal unter
`exports/building-fleet/bf02-foyer-turn/`.

Die eigenständige FreeCAD-Prüfung derselben archivierten Anfahrtskurve
besteht auch für die Gebäuderevision `building-stack-c031b24585f3` mit
6.130 nativen Körpern im gebundenen Modell. Die 388 Prüfintervalle bestätigen
dieselbe statische Untergrenze. Der lokale Nachweis steht in
`exports/building-fleet/bf02-foyer-audit/current-native-curve-report-r2.json`.
Er umfasst nur den Abstand zu statischen Körpern. Eine aktuelle
Browserfahrt, bewegte Nachbarfahrzeuge, Hardware, reale Durchfahrt und
Personensicherheit sind dadurch nicht geprüft.

## Bestätigte Rückstellung von K0_013

Der Eigentümer hat am **20. November 2026** `KG / K0_013` für E2 ausdrücklich
zurückgestellt. Die Gebäudekomposition erschließt den Raum über den offenen
Durchgang `DK013` an `KW061` aus `R3_028`. Der Treppenkern bleibt vollständig vom
Flottenfahrgebiet ausgeschlossen.
K0_013 zählt nicht zur Sollabdeckung dieses BF01-Laufs. Die Rückstellung wird
in `missions.deferred_targets` der separaten Flottenquelle geführt und ist
keine Änderung des Gebäude- oder Kellerplans.

Alle anderen Ziele bleiben verpflichtend:

| Auswahl | Geschoss | Ziele | Grundlage |
|---|---|---|---|
| E1 | EG | R0_001, R0_002, R0_003, R0_015, R0_014A | Planbeschriftung |
| E1 | OG3 | R3_001, R3_003, R3_007 | Eigentümerbeschreibung |
| E1 | OG1, OG2 | jeweils R3_001, R3_003, R3_007 | Vorlageflächen, Nutzung unbestätigt |
| E2 | KG | K0_002, K0_006, K0_009, K0_012, K0_011 | Planbeschriftung |

Die Vorlageflächen in OG1 und OG2 werden nicht als bestätigte Labore bezeichnet.
Die Heimplätze sind ausschließlich in `EG / R0_004` und `EG / R0_013` vorgesehen.
Treppenbereiche `R3_028`, `R3_017`, `ExternalStairGround`, Atrium und Schacht
bleiben gesperrt; der Schacht wird ausschließlich über den Aufzugablauf genutzt.

## Arbeitsstand und Nachweisgrenzen

### Ruckkorrektur auf dem Stand `01c7cff`

Die konkrete nächste BF04-Kurve des früheren Abbruchs bei 616 s wurde aus
den damaligen Quellen rekonstruiert. Ihr vollständiger 36-Punkte-Vorschlag
reproduziert die Ruckobergrenze von 1433,6473387483768 mm/s³.
Zwei Ereignisse einer konstanten Fahrt liegen dabei nur 0,389 ms auseinander;
die frühere Rundung passte ein einziges Exportpolynom über beide Ruckwechsel.

Der Compiler fasst jetzt ausschließlich belegte konstante Fahrabschnitte
mit zusammen weniger als 1 ms zu einem C2-Transitknoten zusammen.
Geschwindigkeit, Beschleunigung und Weg-/Zeitbeziehung werden dafür geprüft.
Beim Übertragen der Ereignisse auf das Millisekundenraster wird ihre eigene
PVA mitgeführt. Der danach neu gefittete skalare Clock ist dieselbe Quelle
für räumliche FK-Ausgabe und Fahrzeugregler. Funktionale Endorte und
Ruhezustände bleiben erhalten. Der vollständige skalare und räumliche
Verlauf wird einschließlich der tatsächlichen 50-ms-Reglerknoten und der
benachbarten Grenzereignisse auf PVA-, Zonen-, Monotonie- und Kein-Halt-
Verletzungen geprüft; notwendige Nachskalierung bleibt örtlich begrenzt.

Runner und Regler verwenden außerdem denselben bereits vorhandenen,
an der quantisierten Bremsfamilie geprüften Wahrnehmungscap. Es wurden
keine Quellgrenzen angehoben. Die konkrete Regression dauert nun
418,824 s bei einer räumlichen Ruckobergrenze von 995,227948 mm/s³
und einer skalaren von 995,227185 mm/s³. Der echte Regler übernimmt
die Kurve mit Dilatationsfaktor 1 und unverändertem Endhalt. Die
Quantisierung ergänzt bei dieser Kurve 0,828 ms zum qualifizierten
Vorschlag; eine allgemeine Obergrenze von 1 ms wird nicht behauptet.
Globale Zeitoptimalität und ein gemessener menschlicher Vergleich bleiben offen.
16 Bewegungstests und der unabhängige mathematische Review bestehen.
Der reproduzierbare Teilbericht steht unter
`exports/building-fleet/jerk-01c7cff/diagnosis-final-r2/report.json`.

Die aktuelle physische Welt wurde mit 5788 Körpern und 163 physischen
Quellenpins frisch abgeleitet. Navigation und Routenkatalog stammen
aus diesem Stand. Der unveränderte Nav-R1-Cache bleibt die Eingabe
für Katalog und anschließenden Vollversuch. Alle 22 nativen Hüllentests
bestehen. Der normale Browserrundgang, seine Büro–Labor–Aufzug-Route
und das gehende Ein-/Aussteigen an allen fünf Geschossen sind geprüft.
Der Fünf-Geschoss-Gehversuch schließt vorher ausdrücklich die große
Kellertür `KG.DK015.Door`, deren offenes Blatt in die Kabine reicht;
er belegt diese Testaufstellung. Die Büro–Labor–EG-Route benötigt
diese Keller-Vorbereitung nicht.
Der Aufzug-Gehprüfer pausiert seinen kontrollierten Testtakt jetzt
ausdrücklich, damit zwischen Browserabfragen keine unbeabsichtigte
zusätzliche Modellzeit verstreicht; die Produktionskollision bleibt
unverändert. Der erste entsprechende Fehlbericht bleibt erhalten.

Der neue Katalog umfasst 3314 Routen, 2895 Splice-Reparaturen und
35 Ressourcen; seine Ableitung benötigte 816,916 s. Alle 38 erfassten
Eingabepins und die Nav-R1-Bytes blieben unverändert. Ein älterer
Controller-Regressionsfall wird am kurzen Restweg statt an seiner
früheren absoluten Fahrzeit positioniert; alle 24 Controllertests bestehen.

Die gesamte BF01-Suite besteht mit 383 von 384 Tests in 503,177 s;
die optionale native Prüfung ist in den 22 separat ausgeführten
FreeCAD-Hüllentests enthalten. Der erneute Vollversuch mit Seed `20261120`
wird mit denselben eingefrorenen Quellen geprüft. Dieser Stand ist noch kein
vollständiger Flotten-, Native-, Export- oder Browsernachweis. Für die
angeforderte Veröffentlichung ist eine separate Opt-in-Seite `bf01/`
mit Rücklink zum normalen Rundgang vorbereitet. Der normale Rundgang
aktiviert weiterhin keine Flotte. Der Präsentationsadapter pinnt auch
das seit dem aktuellen Master konsumierte Seminar-Projektionsskript.

#### Vollversuch nach der BF04-Korrektur

Der auf `8492e32` eingefrorene Versuch
`exports/building-fleet/jerk-01c7cff/full-seed-r1/` verwendet Seed
`20261120` und unveränderte Grenzwerte. Alle 20 ersten nominalen
Fahrkurven wurden akzeptiert. Die zuvor fehlerhafte nächste BF04-Kurve
startete bei 563,55 s; auch die anschließende BF06-Kurve startete.

Bei 1466,35 s wurde die nächste BF09-Kurve vor Registrierung und
Ausführung verworfen. Nach acht lokalen Nachskalierungen beträgt ihre
skalare Ruckobergrenze 1103,6884113872482 mm/s³ und die räumliche
1103,6884112289151 mm/s³, jeweils bei erlaubten 1000 mm/s³.
Beide Kein-Halt-Prüfungen bestehen. Die eigenständige Rekonstruktion
aus dem tatsächlichen BF09-Endhalt, Mission 23 und den unveränderten
Quellen ergibt die protokollierten 48 Punkte, 58842,170925576516 mm
und 110,85445803957835° größten Richtungswechsel.

Der Versuch endete regulär nach 9000,767 s CLI-Zeit, davon 8877,876 s
Laufzeitphase. Drei Pflichtziele sind besucht; die endgültige Heimkehr
ist noch nicht erreicht. Der geschlossene `/2`-Trace enthält 293280
Scans, 586445 Entscheidungen, 55534 Stoppkurven und 22 eigene Pfade.
Eine getrennte Prüfung bestätigt Gzip-CRC, Abschluss und Originalzähler;
sie ist keine vollständige Entscheidungsnachprüfung. Alle 218 beim
Fehlerabgleich erfassten Pins und die Fehlerartefakte sind unverändert.
Die lokalen Berichte liegen unter `bf09-full-seed-r1-capture-r1/` und
`bf09-full-seed-r1-analysis-r1/` im selben Ausgabeordner. Dieser Versuch
liefert keinen vollständigen Native-, Export- oder Browsernachweis.

#### Örtliche Nachkorrektur der BF09-Kurve

Der unveränderte Compiler reproduziert beide BF09-Ruckwerte bitgleich.
Im betroffenen geraden Stück senkte die bisherige Nachkorrektur nur
die Geschwindigkeitskappe. Die Übergänge wurden weiterhin mit den vollen
Planungsgrenzen von 490 mm/s² und 980 mm/s³ erzeugt, auch nach acht
Nachkorrekturen. Ihre Ruckspitze blieb dadurch erhalten.

Ein örtlicher Faktor `f` begrenzt jetzt die Geschwindigkeit mit `f`,
die geplante Rampenbeschleunigung mit `f²` und den Rampenruck mit `f³`.
Dies gilt sowohl für die Machbarkeitsprüfung kurzer Geraden als auch
für ihre tatsächlichen Beschleunigungs- und Bremsrampen. Die endgültige
Millisekundenkurve wird weiterhin vollständig geprüft; weder die
deklarierten Grenzwerte noch die acht erlaubten Nachkorrekturen ändern sich.
Die Metadaten benennen die örtlichen Planungsgrenzen. Eine exakte
nachträgliche Zeitumparametrisierung wird damit nicht behauptet.

Die konkrete BF09-Regression besteht mit 607,898 s Dauer, einer skalaren
Ruckobergrenze von 987,239892713 mm/s³ und einer räumlichen von
987,239894654 mm/s³. Ihre Spitzengeschwindigkeit bleibt bei
511,235286 mm/s; der echte Fahrzeugregler benötigt keine zusätzliche
Zeitstreckung. Alle 18 Bewegungstests einschließlich BF04 und BF09
bestehen. Der vollständige Seed-Lauf bleibt separat erforderlich.

### Folgeschrittnachweis auf dem Stand `f1eb858`

Die Weiterfahrfreigabe bindet den nächsten Integrationsschritt von höchstens
50 ms an eine vollständige Rückfallkurve: tatsächlicher eigener Präfix plus
exakt anschließender Stopp. Die gesamte quantisierte Kurve muss die
PVA-, Zonen- und Kein-Halt-Grenzen erfüllen; der Übergang bleibt C2.
Eigenfortschritt, zusätzliche Annäherungszeit und die höchste relevante
Quell-Zonenkappe gehen in dieselbe vollständige Beobachtungsbilanz ein.
Der bisherige verzögerte Scan wird auch am Schrittende mit seinem wirklichen
Alter ausgewertet. Eine zukünftige freie Beobachtung wird nicht angenommen.

Eine neue Kurve ersetzt den gespeicherten Rückfall erst nach erfolgreicher
Prüfung. Fehlt die Reserve oder wird der Scan zu alt, wird dessen bereits
geprüfter Suffix ausgeführt. Dies gilt auch für Schutzbremsungen; eine neue
Anfahrt benötigt erst ihren konkreten Präfixnachweis und die bestehende
Frisch-frei-Bedingung. Ein früher funktionaler Endhalt bleibt über den Rest
des Integrationsschritts konstant. `advance` führt ausschließlich den
zertifizierten Präfix einschließlich seiner inneren Knoten aus.

Der neue Rohdatenvertrag
`solidcraftbot.building-fleet-own-input-evidence/2` ergänzt `step_end_s`
und `continuation_stop_clock`. Letzteres referenziert die unveränderte
Clockbank für die gesamte Präfix-/Stoppkurve. Die unabhängige Exportprüfung
bindet alle Präfixintervalle an die tatsächlich exportierte PVA und prüft
Bilanz, Scan-Alter, gespeicherten Rückfall und Wiederanlauf erneut. Alte
`/1`-Traces bleiben historische Belege; sie qualifizieren diesen Vertrag nicht.

Nach dem Rebase auf `master` `f1eb858` wird ausschließlich der separate
physische `world-build-report.json` verwendet. Die aktuelle Welt mit
5519 Körpern wurde mit 155 unveränderten physischen Pins frisch gebunden;
native Mesh-/CAD-Daten wurden nur nach exaktem Bytevergleich wiederverwendet.
Navigation und Routenkatalog werden daraus neu abgeleitet. Browser-Overlay
und dessen Kameraeinträge gehören nicht zu den physikalischen Eingaben.
Die aktive Kamera-Overlay-Komposition bindet das aktualisierte BF-Profil
mit dessen aktuellem Quellenhash; dieser reine Kompositionspin verändert
keine physische Geometrie oder historischen Nachweise.
Der alte Seed-Lauf und seine folgenden Befunde bleiben ihren ursprünglichen
Quellen und Berichten zugeordnet. Ein vollständig bestandener Lauf steht
weiterhin aus; der neue Vollversuch ist nachstehend dokumentiert.

Die aktuelle BF01-Suite besteht mit 376 von 377 Tests in 342,360 s; eine
optionale native Prüfung läuft separat. Alle 22 Hüllenregressionen bestehen
mit installiertem FreeCAD. Die zehn neuen Controllerfälle enthalten den
portablen historischen BF04-Zustand; beide bisherigen stoppfreien Corner-/S-
Regressionen behalten ihre Erwartungen. Vierzehn unabhängige
Folgeschrittprüfungen und echte kurze `/2`-Rohtraces decken zusätzlich
Schutzbremsung, gespeicherten Rückfall und frischen Wiederanlauf ab. Dies
ersetzt den vollständigen Seed-, Native- und Browsernachweis nicht.

#### Vollversuch mit Seed `20261120`

Der auf Implementierungscommit `1a5238a` eingefrorene dritte Versuch
`exports/building-fleet/guard-f1eb858/full-seed-r3/` verwendet weiterhin
20 Fahrzeuge, 19 Pflichtziele, unveränderte Bewegungsgrenzen und
Wiedergabefaktor 1. Alle 20 ersten nominalen Fahrkurven wurden geprüft.
Der tatsächliche gemeinsame Lauf passierte die frühere BF04-Fehlerstelle
bei 75,2 s und protokollierte bei 420 s den ersten Zielbesuch.

Bei 616,0 s Modellzeit wurde die nächste BF04-Kurve noch während ihrer
Erzeugung verworfen: Nach der Zeitquantisierung beträgt die obere
Ruckgrenze 1433,6473387483768 mm/s³ bei erlaubten 1000 mm/s³.
Die Kein-Halt-Prüfung besteht; acht lokale Nachskalierungen beseitigten
die Rucküberschreitung nicht. Die verworfene Kurve wurde nicht gefahren.
Dieser neue Befund betrifft die Erzeugung der nächsten Fahrkurve,
nicht die zuvor fehlende Reserve für den nächsten Integrationsschritt.
Der Motioncompiler und seine Grenzen wurden in diesem Auftrag nicht
zusätzlich verändert.

Der CLI-Versuch endete nach 4222,601 s (70,377 min); damit ist auch
das 600-s-Rechenzeitziel verfehlt. Der geschlossene `/2`-Rohtrace enthält
123200 Scans, 246314 Entscheidungen, 23801 Stoppkurven und 20 eigene
Pfade. `runtime-failure.json`, `compile-failure.json` und
`partial-program.json` erhalten den unvollständigen Stand: ein Zielbesuch,
kein Fahrzeug am endgültigen Heimplatz. Der separate Analysebericht
`exports/building-fleet/guard-f1eb858/full-seed-r3-analysis/report.json`
bindet Fehler, Teilprogramm, Rohdaten und die noch vorhandenen Eingaben.
Ein vollständiges Programm wurde nicht erzeugt; dessen native Prüfung,
unabhängiger Gesamtexportnachweis und Browserlauf wurden nicht gestartet.

Der vorherige zweite Versuch wurde durch eine Turn-Unterbrechung beendet;
er ist kein bestandener Lauf und kein beobachteter Simulationsfehler.
Die separat gesicherten vollständigen BF04-Rohdatensätze von 74 bis 76 s
zeigen eine Schutzbremsung ab 75,05 s. Bei 75,20 s bleibt für die gesamte
Restbremskurve aus der konservativ fortgeschriebenen ursprünglichen
Beobachtung eine nachgerechnete Reserve von 17,101 mm. Die 41 Präfixe
passen zur jeweils nächsten aufgezeichneten PVA. Die Berichte unter
`full-seed-r2-interruption/` und `full-seed-r2-bf04-prefix/` desselben
Exportverzeichnisses unterscheiden diese Teilprüfung ausdrücklich vom
fehlenden tatsächlichen Gesamtexport und nativen Abstandsnachweis.

### Stand `680652f`: Missionszulassung und Katalogberechnung

Der Folgeauftrag setzt die Arbeit auf dem geprüften `master`-Stand `680652f`
fort. Der private Branch wurde darauf rebasiert; der ursprüngliche Seed
`20261120`, die 19 Pflichtziele, die Bench-Sperren und der Ausschluss des
Treppenkerns bleiben erhalten. Die nachstehende frühere Laufzeitunterbrechung
und ihre Berichte bleiben als historische Befunde bestehen.

Die Missionszulassung sichert Start- und Zielbucht **vor** Ausgabe eines
geschossübergreifenden Auftrags und bindet die Zusage an dessen unveränderliche
Missionskennung. Nach bestätigtem Kabinenparken darf höchstens ein weiterer
Geschosswechsel die bereits zugesagte Ankunftsbucht als künftigen Start
vormerken; diese Vormerkung wird
erst nach beobachteter vollständiger Ausfahrt aktiv. Sie erlaubt vorher weder
das Betreten ihrer Zielbucht noch einen weiteren Aufzugruf. Notwendiges
Kapazitätswarten erfolgt an einer eigenen Bucht oder am eigenen Heimplatz;
ein vorläufiger Heimplatz ist kein abgeschlossener Heimkehrauftrag. Ein
Durchgangstoken darf an einer exakt beobachteten eigenen Parkposition nur
freigegeben werden, wenn die exklusive Buchtenzusage bestehen bleibt und alle
anderen Bahnen deren vollständige Fahrzeughülle ausschließen.

Eine unabhängige Prüfung verbindet die ursprünglich ausgegebenen Aufträge,
den mit demselben Seed wiederholten Abwärtskanal, die tatsächlich empfangenen
eigenen Quittungen, die Aufzugbeobachtungen und die Abschlussbelege anhand
derselben Missionskennung. Sie übernimmt keine Planer-Abschlussflags.
Der Dienstregressionstest des früheren Neun-Buchten-Zyklus kann nach zehn
zulässigen, missionsgebundenen synthetischen Buchungszyklen weiterhin neue
Arbeit vergeben. Dieser Test simuliert Boarding und Ankunft ohne Fahrgeometrie.
Dies ist noch kein Nachweis des vollständigen Flottenprogramms.

Der Katalog verwendet konservative räumliche Vorauswahl und begrenzte Caches
für unveränderte exakte Distanzabfragen. Die vollständigen Raumdurchfahrten,
Rohressourcen und Fortschrittsintervalle bleiben erhalten. Am eingefrorenen
Vergleichsstand benötigte der Katalog für alle **3128 vollständigen Routen
235,881 s**. Die Summe separat gemessener Navigation, Routengraph- und
Katalogphasen betrug **331,284 s**; sie belegt keine durchgehende
Vorbereitung in dieser Zeit. Ein direkter Vergleich derselben 64 Routen benötigte vorher
6,140 s und danach 2,557 s (2,40-fach), bei exakt gleichen Katalogausgaben und
Abfragen in beiden Fahrtrichtungen. Der vollständige frühere Zeitwert unten
ist dagegen kein isolierter Katalogvergleich. Die neuen Messungen stehen in
`exports/building-fleet/support-680652f/catalog-performance-r1/`.
Die endgültigen Aufzugvarianten benötigen einen eigenen aktuellen Katalog
und neue Bewegungsnachweise; alte Caches werden nicht umgepinnt.
Der zweite integrierte Versuch benötigte bis zu seinem Geometrieabbruch
1095,628 s, davon 262,597 s für den Weltlauf einschließlich dessen
Initialisierung; die Differenz von 833,032 s entfällt auf die vorgelagerte
integrierte Vorbereitung. Diese Laufzeit ist vom isolierten Katalogvergleich
zu unterscheiden und überschreitet bereits das Zehn-Minuten-Ziel.

`building_fleet_port_paths.py` leitet die Einfahrt, Ausfahrt und Abfahrt aus
der eigenen Bucht aus Quellöffnung, tatsächlichen vollständig offenen
Türblättern, Fahrzeughülle und zugeteilter Kabinenspur ab. Die festen
Varianten werden vor dem Schließen des Katalogs registriert. Nur die engen
Port-Ecken erhalten kleinere Eckkappen; anschließende normale Flur- und
L01-Ecken behalten ihre ursprüngliche Geometrie. Eckkappen, Ereignisfortschritt,
Zonen und die tatsächlich ausgeführte PVA werden gemeinsam exportiert und
unabhängig rekonstruiert. Die Bremsauswahl prüft für jede Kandidatenfamilie
dieselbe vollständige Sicht-, Reaktions- und Annäherungsbilanz. Ein kürzerer
zulässiger Bremsverlauf ersetzt einen konservativ zu langen Kandidaten;
die Grenzen und das nominale Fahrprofil werden dafür nicht angehoben.

Der erste integrierte Versuch wurde bei 0,15 s Modellzeit geordnet
unterbrochen. Eine gleichzeitig geprüfte OG3-Buchtenabfahrt hatte zum anderen
geparkten Fahrzeug nur 38 mm nativen Abstand statt der erforderlichen 85 mm.
Die neue lokale Umfahrung erhält den öffentlichen Flurknoten und seine
Anfahrtangente. Sie wird aus den vollständigen anderen Buchtenflächen und der
vorhandenen Sensorreserve abgeleitet; neue Flurparkplätze und kleinere
Sicherheitsbereiche werden nicht eingeführt. Der fehlgeschlagene Lauf bleibt
unter `support-680652f/full-seed-r1/` ausdrücklich unvollständig erhalten.

Ein weiterer belegter Scan-Fehlalarm wird durch einen einseitigen Nachweis
gegen die gesamte eigene aufgeweitete Rechteckbahn ausgeschlossen. Gerade
Teilstücke verwenden ihren vollständigen Rechtecksweep, Kurven konservative
Intervallhüllen aus Translation und Rotation. Die Sensorreserve bleibt gleich;
Kontakte, Grenzfälle und unaufgelöste Intervalle behalten den ursprünglichen
Alarm. Weder fremde Fahrzeugkennungen noch deren Positionen oder Zusagen gehen
in diese Prüfung ein. Ein kurzer eigener Goalclock-Rest darf zuletzt als
Stoppkandidat dienen, wenn seine tatsächliche PVA und sein vollständiges
Beobachtungsbudget erneut bestehen. Die neuen tatsächlichen Controllerläufe
erreichen beide OG3-Buchtenausgänge und die nötige EG-Umfahrung ohne
Schutzstopp; ihre Grenzen, ihre Frisch-frei-Bedingung und das
Reichweitenbudget bestehen in diesen Peer-Scan-Fixtures ohne echte
Türreturns. Die zusätzliche Prüfung geschlossener Türen und der
Gesamtlauf benötigen eigene Belege.

Am Zwischenstand vor der zusätzlichen Prüfung geschlossener Türen bestanden
alle zehn korrigierten Buchtenabfahrten ihre eigene
kanonische und native Prüfung mit unveränderter 85-mm-Reserve. Die unteren
Grenzen betragen 85,2260 mm zur vollständigen nativen Welt und 88,2894 mm zu
den anderen realen Fahrzeugkörpern. Der neue Bericht ist
`support-680652f/port-helper-final-r2/native-departures-r1.json`. Ein exakt
gleicher Einzelkandidat wird mit nachgewiesener binary64-PVA-/FK-/Fixture-
Gleichheit und aktuellem vollständigem Physik-Byteaudit referenziert; neun
Fälle wurden frisch geprüft. Alte Zertifikate behalten ihre Bytes und Pins.
Alle 20 neu abgeleiteten Boarding-Geometrien und PVA sind binär gleich zur
erhaltenen Vorphase. Diese separaten Portprofile verwenden eine deklarierte
300-mm/s-Zonenobergrenze; die tatsächlichen zusammengesetzten Seed-Kurven
mit den Runner-Zonenfenstern benötigen weiterhin ihren Gesamtnachweis.

Der aktuelle Bericht
`support-680652f/port-helper-final-r3/native-departures-r1.json` prüft
alle zehn Buchtenabfahrten frisch mit tatsächlich geschlossenen
Aufzugtüren und den aktuellen Quellen. Alle bestehen mit mindestens
148,277689 mm Abstand zur Gebäudewelt und 88,328467 mm zu anderen
realen Fahrzeugkörpern; der kanonische Mindestabstand beträgt 90,207443 mm.
Die zusätzliche Abfahrecke verwendet das Maximum aus physischer Reserve
und voller Sensorreserve. Der Generator prüft die X-Invarianz aller
zugehörigen Tür- und Elternachsen, sodass dieser Abstand auch bei
geschlossenen Türen gilt. Dies betrifft allein die Abfahrt aus der eigenen
Bucht; Boarding-Geometrie, feste Buchten und Kabinenspuren bleiben erhalten.
Auch dieser Nachweis gilt für separate Portprofile mit
300-mm/s-Zonenobergrenze, nicht für das vollständige Seed-Programm.

Der zweite integrierte Versuch wurde ebenfalls vor der Ausführung abgelehnt:
Die nominale Raum-/Heimfahrt von BF06 hatte ohne eigene Buchtenzusage nur
84,917825 mm Abstand zur reservierten EG-Bucht1. Alle vier vorhandenen
Inspektionsvarianten teilten dieselbe 152,171°-Transitkehre. Ihre sichere
Verbindung wurde allein vom achsenweise aufgeweiteten Bay-Vorfilter
verworfen. Nur solche Voralarme werden nun durch den vollständigen
konstanten-Yaw-Rechtecksweep mit euklidischem Abstand und unveränderter
Reserve verfeinert; andere Treffer und der vollständige Bodentest bleiben
erhalten. Die vorhandene Shared-Splice-Reparatur registriert die neue
Verbindung vor dem Katalogabschluss, ohne eine Rauminspektion zu verkürzen.

Der deshalb ehrlich neu abgeleitete Cache `support-680652f/navigation-r2/`
enthält unveränderte Heim-, Warte-, Hub- und Kabinenschnittstellen; kein
R1-Cache wurde umgepinnt. Navigation und Routengraph benötigten ohne den
Ressourcenkatalog 161,414 s und
registrierte 2895 statt 2783 generische Splice-Reparaturen, entsprechend
3314 festen Routen. Originalmission6 behält ihre Identität, ihr Ziel und
ihren Heimabschluss. Ihre tatsächliche retimierte, quantisierte
nominale Controller-PVA besteht ohne Bay-Ausnahme den vollständigen kanonischen
Nachweis mit mindestens 103,604940 mm Abstand und ohne Zwischenhalt.
Der eigenständige Bericht ist
`support-680652f/bf06-actual-controller-pva-r1/report.json`; er belegt diesen
Regressionsfall ohne SensorWorld, keinen vollständigen Flottenlauf.

Der dritte integrierte Versuch bestand elf nominale Startbahnprüfungen,
wurde aber bei 0,2 s Modellzeit geordnet unterbrochen. Die zusätzliche
unabhängige Prüfung fand eine Prüferlücke: Mehrere fremde Missionen konnten
dieselbe Buchungskennung beanspruchen; ein Mengenvergleich verlor diese
Doppelbelegung. Zwei synthetische Gegenbeispiele auf Basis der
Ein-Fahrzeug-Testfixture wurden vom alten Prüfer
akzeptiert, darunter eine Mission mit späterer fremder Buchung. Sie stehen
unter `support-680652f/assignment-booking-bijection-bypass-r1/`.
Das ist kein beobachteter Fehler der tatsächlich ausgegebenen Missionen.
Der korrigierte Prüfer verlangt die eindeutige Bindung jeder Mission an
ihre eigene vorher angelegte Buchung. Alle 16 fokussierten Tests bestehen;
beide Gegenbeispiele werden abgelehnt, die gültige bedingte Folgebuchung
bleibt zulässig. Der Versuch unter
`support-680652f/full-seed-r3/` bleibt ausdrücklich unvollständig erhalten;
seine Weltlauf-Initialisierung benötigte bis zum Abbruch 1602,910 s.
Navigation und statischer Katalog bleiben durch diese reine Prüferänderung
unverändert und dürfen nur mit ihren weiterhin passenden Quellpins
wiederverwendet werden.

Am aktuellen eingefrorenen Integrationsstand bestehen 344 von 346 Python-Tests
in 118,882 s; zwei optionale Prüfungen sind übersprungen
(`support-680652f/bf01-integration-tests-r6.log`). Die separate Ausführung der 22
nativen Hüllenregressionen mit installiertem FreeCAD besteht vollständig.
Dies ersetzt weder den ursprünglichen Seed-Lauf noch dessen nativen
Gesamtprogrammnachweis. Die aktuelle Byteprüfung bestätigt außerdem
154 unveränderte Konstruktionsdateien gegenüber `master` `680652f` und
alle 160 im Bericht aufgeführten unveränderten Referenzen der
geschützten/physikalischen Quellkette.
Der Bericht heißt `protected-source-byte-audit-r2.json` unter
`exports/building-fleet/support-680652f/`.

Der vierte integrierte Versuch verwendet unverändert Seed `20261120`,
alle 20 Fahrzeuge und den quellgebundenen 3314-Routen-Katalog des dritten
Versuchs. Alle 20 nominalen Startbahnen bestehen ihr kanonisches
Geometriegate. Der tatsächliche Weltlauf bricht jedoch bei **75,2 s
Modellzeit** selbst mit
`No bounded own protective-stop enclosure; replan before execution` ab.
`interrupted` ist `false`; ein manueller Abbruch wurde nicht gesendet.
Betroffen ist BF04 mit `mission-4` nach EG/R0_001. Der letzte erfolgreiche
Entscheid bei 75,15 s erlaubt noch `clear_scan`; nach weiteren 50 ms eigener
Beschleunigung gelingt der Schutzbremsnachweis nicht mehr. Der Befund
belegt die fehlende Freigabe, keine bereits erfolgte Kollision.
Der begrenzte Repro unter
`support-680652f/full-seed-r4-failure-analysis/report.json` verwendet die
tatsächlichen Eingaben und rekonstruiert auf dem geraden Teilstück den
skalaren Zustand aus den tatsächlichen kartesischen Jets. Die ursprüngliche
Stoppfamilie reproduziert den Fehler ohne nominale Neukompilierung.
Alle 20 abgefragten Roh-Stoppbudgets sind negativ; der beste geprüfte
Abstand zum unveränderten Beobachtungsbudget beträgt −35,368515 mm.
Dies beweist keine physikalische Unmöglichkeit aller denkbaren Stopps.
Der gesonderte nächste Korrekturschritt ist eine Weiterfahrfreigabe, die
die erforderliche Bremsreserve für den folgenden 50-ms-Schritt nachweist
und vor deren Verlust bremst. Außerdem bleiben die Kosten der wiederholten
PVA-/Zonenextrema außerhalb der beschleunigten Katalogberechnung offen.

Die CLI benötigt bis zu diesem Fehler **3043,275 s (50,7 min)**, davon
2980,044 s für Weltinitialisierung und Weltlauf einschließlich der
nominalen Bahnvorbereitung. Der Durchsatz zwischen 10 und 30 s Modellzeit
beträgt 78,656 s Wandzeit; die bis 10 s aufgelaufenen 2740,558 s sind
ausdrücklich keine isolierte Katalogmessung. Die Grenze von zehn Minuten
für Vorbereitung und Programmerzeugung zusammen wird deutlich verfehlt.
Die Stoppregel aus Abschnitt 12 des vorliegenden BF01-Auftrags bleibt
maßgeblich; weitere Vollversuche werden an diesem Stand nicht gestartet.
Höhere Bewegungsgrenzen, ein anderer Seed oder beschleunigte Wiedergabe
ersetzen den fehlenden Nachweis nicht.

`support-680652f/full-seed-r4/runtime-failure.json` und
`compile-failure.json` dokumentieren den Fehler und
`complete_fleet_qualified: false`. Das erhaltene `partial-program.json`
ist unvollständig. `assessment.json` daneben bündelt die unveränderten
Artefaktreferenzen, Testergebnisse und Prüfgrenzen ausdrücklich als
fehlgeschlagene Bewertung. Die tatsächlichen eigenen Eingaben enthalten 15060
anonyme Scans, 20 eigene Pfade, 30001 Entscheidungen und 1467 Stoppuhren;
die Gzip-Datei bleibt unter derselben Ausgabe erhalten. Alle 203
Laufzeit-Quell-/Artefaktpins stimmen nach dem Abbruch weiterhin mit ihren
Startwerten überein. Ein vollständiges Programm, dessen nativer
Gesamtnachweis, die unabhängige Exportfreigabe und eine BF01-Browserfreigabe
liegen nicht vor. Die separaten Portnachweise bleiben davon getrennt.

### Historisch: BF01-2-Stopp am Laufzeitbudget

Der Folgeauftrag wurde auf dem geprüften `master`-Stand `84c61cb` im separaten
Worktree `exports/worktrees/building-fleet-support-rule` und Branch
`codex/building-fleet-support-rule` bearbeitet. Die neue Vorbereitung aus dem
aktuellen möblierten Rundgang umfasst 20 Heimplätze, 19 Pflichtziele, 100
Endpunkte, 3128 vollständige Routen und 35 geschlossene Konfliktressourcen.
2783 Routen enthalten vorab geprüfte Korrekturen stumpfer Kreuzungsumwege;
sie ersetzen keine vollständigen Raumdurchfahrten durch lokale Teilstücke.

Die abgeschlossene Vorbereitung benötigte **2009,411 s (33,5 Minuten)**,
noch ohne den integrierten Flottenlauf, dessen nativen Gesamtnachweis und
Browserprüfung. Der Quellstand und diese Messung stehen im ignorierten
`exports/building-fleet/support-84c61cb/static-preparation-r8/preparation.json`.
Der vollständige Ressourcenkatalog und seine Cache-Rekonstruktion stimmen
überein; `resource-cache-roundtrip.json` dokumentiert diesen statischen
Vergleich. Das ist keine Bewegungsqualifikation.

Damit ist das Laufzeitziel von zehn Minuten bereits in der Vorbereitung
deutlich überschritten. Gemäß der ausdrücklichen Stoppbedingung des Auftrags
wurde die weitere Programmerzeugung angehalten. Der unveränderte Seed
`20261120` wurde nicht durch einen günstigeren ersetzt. Ein früherer
diagnostischer Lauf erreichte 68,7 s Modellzeit und ist ausdrücklich
unvollständig; er belegt weder alle Ziele noch die Heimkehr aller Fahrzeuge.
Ein bestandener vollständiger 20-Fahrzeug-Lauf, ein nativer Gesamtprogrammcheck
und eine tatsächliche BF01-WebGL-Prüfung liegen nicht vor.

Eine zusätzliche Ablaufprüfung weist außerdem einen erreichbaren
Wartebuchtenzyklus nach: neun Fahrzeuge können ihre aktuellen Buchten so
belegen, dass alle zugewiesenen Folgemissionen auf volle andere Geschosse
warten. Der Nachweis steht in
`exports/building-fleet/support-84c61cb/audit_waiting_capacity_cycle.json`;
er ist ein reproduzierbarer Dienst-/Planerzustand, kein im obigen Seed-Lauf
beobachteter Deadlock. Die atomare Zusage von Start- und Zielbucht vor dem
Aufzugruf allein verhindert diesen Folgezustand nicht.

Der nächste konkrete Schritt ist eine getrennte Korrektur der
Auftragszulassung: die Zielbucht bereits vor Vergabe eines geschossübergreifenden
Auftrags fest zusagen, höchstens einen Folge-Geschosswechsel vormerken und
diese Vormerkung erst nach beobachteter vollständiger Ausfahrt aktivieren.
Erforderliches Warten muss an einer bereits eigenen Wartebucht oder am eigenen
EG-Heimplatz erfolgen, einschließlich korrekter Durchgangstoken. Neue
Flurparkplätze, Bench-Ausweichflächen, Freigaben allein durch Zeitablauf und
höhere Bewegungsgrenzen sind keine Lösung. Anschließend ist die Vorbereitung
mit unveränderter vollständiger Routensemantik zu beschleunigen und erneut zu
messen, bevor der ursprüngliche Seed vollständig geprüft wird.

Die unabhängige Exportprüfung muss dabei auch um die Bindung zwischen
ursprünglich ausgegebenem Auftrag, eigener Quittung und Abschlussbeleg anhand
derselben Missionskennung ergänzt werden. Die bisherige Zuordnung nach
Fahrzeug, Raum und Zeitpunkt allein reicht dafür nicht aus. Bedingte
Folgebuchten dürfen vor ihrer beobachteten Aktivierung außerdem keine
geometrische Betretungserlaubnis geben.

Die neuen Python-Implementierungen für Ablauf, Prüfung und Browserbau sind
prüfbare Bausteine. Der Browserbau verlangt einen exakt an das Programm
gebundenen nativen Gesamtnachweis und die unabhängige Exportprüfung; ohne
diese Nachweise entsteht keine freigegebene Flottenanimation. Es wurde weder
gemergt noch gepusht oder auf Pages veröffentlicht. Die offenen biologischen
E4-Entscheidungen sind unverändert.

Der neue lokale Gesamtstatus steht unter
`exports/building-fleet/support-84c61cb/fleet-report.json` mit
`status: blocked_performance` und `complete_fleet_qualified: false`.
Die abschließende BF01-Pythonsuite umfasst 261 Tests: 259 bestanden, zwei
native Opt-in-Fälle wurden übersprungen. Der separate installierte
FreeCAD-Vertragstest bestand zuvor alle 20 Fälle. Sieben Kamerakit-Quelltests
und neun Markdown-Linktests bestehen ebenfalls. Die Rundgangsuite umfasst
63 Tests, davon einen übersprungenen optionalen `jsonschema`-Test; die drei
bestehenden JavaScript-Rundgangprüfungen bestehen. Die reine neue
Node-Prüfung bestätigt PVA-/Meldungswiedergabe, Steuerungssperren,
verlustfreie Projektion und Bytegleichheit des normalen Rundgangs, ersetzt
aber keine tatsächliche WebGL-Prüfung. Die alten L01-Lokal-/Gegenverkehrstests
benötigen weiterhin den fehlenden aktuellen ignorierten Workcell-Build;
veraltete Artefakte wurden nicht als Ersatz übernommen. Eine separate
Schutzprüfung bestätigt 157 unveränderte Konstruktions-/TR01-/L01-Quelldateien
gegen die Arbeitsbasis `84c61cb`.

Die Rückstellung hebt nur die zuvor nachgewiesene topologische Sperre für
K0_013 auf. Sie ist keine Freigabe anderer Ziele, Türen, Depots oder Fahrwege.
Vor einer Simulation müssen sämtliche verbleibenden Ziele mit der
Fahrzeughülle, den deklarierten Abständen und den tatsächlichen nativen
Hindernissen geprüft werden. Jede weitere Stoppbedingung des Auftrags bleibt
verbindlich. Ein grobes Raster oder eine Kreis-Breitphase allein beweist
keine Unpassierbarkeit einer orientiert befahrbaren Tür.

Gebäudeabmessungen und Registrierung sind Darstellungsannahmen, keine
Vermessung. Sensorik, Kamera, Kommunikation und Gebäudedienste sind synthetisch.
Personen, reale Tür-/Aufzugsteuerung, Navigation und Sicherheit bleiben
unqualifiziert; der Vergleich mit manueller Durchführung bleibt offen.
Neue Laufzeitdaten und Geometrienachweise entstehen ausschließlich unter den
ignorierten lokalen Ausgabeordnern. Historische Medien bleiben unverändert.

### Welteingabe aus dem Rundgang

`NativeMesh` erwartet im Exportordner `world-build-report.json`. Es prüft
alle dort gebundenen Quellen sowie `world-manifest.json` und
`native-mesh.json` auf Bytegleichheit. Die Welt enthält native Gebäude-
und L01-Körper einschließlich der Monitore, Objektbindungen und
Navigationsdaten. Sie hängt von der physischen Monitorquelle ab. Änderungen
an der BF01-Quelle oder am Kameraregister haben nur Auswirkungen auf das
separat geprüfte Browser-Overlay.

Frühere Navigationscaches sind durch den neuen Welteingabevertrag und die
geänderten Generatorpins veraltet. Der neue Weltexport und sein Lader
qualifizieren keine Flottenfahrt. Der BF01-Status bleibt **unproven**.

## Erreichte Phase 1

Die separate [Flottenquelle](../model/building-fleet-demo.shared.json) und ihr
[striktes Schema](../model/building-fleet-demo.schema.json) binden die bestehenden
Gebäude-, Rundgang-, TR01-, Winkelprofil-, Sensor- und L01-Quellen sowie den
neuen [Kamerakit](../model/tr01-awareness-camera.shared.json) über SHA256.
Der Lader lehnt Zusatzfelder, ungültige Einheiten/Werte, unbekannte
Qualifikationen und jede weitere Zielauslassung ab. Es gibt 19 aktive Ziele.

Der Kamerakit wird unabhängig in FreeCAD und SolidCraft aus derselben Quelle
abgeleitet. Die TR01-Konstruktion wird nicht verändert. Die leere Ableitung
entfernt nur die 48 Gefäßhüllen, behält beide Racks und die geschlossene Haube
und ergänzt Gehäuse, Linse, Halter und einen ausdrücklich nichtphysischen
Sichtkegel. Kameraposition und -ausrichtung folgen den TR01-Parametern und
benannten Flächen. Eine Kamera-Hardware ist nicht ausgewählt.

```sh
python3 scripts/build_tr01_awareness.py
python3 -m unittest discover -s tests -p 'test_tr01_awareness.py' -v
python3 -m unittest discover -s tests -p 'test_building_fleet*.py' -v
```

Der tatsächliche unabhängige CAD-Vergleich besteht mit je 35 Körpern und
93 exakten Kit-/Fahrzeug-Interferenzprüfungen. Die Kamerahülle einschließlich
Halter bleibt außerhalb von Abdeckung und Kassettenraum. Der optische Rahmen
liegt bei den Standardparametern bei `[250, 0, 182]` mm und blickt in Fahrzeug-+X.
Der lokale Bericht steht unter
`exports/generated/tr01-awareness-ccd729bbb881-r2/build-report.json`.

## Historischer Stopp der ursprünglichen L01-Gangmitten

Nach der Rückstellung von K0_013 sind die übrigen Ziele im optimistischen,
registrierten Tür-/Bereichsgraphen mit den aktiven Aufzuglandeseiten verbunden.
Das beweist keine geometrische Fahrt. Auch ein negativer Kreis-/Rasterbefund
reicht allein nicht zur Ablehnung: Die engeren Kellerportale DK009 und DK011
sind bei gerader orientierter Durchfahrt mit Fahrzeughülle und den unveränderten
Abständen frei; weitere Raumwege wurden damit nicht qualifiziert.

Für das Pflichtziel **OG3 / R3_003 (L01)** ist dagegen die aus dem vorhandenen
Fahrprofil abgeleitete Gangmitten-Verbindung tatsächlich unterbrochen:

| Verbindung | Tatsächlicher Kontakt im gemeinsamen Gebäudebezug |
|---|---|
| Vordere Querverbindung | Chassis bei Fahrzeugmittelpunkt `[11100, 6611.351351351352]` mm trifft das anfangs offene `OG3__DoorLeaf_D3_003B`. |
| Hintere Querverbindung | Die obere Haubenhaut bei Fahrzeugmittelpunkt `[9000, 1571.41768981954]` mm trifft `Lab3003_WindowBenchRight_Worktop`. |

Die Materialzeugen liegen ohne Sicherheitsaufweitung im Inneren der jeweiligen
nativen geschlossenen Hindernishülle: vorn bei Weltpunkt
`[11100, 6611.351351351352, 12850]` mm, hinten bei
`[9000, 1521.41768981954, 13615]` mm. Die Haubenhaut liegt bei TR01-Z = 865 mm;
der hintere Materialzeuge hat Fahrzeug-Y = −50 mm. Nur die Boundingbox der
gekrümmten Fensterbank wäre hierfür kein ausreichender Nachweis.

Die Zeugen liegen jeweils mehr als die bestehenden 250 mm Eckverrundung von
den Gangmitten-Knoten entfernt. Ein größerer Umweg ist keine bereits geprüfte
Eckverrundung dieser referenzierten Bahn. Nach beiden Unterbrechungen sind die
zu D3_003A und D3_003B gehörenden Gangseiten nicht verbunden; die bestehende
Gangmittenstruktur enthält keine zulässige geschlossene Inspektionsschleife.
Eine Rückwärtsinspektion oder Drehung auf der Stelle gehört nicht zu den
zugelassenen Rückwärtsfällen. Das ist eine Ablehnung der **vorgeschriebenen
bestehenden L01-Gangmitten**, keine Behauptung, dass jede denkbare neue Bahn im
Raum unmöglich wäre.

Bis zur ausdrücklich freigegebenen separaten BF01-Verbindung wurde deshalb kein vollständiges BF01-Programm erzeugt. Es wurden weder Türen
umgestellt, Möbel verschoben, neue Fahrspuren erfunden, Abstände verringert
noch weitere Ziele zurückgestellt. Diese Entscheidung wurde am 20. November 2026 ausdrücklich erteilt; die separat geprüfte Umsetzung steht im folgenden Abschnitt. Das bisherige L01-Profil bleibt dabei eine unveränderte Referenz.

Die lokalen, nicht versionierten Nachweise stehen unter
`exports/building-fleet/preflight-current/`: `audit.py`, `report.json`,
`check_portals.py`, `portal-report.json`, `audit_l01_stop.py` und
`l01-stop-report.json`. Aktuelle native BRep-Zeugen werden dort separat geführt.

## Separat geprüfte BF01-Verbindung in L01

Die [neue referenzierende Quelle](../model/building-fleet-l01-route.shared.json)
mit eigenem [Schema](../model/building-fleet-l01-route.schema.json) ersetzt für
BF01 die betroffene Querung. Das ursprüngliche L01-Fahrprofil und seine alten
negativen Nachweise bleiben unverändert. Die Flottenquelle bindet die neue
Quelle ausdrücklich über `sources.l01_route`; der normale Rundgang und die
bisherigen L01-Demos wählen sie nicht stillschweigend aus.

Die Querung wird aus der gebundenen Raumdefinition mittig zwischen der
vorhandenen offenen Türblattspitze und der tatsächlichen Inselvorderkante
abgeleitet. Sie liegt lokal bei Y = 1369,864865 mm. Die freie Streifenbreite
beträgt 660,270271 mm; Fahrzeugbreite und beidseitiger Abstand von je 85 mm
lassen darin 78,270271 mm zusätzliche Breitenreserve. Türstellungen, Möbel,
Arme, vorhandener statischer TR01 und die ursprünglichen Bench-Zonen bleiben
erhalten. Die Schutzbereiche werden starr in denselben Gebäudebezug übertragen,
nicht verkleinert oder skaliert; sie bleiben durchgehend gesperrt.

Die fünf C2-Teilstücke einschließlich Einfahrt durch D3_003A und Ausfahrt durch
D3_003B sind eine durchgehende Fahrt. Die Zeitplanung behandelt schnelle Geraden
und langsamere Kurven getrennt. Sie verzögert vor engeren Kurven bzw. Zonen und
beschleunigt danach wieder innerhalb der unveränderten Grenzen. Wegpunkte,
Türdurchgänge und Querungswechsel enthalten keine Ruhepunkte. Wiedergabefaktor
ist 1; Modellzeit und spätere Browser-Wiedergabe bleiben getrennt.

Das nach 1 ms Zeitquantisierung tatsächlich ausgewertete Profil dauert
**57,947 s**. Seine oberen Schranken betragen 298,70 mm/s, 490,04 mm/s² und
981,02 mm/s³; die Gierrate bleibt unter 0,32442 rad/s bei unverändertem Limit
0,35 rad/s. Die gemeinsame Polynom-Auswertung prüft Beschleunigung, Ruck und
Kein-Halt-Kriterium auch zwischen den Knoten. Es wird keine globale
Zeitoptimalität und kein bestandener menschlicher Vergleich behauptet.

Getrennte Nachweise am exakten exportierten Profil:

- Kontinuierlicher Mesh-/Bench-Nachweis: mindestens 95,3788 mm Abstand nach
  Abzug von Tessellierungs- und Float32-Reserve.
- Exakte Unterstützung des gesamten aufgeweiteten orientierten Rechtecks
  durch die native Bodenflächen-Union; kein Ersatz durch einen verkleinerten
  Kollisionskreis oder reine Zellmittelpunkte.
- Unabhängiger nativer BRep-Kurvennachweis aller 34 physischen Fahrzeug- und
  Kamerakörper gegen die vollständige gebundene Gebäudewelt: konservative
  Intervall-Untergrenze **90,3299 mm**, gefordert sind 85 mm (75 mm Abstand plus
  10 mm Lokalisationstoleranz). 268 Intervalle und 790 exakte BRep-Abstände.

Die lokalen Nachweise stehen unter `exports/building-fleet/l01-connector/`:
`fast-motion-r2.json`, `final-current-mesh.json`,
`final-current-floor.json`, `final-current.json` und
`motion-generation-report.json`. Diese Qualifikation betrifft die **einzelne
BF01-Verbindung** in der synthetischen Szene. Fahrzeugbegegnungen, alle übrigen
Fahrwege und der vollständige Flottenlauf benötigen weiterhin eigene Nachweise.
Reale Navigation, Personenschutz, Hardware und Aufmaß bleiben ungeprüft.

## Fortgesetzte Navigation und lokale Regelung

Die neuen Standardbibliothek-Module leiten 20 vorwärts zugängliche Heimplätze
aus den beiden zulässigen EG-Depots ab (zwei in R0_004, 18 in R0_013). Feste
Wartebuchten am Aufzug sind getrennte, reservierte Flächen; normale Fahrwege
verwenden eigene freie Durchfahrtsknoten und meiden die Buchten. Breite Flure
verwenden richtungsabhängige Rechtsfahrspuren mit zusätzlicher, aus der
Sensorunsicherheit abgeleiteter Planungsreserve. Die unveränderte
Qualifikationsreserve beträgt 85 mm. Kandidatenressourcen werden vor einer
Ausführung anhand überlappender statischer Konfliktbereiche zusammengeführt;
das ist noch kein nachgewiesener konfliktfreier Gesamtlauf.

Die Sichtlinienverkürzung kann nun einen vollständigen Rechtecknachweis auch
während der Rastersuche verlangen. Dadurch entstehen die Kellerverbindungen
zu K0_009 und K0_011 ohne handeingetragene Zielkoordinaten. Die beiden
tatsächlich exportierten C2-Kurven bestehen zusätzlich den kontinuierlichen
Mesh-, Bodenflächen-Union- und Wartebuchtennachweis: 75,798 bzw. 70,739 s mit
Abstandsuntergrenzen 85,0338 bzw. 85,2880 mm. Dies sind einzelne Verbindungen,
keine Flottenbegegnungs- oder nativen vollständigen Fahrprogramme.

Der lokale Regler erhält eigene Aufträge, eigene Lokalisation, verzögerte
anonyme Scans und eigene Zusagen. Er benutzt dieselbe tatsächlich begrenzte
Bremskurve für Reichweitenbudget und Ausführung, wartet auf die geforderte
Frisch-frei-Beobachtung und prüft die exportierten PVA-Polynome. Körper- statt
Kreisrückläufe vermeiden künstliche Blockaden benachbarter Fahrspuren. Ein
Wiederanlauf bewahrt die eigene Pose einschließlich unaufgewickelter Gierrichtung.
Die Regler-, Dienste-, Funkkanal-, Leitstand- und Sensorprüfungen belegen
Bausteine; sie belegen weder einen integrierten Flottenlauf noch reale Sensorik.

## Historischer Stopp vor der Schwellenkorrektur: fehlender Aufzugboden

Am obligatorischen aktiven Port `LiftPort_EG_inward` verband die damals gepinnte
Geometrie Kabinenboden und Flurboden nicht durchgehend. Die Lücke war keine
zu enge geplante Kurve: Ein positiver Streifen über die **gesamte aus der Quelle
abgeleitete Türöffnung** besitzt keine tragende native Geometrie. Jede
Verbindung von der Kabine zum Flur muss diesen Streifen queren.

Der konservative Zeuge im Gebäudebezug lautet:

| Koordinate | Streifen / Kontaktband in Darstellungs-mm |
|---|---|
| X | 12642,827703 bis 12679,952703 (Breite 37,125) |
| Y | 15608,108108 bis 16529,729730 (vollständige Quellöffnung) |
| Z (natives Prisma) | −20 bis +20 um die EG-Bodenhöhe |

Der Mesh-Nachweis betrachtet auch andere Körper als ausgewiesene Bodenplatten:
er projiziert sämtliche Flächen im Band Z = 0 bis +20 mm und findet im ganzen Streifen
keine Stützung. Das unabhängige native Prisma erweitert das Z-Band auf −20
bis +20 mm; seine Prüfung durchsucht die AABBs aller
**2758 Gebäudekörper** und prüft die 14 nahen BReps exakt. Der Abstand des
vollständigen Streifenprismas zur nativen Gebäudewelt beträgt mindestens
**37,125 mm**; das Schnittvolumen ist null. Dies bestätigt einen fehlenden
Bodensteg unabhängig von Raster, Route und Dreieckstessellierung. Die Zahl
2758 betrifft diese fokussierte Gebäudeprüfung; der L01-Kurvennachweis
verwendet separat die gesamte gebundene Welt mit 3441 Körpern.

Die lokalen Nachweise für diesen historischen Befund sind
`exports/building-fleet/lift-preflight/inner-port-support-barrier.json` sowie
`exports/building-fleet/lift-threshold/native-eg-threshold-strip.json` mit
Reproduzierer `check_native_threshold_strip.py`. Der Preflight kann separat
mit einem neuen Weltexport ausgeführt werden. Exitcode 2 meldet einen
ausstehenden Nachweis beziehungsweise eine festgestellte Sperre.

```sh
python3 scripts/build_building_walkthrough.py --no-rebuild
python3 scripts/building_fleet_lift_checks.py \
  --walkthrough 'exports/building-walkthrough/<Revision>' \
  --output exports/building-fleet/lift-preflight/current-support-barrier.json
```

Dieser Einstieg prüft einen konkreten Zeugen für eine Stützungslücke;
das Ausbleiben dieses Zeugen beweist keine vollständige Aufzugfreigabe. Heute gilt
die oben dokumentierte Eigentümerannahme für höchstens 15 mm geschlossene
Bodenlücke; eine reale Radüberbrückung bleibt unqualifiziert. Der geometrische
Bodenstützungsnachweis bleibt erforderlich. Quellen, native CAD-Ausgaben
und Prüfberichte sind über SHA256 gebunden. Es wurden keine historischen
Berichte umgepinnt und keine Schwelle, Tür, Kabine oder Gebäudequelle verändert.

Der ursprüngliche Auftrag verlangte hier ausdrücklich Anhalten und Berichten.
Daher gab es damals keinen vollständigen Seed-Lauf, keine bestätigte Zielabdeckung,
keine Flotten-Aufzugsstatistik, keinen nativen Gesamtkurvennachweis und kein
qualifiziertes BF01-Browserprogramm. Die damaligen unfertigen Missions-,
Laufzeit- und Browserentwürfe bleiben unter
`exports/building-fleet/incomplete-components/` erhalten. Der Folgeauftrag
BF01-2 überprüft die wiederverwendeten Bausteine erneut, ergänzt insbesondere
die atomare Zusage von Start- und Ziel-Wartebucht vor dem Aufzugruf und prüft
die Gesamtintegration separat. Alte Entwürfe sind kein neuer Nachweis.

Der damals erforderliche nächste Schritt war eine ausdrücklich freigegebene
Geometriekorrektur der befahrbaren Aufzugsschwelle in der gemeinsamen
Gebäudequelle mit neuen nativen und Bodenstützungsnachweisen. Für den
Folgeauftrag bleiben Treppenkern-Ausschluss, alle übrigen Ziele, Bench-Sperren und
unveränderte TR01-/L01-Quellen verbindlich. Ein Aufheben der Bodenprüfung oder
ein erfundener virtueller Steg wäre kein zulässiger Fortsetzungsschritt.

Die Annahmen E1–E8 bleiben bestehen: bestätigte bzw. unbestätigte Zielnutzungen
(E1), fünf aktive Kellerziele und die ausdrückliche Rückstellung K0_013 (E2),
Depot nur in R0_004/R0_013 (E3), synthetische getrennte Leerfahrtgrenzen (E4),
referenzierte Rundumscan-Annahme und 75 mm Abstand (E5), logischer Leitstand
(E6), höchstens zwei nur bei nachgewiesenem Kabinenfreiraum (E7) und die
statische L01-TR01-Instanz (E8). Bei diesem historischen Lauf war im EG und
KG jeweils nur die innere Aufzugseite aktiv. Im aktuellen Gebäude öffnen bei
einem Halt im EG beide Seiten. BF01 wählt für seine Wege im EG weiterhin die
innere Seite aus der Flottenquelle, während die Türsteuerung und die
synthetischen Scans beide offenen Seiten abbilden. Für diese Gebäudeänderung
sind neue Welt-, Cache- und Fahrtnachweise erforderlich. Reale Navigation,
menschlicher Vergleich, Personen,
Tür-/Aufzugsautomatik, Netzwerk, Hardware und Pages bleiben ungeprüft bzw.
unveröffentlicht.

### Unabhängige native Kontaktbestätigung

Die beiden statischen Zeugen wurden zusätzlich mit den exakten nativen BReps
überprüft, unabhängig von Raster und Dreiecksprojektion. Bei unveränderter,
korrekt offener Referenztür ergibt Chassis/Türblatt ein positives Schnittvolumen
von 561.210,810 mm³; Haube/Fensterbank ergeben 45.019,010 mm³. Beide exakten
Abstände sind null. Quelle und native Artefakte sind im lokalen
`native-negative-witnesses.json` gepinnt; der Reproduzierer heißt
`check_l01_native_witnesses.py`. Das sind zwei negative statische Zeugen,
kein vollständiger nativer Fahrweg- oder Flottennachweis.

## Historischer Prüfstand vor BF01-2

Die gezielte BF01-Pythonsuite besteht **121 Tests ohne Skip**; sie enthält
auch die ausdrücklich aktivierte Regression am aktuellen gepinnten
Aufzugsexport. Dazu bestehen sieben Kamerakit-Quelltests und neun
Markdown-Linkprüfungen. Die lokalen Prüfprotokolle liegen unter
`exports/building-fleet/l01-connector/final-bf01-tests.log` und
`exports/building-fleet/lift-preflight/lift-check-tests.log`.

Die erneut ausgeführte Python-Rundgangsuite meldet 62 Tests: 61 bestanden,
ein optionaler Schema-Test wurde wegen fehlendem `jsonschema` übersprungen.
Es wurde nichts installiert; der Skip ist kein bestandener Schema-Nachweis.
Die drei bestehenden JavaScript-Prüfungen für Interaktion, Aufzug und freie
Kamerakollision bestehen. Der normale Rundgangexport wurde nicht verändert.

Die alten L01-Lokal-/Gegenverkehrstests sind in diesem isolierten Worktree
wegen des fehlenden ignorierten
`cad/tr01-workcell/shared-build-report.json` nicht ausführbar. Die alten
Mehrfahrzeug-Quelltests bestehen (sieben Tests) mit einem zusätzlich
ausdrücklich übersprungenen Programmtest mangels dessen lokalem Build.
Der fehlende Altbuild wurde nicht durch veraltete Artefakte ersetzt. Die
zehn geschützten Module sind bytegleich zur Arbeitsbasis `80abbc7`.

Die native Einzelkurvenprüfung und die native Schwellenprüfung sind die
oben getrennt beschriebenen Geometrienachweise. Ein vollständiger
Flottenlauf, ein nativer Gesamtprogrammcheck und die BF01-WebGL-Prüfung
wurden wegen des Schwellenstopps nicht ausgeführt. Der lokale
`exports/building-fleet/l01-connector/fleet-report.json` führt deshalb
den Status `blocked_geometry` und keinen bestandenen Gesamtlauf.
Der Prüfstand `f46b8d3` entstand lokal auf `codex/building-fleet-demo` ohne
Merge, Push oder Pages-Veröffentlichung. Die damalige Integration in den
`master` änderte keine geprüfte Geometrie und führte keinen neuen
Flottenlauf aus. Der oben genannte Gesamtbericht bleibt ein historischer
Bericht zu `f46b8d3`; Push und Pages-Veröffentlichung bleiben gesperrt.

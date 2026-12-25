# TB01 · Simulation und Arduino-/PoE-Vorschlag

Die Simulation verwendet die vorhandene [TB01-Konstruktion](servo-tip-box-tb01.md),
ihre Gelenkrahmen und aus dem geprüften FreeCAD-Modell abgeleitete Netze.
Die Konstruktion, Spitzenplätze und bisherigen CAD-Nachweise bleiben erhalten.
Regler, mechanisches Modell und simulierte Nachrichten sind getrennt.
Es werden keine realen Geräte, Netzwerksockets, PoE-Elektronik oder Bestände
angesprochen. Ein geplanter HTTP-Vertrag ist noch kein Netzwerkadapter.

## Vorschlag für den ersten Aufbau

Ich würde einen **Arduino UNO R4 Minima, Ethernet Shield 2 und aktiven
IEEE-802.3af-PoE-Splitter** verwenden. Der Minima benötigt kein Funkmodul;
das Shield kommuniziert über den W5500 und SPI. Der Splitter liefert Ethernet
und beispielsweise 12 V. Der Arduino wird über VIN versorgt, ein eigener
5-V-DC/DC-Zweig versorgt den Servo. Signalmasse auf der Niederspannungsseite
verbinden; den Servostrom nicht durch den Arduino führen.

```mermaid
flowchart LR
  S[PoE-Switch] -->|Ethernet + Strom| P[Aktiver PoE-Splitter]
  P -->|Ethernet| E[W5500 / Ethernet Shield 2]
  E --> A[UNO R4 Minima]
  P -->|12 V| A
  P -->|12 V| D[5-V-DC/DC für Servo]
  D --> M[Servo in abziehbarer Kassette]
  A <-->|Befehl und Servo-Istwinkel| M
  L[Kassettenverriegelung] --> A
```

Ein Beispiel für einen passenden **Splittertyp** ist der TL-POE10R: Laut
[Herstellerdatenblatt](https://static.tp-link.com/TL-POE10R%28UN%29_V5_Datasheet.pdf)
unterstützt er 802.3af und liefert bei 12 V bis 12 W. Das ist keine bereits
gemessene Leistungsbilanz unserer Box. Servo-Anlauf-/Blockierstrom,
Controllerverbrauch, Wandlerverluste, Absicherung und Spannungsstabilität
müssen am Muster bestimmt werden. Ein passiver Einspeiseadapter ersetzt
keinen aktiven PoE-Splitter.

Das [Ethernet Shield 2](https://store.arduino.cc/products/arduino-ethernet-shield-2)
unterstützt ein zusätzliches PoE-Modul; das nackte Shield allein wandelt
PoE nicht in die benötigte Versorgung. Für den ersten Aufbau ist der externe
Splitter einfacher zu wechseln und zu messen.
Der [Minima](https://docs.arduino.cc/hardware/uno-r4-minima/) akzeptiert
6–24 V an VIN und besitzt 32 KiB SRAM. Arduino führt
[Ethernet und Servo in seiner R4-Kompatibilitätsliste](https://github.com/arduino/uno-r4-library-compatibility/blob/main/readme.md)
als getestet; bei Ethernet sind einzelne Beispiele anzupassen. Unsere konkrete
Kombination wurde noch nicht kompiliert oder mit Hardware geprüft.
Die [Arduino-Hinweise zur Servoversorgung](https://support.arduino.cc/hc/en-us/articles/360017053760-Troubleshoot-servo-motors)
erläutern die separate Versorgung mit gemeinsamer Masse.

Die Steuerplatinen gehören in ein separates Gehäuse auf der Arbeitsplatte außerhalb des
sterilisierbaren Kastens. Der UNO-/Shield-Stapel passt nicht in die bislang
modellierte kleine Servokassette. Servo- und Sensorleitungen erhalten lösbare
Stecker. Elektrische Sensoren bleiben an der abnehmbaren Einheit;
ihre Montage ist noch zu konstruieren. Die Simulation verwendet jetzt
**Servo-Positionsrückmeldung statt zweier Deckel-Endschalter**. Der Regler
leitet die Endlagen aus dem gemessenen Ausgangswinkel ab: kalibrierte
Nullstellung beziehungsweise Öffnungswinkel aus der Konstruktion, jeweils
mit 1° angenommenem Toleranzband und 30 ms Bestätigungszeit. Ein RC-Sollwinkel
belegt weiterhin keine erreichte Position.

Diese Ableitung setzt die formschlüssige, eingerastete und intakte Kupplung
voraus. Die Freigabe der eingesetzten, verriegelten Kassette bleibt erhalten.
Ein gebrochener Mitnehmer kann vom Servowinkel allein nicht erkannt werden;
der Status benennt daher `inferred_from_retained_intact_coupling` und keine
unabhängige Deckelbeobachtung. Falls letztere benötigt wird, muss ein
separater Deckelsensor erhalten bleiben, beispielsweise berührungslos und
ebenfalls an der abnehmbaren Einheit.

Ein Kandidat ist der **FEETECH SCS0009**: Das
[Herstellerdatenblatt A/0](https://www.feetechrc.com/Data/feetechrc/upload/file/20260622/6391771873533994748433885.pdf)
nennt 13,2 ± 1 g, TTL-Halbduplexkommunikation und Rückmeldung von Position,
Geschwindigkeit, Last, Spannung und Temperatur. Die Winkelauflösung beträgt
rund 0,293°; Auflösung ist keine zugesicherte Positioniergenauigkeit.
Er benötigt einen passenden Busadapter statt der PWM-Servo-Ansteuerung.
Die bisherige MG90S-CAD-Hülle bleibt eine Referenz; der Kandidat ist noch
nicht mechanisch eingepasst oder mit Arduino-Firmware geprüft.

## Bedienung und Fehlerfälle

Den Deckel direkt anklicken oder nach Klick ins Modell die Leertaste drücken.
Ziehen dreht die Ansicht. Unter „Testbefehle und Nachrichten“ steht zusätzlich
eine normale Tastaturbedienung bereit. Die Kassettendemontage ist eine
simulierte Bedienerhandlung: erst Antrieb isolieren, dann den unverlierbaren
Daumenriegel 4 mm gerade lösen und die Kassette abziehen. Alle Leitungen
bleiben am abgenommenen Modul; an der Box ist kein elektrischer Steckvorgang
erforderlich. Die Verriegelung wird beim Wiederaufsetzen bewusst geschlossen.
Es wird kein automatischer Riegelantrieb behauptet.

- Öffnen und Schließen laufen mit der gemeinsamen begrenzten S-Kurve. Die
  angenommenen Grenzen ergeben rund 0,642 s Bewegungszeit, zuzüglich
  Rückmeldungsentprellung und modellierter Nachrichtenlatenz. Das sind keine
  Herstellergrenzen oder gemessenen Arduino-Zeiten.
- Ein belegter Schließbereich sperrt das Schließen und unterbricht einen
  laufenden Schließvorgang. Das Eingangssignal ist synthetisch und noch an
  keinen Roboter, Scanner oder realen Sensor gebunden.
- Die simulierte Rückmeldung stammt aus der tatsächlichen Wellenstellung,
  wird alle 20 ms erfasst und mit rund 0,293° quantisiert. Fehlende,
  nicht endliche, außerhalb des zulässigen Bereichs liegende, zukünftige,
  zurückdatierte oder über 100 ms alte Rückmeldungen sperren den Antrieb.
  Nur Messwerte mit fortschreitenden Zeitstempeln zählen für die 30 ms
  Bestätigungszeit. Für den Abschluss ist ein Messwert ab dem Ende der
  Sollbewegung erforderlich. Eine Blockade endet nach dem Bewegungstimeout mit Fehler. Ein Sollwinkel
  wird nie als Positionsbestätigung verwendet.
- Bei reinem Datenverlust beendet der lokale Regler eine bereits angenommene
  Bewegung anhand der lokalen Positionsrückmeldung. Nicht zugestellte Befehle werden verworfen
  und nach Wiederverbindung nicht automatisch erneut gesendet.
- PoE-Stromverlust schaltet den simulierten Antrieb ab. Nach Rückkehr ist eine
  ausdrückliche Quittierung mit bestätigter Endlage erforderlich. Bei einer
  Zwischenstellung bleibt Referenzierung offen; der Simulator erfindet keine
  geschlossene Lage. Ein neuer Simulationslauf ist eine neue synthetische
  Anfangsaufstellung, kein implementiertes Homing-Verfahren.

Das stromlose mechanische Verhalten ist ungeprüft. Die dargestellte Stellung
wird beim Stromausfall nur für die Visualisierung eingefroren; daraus folgt
kein Halt durch den realen Servo. Ein reales Wiederanlauf-/Referenzkonzept
benötigt weitere Auslegung und echte kalibrierte Winkelrückmeldung oder eine
mechanische Entkopplung. Der simulierte Istwinkel ersetzt diesen Hardwaretest nicht.

## Vorgesehener Befehlsvertrag

Die Quelle ist [servo-tip-box-simulation.shared.json](../model/servo-tip-box-simulation.shared.json).
Geplant sind `GET /api/v1/status` und `POST /api/v1/commands` mit JSON:

```json
{"boot_id":"TB01-sim-1","seq":1,"id":"auftrag-1","action":"open","deadline_s":1.0}
```

`action` ist `open`, `close` oder `acknowledge`. `boot_id` stammt aus einer
frischen Statusabfrage, `seq` steigt für jeden verarbeiteten neuen Auftrag.
`deadline_s` bezieht sich auf die Gerätezeit derselben Bootkennung.
Die Antwort unterscheidet Annahme, Abschluss und Ablehnung; erst die Endlage
beendet eine Bewegung. Die letzten 32 IDs sind idempotent. Verdrängte alte
Sequenzen, andere Bootkennungen und geänderte Nutzungen derselben ID werden
abgewiesen. Das ist keine Authentifizierung oder persistente Gerätebuchführung.

HTTP-Server, Firmware, Servo-Busadapter, Winkelkalibrierung, Watchdog, elektrische
Schutzfunktionen und Hardwaretests sind nächste Schritte. Eine spätere
SiLA-/GENtle-Anbindung kann diesen Geräteadapter kapseln; sie ist hier
nicht implementiert. Die Simulation ist kein Nachweis echter LAN-Latenz,
Funktionssicherheit oder Sterilisation.

## Reproduzieren und prüfen

```sh
python3 scripts/build_servo_tip_box_simulation.py \
  --cad-report /absoluter/pfad/zur/CAD-Arbeitskopie/cad/servo-tip-box/shared-build-report.json
python3 -m unittest discover -s tests -p test_servo_tip_box_simulation.py -v
node --test tests/servo_tip_box_simulation.test.cjs
```

Der Builder prüft die Quellpins und native Dateiprüfsumme, bevor er das
vorhandene Modell tesselliert. Mit `--freecad-python` kann eine andere
FreeCAD-Laufzeit angegeben werden. Danach entstehen eine eigenständige
`index.html`, ein Inline-Fragment und Berichte unter `exports/tb01-simulation/`.
Die Ansicht enthält ihre Daten und benötigt keinen Internetzugang oder Broker.
`--fragment /absoluter/pfad.html` schreibt zusätzlich eine Inline-Fassung.

Die Tests kontrollieren vollständige PVA-Intervallgrenzen, Browser-FK gegen
die gemeinsame Konstruktion sowie Ende-/Fehler-/Wiederanlaufbedingungen.
Der Schematest verwendet `jsonschema` aus der vorhandenen
`requirements/walkthrough-test.lock`; die Reglerprüfungen benötigen Node.js 18+.
Die vorhandene endliche CAD-Kollisionsprüfung wird referenziert; eine neue
kontinuierliche Kollisions-, Kraft- oder Stromprüfung wird nicht behauptet.

# MakerWorld: so stellst du das Modell ein

Alles zum Kopieren. Die Oberfläche von MakerWorld ändert sich gelegentlich, die Bezeichnungen unten können leicht abweichen.

## 0. Vorher klären

- **Passprobe:** Die Schale ist geometrisch geprüft, aber noch nicht am echten Gerät anprobiert. Entweder zuerst Testring und Probeschale drucken und das Ergebnis eintragen, oder die Beschreibung bleibt ehrlich bei „Prototyp“ (so steht es unten).
- **Fotos:** Mindestens ein Foto vom echten Aufbau (Pi, Display, Echo Dot in der Schale). Bis dahin das Vorschaubild `review/EchoPi_Vorschau.png` als Platzhalter, das ist nur eine Konstruktionsvorschau.
- **Lizenz:** Du wählst sie beim Hochladen. Die Projektlizenz ist noch nicht festgelegt, entscheide das vorher.
- **Konto:** Du brauchst ein Konto bei MakerWorld und die Zustimmung zu den Nutzungsbedingungen. Das machst du selbst.

## 1. Dateien vorbereiten

1. In **Bambu Studio** `exports/EchoPi_Schale_5mm_v3_ohne_Noppen.3mf` öffnen.
2. Falls das Teil nicht auf dem Druckbett liegt: „Auf Druckbett ablegen“. Die Ringunterseite muss unten liegen.
3. Filament **PETG**, Düse 0,4 mm, Schichthöhe 0,20 mm, 4 Wandlinien, 5 obere und untere Schichten, 30–35 % Infill, **Stützen an** (zum Beispiel Baumstützen).
4. Slicen, Vorschau prüfen (untere Schalenkante, Querstege, Haltekanten) und als **Projekt/3MF mit Profil** speichern. MakerWorld zeigt dann Druckzeit, Gewicht und Einstellungen an.
5. Zusätzlich bereithalten: `Testring_ID84.5mm.stl`, `Testring_ID84.1mm.stl`, `Testring_ID84.9mm.stl`, `Probeschale_5mm_flach.stl` als Zusatzdateien.

Nicht hochladen: `review/EchoPi_Ansicht.glb` (nur Ansicht, kein Druckteil).

## 2. Hochladen

1. Auf makerworld.com anmelden.
2. Oben auf **Hochladen / Upload** (oder **Create → Upload 3D model**) gehen.
3. Die gespeicherte 3MF-Datei hineinziehen. Weitere Dateien (Testringe, Probeschale) als zusätzliche Modelle oder Anhänge hinzufügen.
4. Titel, Beschreibung, Kategorie, Tags und Fotos eintragen (Texte unten).
5. Druckprofil prüfen (Drucker, Düse, Filament, Zeit, Gewicht) und, falls gefragt, den Profilnamen vergeben.
6. Lizenz wählen.
7. Vorschau ansehen, dann **Veröffentlichen**. Du kannst es zuerst als Entwurf speichern.
8. Danach die Adresse der Modellseite in die Landingpage eintragen (Platzhalter im Abschnitt „Aufbau“, Knopf „3D-Druckteil kostenlos auf MakerWorld laden“) und ins README.

## 3. Titel

**Deutsch:** EchoPi: Schale für Raspberry Pi 3B+ mit Display auf dem Echo Dot 2

**Englisch:** EchoPi: Raspberry Pi 3B+ and display tray for the Echo Dot 2

## 4. Kategorie und Tags

Kategorie: Elektronik-Zubehör / Halterungen (die passendste in der Liste wählen).

Tags: `raspberry pi`, `raspberry pi 3`, `echo dot`, `alexa`, `holder`, `stand`, `tray`, `case`, `touch display`, `smart speaker`, `ai agent`, `pipix`, `petg`

## 5. Beschreibung (Deutsch, zum Einfügen)

```
EchoPi: eine gedruckte Schale, die einen Raspberry Pi samt kleinem Touch-Display schräg auf einen Echo Dot 2 stellt. Ohne Schrauben, in einem Stück gedruckt.

Gedacht für PIpix, einen persönlichen KI-Agenten für alte Hardware: Der Echo Dot ist Ohr und Stimme, der Pi das Gehirn, das Display die Anzeige. Alles gebraucht oft zusammen für etwa 30–40 Euro.

STATUS: Prototyp, Version 3. Geometrisch geprüft, aber noch keine Passprobe am echten Gerät. Drucke bitte zuerst den Testring und die flache Probeschale (siehe unten).

WAS DU BRAUCHST
- Echo Dot 2 (2016, 83,5 mm Durchmesser, 32 mm Höhe)
- Raspberry Pi 2/3/3B+ (Platine 56 × 85 mm)
- optional ein kleines Touch-Display

MASSE
- Aufnahme für die Platine innen 61 × 90 mm (2,5 mm Luft je Seite), 5 mm tief
- Neigung 65° zur Tischfläche (25° nach hinten)
- Echo-Dot-Ring 84,5 mm Innendurchmesser
- Belüfteter Boden, unterer Anschlag, zwei kleine Haltekanten
- USB und LAN bleiben oben offen, die langen Seiten haben Aussparungen für die Anschlüsse
- Keine Stifte, keine Noppen, keine Verschraubung

DRUCKEN
1. Zuerst den Testring (84,5 mm) bei 100 % drucken. Er soll ohne Kraft aufsitzen. Zu locker: Testring 84,1 mm. Zu eng: Testring 84,9 mm.
2. Dann die flache Probeschale drucken und mit dem echten Pi prüfen.
3. Dann die komplette Halterung drucken: Ringunterseite auf dem Druckbett (die Datei ist schon so ausgerichtet), Stützen an.
Startwerte (0,4-mm-Düse): PETG, 0,20 mm Schichthöhe, 4 Wandlinien, 5 obere/untere Schichten, 30–35 % Infill. Das sind Startwerte, kein auf einem bestimmten Drucker erprobtes Profil.
Das Modell nicht skalieren, das ändert auch das Innenmaß der Schale.

EINLEGEN
Pi ausschalten, USB/LAN zeigen nach oben, SD-Kartenende nach unten. Das untere Platinenende leicht schräg unter die beiden Haltenasen schieben und ablegen. Dann die Halterung auf den Echo Dot setzen. Prüfe an der Probeschale, ob Lötstellen oder Bauteile auf der Unterseite aufsetzen.

HINWEISE
- Die Ringauflagen und seitlichen Streben können Licht- oder Mikrofonbereiche am Rand teilweise verdecken. Tasten, Mikrofon, Wärmeabfuhr und Kippsicherheit am echten Aufbau prüfen.
- Das ist keine verriegelte Transporthalterung. Zum Tragen Ring und Dot getrennt aufnehmen.
- Ein ordentliches Netzteil verwenden.

DATEIEN
Komplette Halterung (3MF und STL), flache Probeschale, drei Testringe (84,1 / 84,5 / 84,9 mm). Die parametrische CAD-Quelle und die Druckanleitung liegen im Projekt auf GitHub: github.com/dasn3st/pipix-agent
```

## 6. Description (English, to paste)

```
EchoPi: a printed tray that stands a Raspberry Pi with a small touch display at an angle on top of an Echo Dot 2. No screws, printed in one piece.

Made for PIpix, a personal AI agent for old hardware: the Echo Dot is ear and voice, the Pi is the brain, the display is the screen. All second-hand, often around 30-40 euros together.

STATUS: Prototype, version 3. Geometrically checked, but not yet test-fitted on the real device. Please print the test ring and the flat test tray first (see below).

WHAT YOU NEED
- Echo Dot 2 (2016, 83.5 mm diameter, 32 mm height)
- Raspberry Pi 2/3/3B+ (board 56 x 85 mm)
- optional: a small touch display

DIMENSIONS
- Board pocket 61 x 90 mm inside (2.5 mm clearance per side), 5 mm deep
- Tilt 65 degrees to the table (25 degrees backwards)
- Echo Dot ring 84.5 mm inner diameter
- Vented floor, lower stop, two small retaining lips
- USB and LAN stay open at the top, the long sides have cut-outs for the connectors
- No pins, no standoffs, no screws

PRINTING
1. Print the test ring (84.5 mm) first at 100 %. It should sit on without force. Too loose: 84.1 mm test ring. Too tight: 84.9 mm test ring.
2. Then print the flat test tray and check it with the real Pi.
3. Then print the full holder: ring underside on the bed (the file is already oriented), supports on.
Starting values (0.4 mm nozzle): PETG, 0.20 mm layer height, 4 walls, 5 top/bottom layers, 30-35 % infill. These are starting values, not a profile proven on a specific printer.
Do not scale the model, that also changes the inner size of the tray.

FITTING
Power the Pi off, USB/LAN face up, SD card end down. Slide the lower end of the board slightly tilted under the two retaining lips and lay it down. Then place the holder on the Echo Dot. Check with the test tray whether solder joints or parts on the underside touch the floor.

NOTES
- The ring supports and side struts can partly cover light or microphone areas at the edge. Check buttons, microphone, heat dissipation and tip-over safety on the real build.
- This is not a locked transport holder. Lift ring and Dot separately to carry them.
- Use a decent power supply.

FILES
Full holder (3MF and STL), flat test tray, three test rings (84.1 / 84.5 / 84.9 mm). The parametric CAD source and the printing guide are in the project on GitHub: github.com/dasn3st/pipix-agent
```

## 7. Kurztext für „Zusammenfassung“ / Teaser

DE: Schräge Schale für Raspberry Pi 3B+ und kleines Display auf dem Echo Dot 2. Ohne Schrauben. Prototyp.

EN: Angled tray for a Raspberry Pi 3B+ and small display on top of an Echo Dot 2. No screws. Prototype.

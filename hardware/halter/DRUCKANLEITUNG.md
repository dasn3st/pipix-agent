# EchoPi – Schale mit 5 mm Vertiefung

Stand: 08.12.2026 · Version 3 ohne Stifte und Noppen · geometrisch geprüft, noch keine physische Passprobe.

## Maße

- Raspberry-Pi-2/3-Platine: **56 × 85 mm**, hochkant.
- Freiraum: **2,5 mm an jeder Seite**; Aufnahme innen **61 × 90 mm**.
- Vertiefung: **5 mm ab den ebenen Bodenstegen bis zur Oberkante der Seitenwände**.
- Neigung: **65° zur Tischfläche**, also 25° nach hinten aus der Senkrechten.
- Echo-Dot-Ring: **84,5 mm Innendurchmesser**, ausgelegt auf den Echo Dot 2 von 2016 mit nominell 83,5 mm Durchmesser und 32 mm Höhe.

Die Schale hat einen belüfteten Boden, einen unteren Anschlag und zwei kleine Haltekanten. USB/LAN bleiben oben offen; die langen Seiten haben Aussparungen für die Anschlüsse. Es sind alle vier erhöhten Platinenauflagen und beide Zentrierstifte entfernt. Die Bodenstege sind eben, die Platine wird ohne Verschraubung eingelegt.

Die gesamte flache Probeschale ist jetzt **9 mm hoch: 4 mm Boden + 5 mm Vertiefung**. Ein zusätzlicher Abstand unter der Platine ist ohne Noppen nicht mehr vorhanden. Deshalb beim Einlegen mit der Probeschale prüfen, ob Lötstellen oder unterseitige Bauteile auf den Bodenstegen aufsetzen. Die Kollisionsprüfung enthält nur die nackte Platinenkontur, nicht diese Bauteile.

## Dateien

| Datei | Verwendung |
|---|---|
| `exports/EchoPi_Schale_5mm_v3_ohne_Noppen.stl` | Komplette Halterung als ein Druckteil, Maße in mm |
| `exports/EchoPi_Schale_5mm_v3_ohne_Noppen.3mf` | Dasselbe Modell mit expliziter mm-Einheit, ohne Druckerprofil oder G-Code |
| `exports/Probeschale_5mm_flach.stl` | Nur die Schale, flach zum sparsamen Prüfen von Platine, Haltenasen und Kabeln |
| `exports/Testring_ID84.5mm.stl` | Erste Passprobe am Echo Dot |
| `exports/Testring_ID84.1mm.stl` | Engere Alternative, wenn 84,5 mm zu locker ist |
| `exports/Testring_ID84.9mm.stl` | Weitere Alternative, wenn 84,5 mm zu eng ist |
| `review/EchoPi_Vorschau.png` | Konstruktionsvorschau; Elektronik und Display nur schematisch |
| `review/EchoPi_Ansicht.glb` | 3D-Ansicht einschließlich schematischer Geräte; **nicht als Druckteil verwenden** |
| `parameters.json`, `build.py` | Parametrische CAD-Quelle |
| `exports/*.scad` | OpenSCAD-Ausgaben derselben Geometrie |

## Druck

1. Zunächst den **84,5-mm-Testring** mit 100 % Skalierung drucken. Der Ring soll ohne Kraft aufgesetzt werden können und mit seinen drei Auflagen auf dem oberen Rand sitzen. Der Testring prüft den Durchmesser; die endgültige Halterung reicht 3 mm weiter an der Seite herunter.
2. Danach die **flache Probeschale** drucken und mit dem echten Pi samt Display und benötigten Kabeln prüfen. Sie ist eine eigenständige Passprobe und wird nicht an den Ring montiert.
3. Die komplette Halterung mit der **Ringunterseite auf dem Druckbett** drucken. Die STL ist bereits so ausgerichtet. In Bambu Studio nach dem Import „Auf Druckbett ablegen“ verwenden, falls der Import die Position verändert.

Vorgesehener Ausgangspunkt für eine 0,4-mm-Düse: PETG, 0,20 mm Schichthöhe, 4 Wandlinien, 5 obere/untere Schichten, 30–35 % Infill. Temperaturen und Kühlung aus dem zum tatsächlichen Filament passenden Herstellerprofil übernehmen. Das sind Startwerte, kein auf einem bestimmten Drucker erprobtes Profil.

Für die **komplette Halterung Stützen aktivieren**, zum Beispiel Baumstützen. Die untere Schalenkante, die Querstege und Haltekanten müssen in der Schichtvorschau geprüft werden. Keine automatische Optimierung verwenden, die den Ring vom Druckbett wegdreht. Auch die kleine Probeschale braucht unter den Haltekanten gegebenenfalls lokale Stützen.

Nicht das ganze Modell skalieren, um einen anderen Ringdurchmesser zu erreichen: Das würde auch das Innenmaß der Schale verändern. Falls ein anderer Testring besser passt, nur `diametral_clearance` in der CAD-Quelle ändern und neu exportieren.

## Einlegen

1. Pi ausschalten und zunächst ohne Kabel einsetzen. USB/LAN zeigen nach oben, das SD-Kartenende nach unten.
2. Das untere Platinenende leicht schräg unter die beiden kleinen Haltenasen führen. Die Nasen überdecken nur die äußeren Platinenkanten, nicht das Displayglas.
3. Platine behutsam in die Schale ablegen. Es gibt keine Stifte, auf die Bohrungen ausgerichtet werden müssen.
4. Unterseitige Bauteile und Lötstellen sowie Steckerfreiheit an der Probeschale prüfen. Bei ungewolltem Aufsetzen nicht auf die Platine drücken; dann muss der betreffende Bodenbereich ausgespart werden. Der Displayüberstand ist in der Vorschau nur angenähert.
5. Halterung auf den Echo Dot setzen, Kabel mit Spiel verlegen. Die Haltenasen und der untere Anschlag sichern die normale geneigte Aufstellung. Das ist keine verriegelte Transporthalterung; zum Tragen Ring und Dot getrennt aufnehmen.

Die drei Ringauflagen und die seitlichen Streben können Licht- oder Mikrofonbereiche am Rand teilweise verdecken. Tastenbedienung, Mikrofonempfang, Wärmeabfuhr und Kippsicherheit mit dem echten Aufbau prüfen; diese Eigenschaften lassen sich aus einem Foto nicht abschließend bestätigen.

## Prüfung und Bearbeitung

Die exportierten STL-Dateien wurden erneut eingelesen: geschlossene Volumen, konsistente Flächenausrichtung und jeweils ein zusammenhängender Körper. Das Hauptmodell wurde zusätzlich von Bambu Studio als ein manifoldes Teil eingelesen. Kollisionsprüfung gegen den nominellen Echo-Zylinder und die gelochte Pi-Platine: kein Volumenüberlapp. Display und Stecker sind nur Platzhalter, keine vollständigen Kollisionsmodelle. Ein Druckerprofil wurde nicht gewählt und es wurde kein Druck gestartet.

Zum Ändern Werte in `parameters.json` anpassen und im Verzeichnis `design` ausführen:

```sh
python3 build.py
```

Benötigt: `numpy`, `manifold3d`, `trimesh`, `matplotlib`. `board_clearance` ist das **gesamte** Zusatzmaß: 5 mm ergeben 2,5 mm je Seite. `tray_depth` ist die Tiefe ab Oberseite der Bodenstege. Die SCAD-Dateien sind feste CSG-Exporte; die benannten Parameter stehen in der JSON-Datei.

## Maßquellen

- Echo Dot 2, Oktober 2016, 83,5 × 83,5 × 32 mm: [Amazon-Geräteübersicht](https://de.amazonforum.com/s/identify-your-echo-device).
- Pi 2B, 85 × 56 mm, gleiche Bauform wie B+: [Raspberry Pi – Classic single-board computers](https://www.raspberrypi.com/documentation/computers/sbcs.html).
- Montagepunkte 49 × 58 mm, asymmetrische Anordnung auf der 85-mm-Länge: [offizielle B+-Maßzeichnung](https://pip-assets.raspberrypi.com/categories/576-raspberry-pi-model-b/documents/RP-008351-DS-1-raspberry-pi-b-plus-mechanical-drawing.pdf).

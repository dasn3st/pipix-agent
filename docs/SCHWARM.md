# Schwarm-Messungen: zwei alte Raspberry Pis, 40 Subagenten

*English version below.*

Gemessen am 12.12.2026. Ein Raspberry Pi 3B+ (1 GB) und ein Raspberry Pi 2 B (1 GB), per Netzwerkkabel verbunden. Jeder Pi fährt bis zu 20 Subagenten, jeder Subagent ist ein eigener Prozess. Das Sprachmodell läuft **nicht** auf den Pis, sondern in der Cloud (Ollama Cloud, bezahlter Pro-Tarif, `glm-5.3-flash`).

| Haupt-Pi | Zweiter Pi |
|---|---|
| ![Arbeitsansicht mit zehn Subagenten](bilder/schwarm-pi-haupt.png) | ![Arbeitsansicht am zweiten Pi](bilder/schwarm-pi2.png) |

## Saubere Läufe: neue Themen, nach allen Korrekturen

Jede Aufgabe wurde zum ersten Mal gestellt. Bei den Paketen wurde jede genannte Version direkt bei PyPI nachgeprüft.

| Aufgabe (40 Einträge) | Dauer | Ergebnis | Tokens Subagenten | Tokens Haupt-Agent | Runden |
|---|---|---|---|---|---|
| Python-Pakete, Satz A | 48 s | **40 von 40 richtig** | 19.968 | 74.812 | 3 |
| Python-Pakete, Satz B | 87 s | **40 von 40 richtig** | 23.339 | 90.571 | 3 |
| Städte Deutschland | 84 s | 7 ohne Treffer | 63.625 | 90.510 | 3 |
| Städte Österreich/Schweiz | 207 s | 2 ohne Treffer | 71.650 | nicht erfasst | – |
| Lizenzen von Programmen | 75 s | 9 ohne Treffer | 65.353 | 86.614 | 3 |

Bei Städten und Lizenzen ist nur gezählt, ob etwas gefunden wurde, die Richtigkeit ist nicht geprüft.

**Was die Läufe noch aufgedeckt haben (beides behoben):** Speicherte der Haupt-Agent sein Wissen im selben Zug, in dem er die Liste schrieb, kam nur der Schlusssatz an. Und als der zweite Pi mitten in der Messung vom Strom ging, recherchierte der Haupt-Pi nur 20 der 40 Themen. Diese beiden Läufe sind nicht in der Tabelle.

## Ein Pi gegen zwei Pis

Gleiche Themen, gleicher Ausgangsstand, Reihenfolge eins-zwei-zwei-eins, ohne Haupt-Agent (nur der Schwarm). Mittelwert aus je zwei Läufen, 12. Dezember 2026.

| Aufgabe | ein Pi | zwei Pis | Faktor |
|---|---|---|---|
| 40 Paketversionen | 128 s | 93 s | 1,4 |
| 40 Lizenzen (freie Suche) | 71 s | 49 s | 1,4 |
| 40 Städte | 62 s | 39 s | 1,6 |
| 10 Paketversionen | 32 s | 26 s | 1,3 |
| 10 Lizenzen | 29 s | 19 s und 34 s | nicht eindeutig |

- **Tokens:** gleich. Der zweite Pi kostet beim Modell nichts zusätzlich, er ist nur schneller.
- **Qualität:** gleich. Bei den Paketen waren in allen fünf Läufen 40 von 40 Versionen richtig.
- **Arbeitsspeicher:** am Haupt-Pi in der Spitze gleich, weil jeder Pi bis zu 20 gleichzeitig startet. Die Prozessorlast im Mittel sinkt etwas.
- **Ausfall:** Dienst des zweiten Pi mitten im Lauf abgeschaltet: Der Haupt-Pi übernahm, 40 von 40 nach 131 s, so lange wie ein Pi allein.
- **Nicht doppelt so schnell:** Jeder Lauf endet erst mit dem langsamsten Teil. Der zweite Pi ist ein Pi 2 B und meldete während der Messung Unterspannung und Drosselung.

Der Ausfalltest fand noch einen Fehler (behoben): Starb der Dienst mitten im Schwarm, zeigte das Display dauerhaft „arbeitet“.

## Weiterreden, während der zweite Pi arbeitet

Ein großer Auftrag (20 Paketversionen), 5 Sekunden später eine kurze Frage. Gemessen am 13. Dezember 2026, mit Haupt-Agent.

| Weg | kurze Antwort nach | großer Auftrag fertig nach |
|---|---|---|
| ein Pi | 59 s, 71 s | 61 s, 73 s |
| Haupt-Pi delegiert und wartet | 59 s, 97 s | 61 s, 99 s |
| **Hintergrund-Abgabe an den zweiten Pi** | **2 bis 10 s** (5 Läufe) | 71 s, 204 s, 235 s, 643 s, einmal über der alten Frist |

- Der Gewinn liegt in der Erreichbarkeit, nicht im Tempo: Auf dem Pi 2 (älter, mit Unterspannung) dauerte der große Auftrag bis zu zehnmal so lange: Er läuft gedrosselt auf 600 MHz und lud zuletzt mit nur rund 150 KB/s.
- Über den Haupt-Agenten zu delegieren brachte nichts, weil er vor seiner Antwort auf das Ergebnis wartet. Dafür gibt es jetzt die Hintergrund-Abgabe.
- **Gefundene Fehler, beide behoben:** Einmal meldete das Modell „läuft“, ohne etwas gestartet zu haben. „Lass pipix2 das im Hintergrund erledigen: …“ und `/hintergrund …` startet deshalb das Programm selbst. Und die Frist von 240 Sekunden war zu knapp, sie beträgt für Hintergrund-Aufträge jetzt 15 Minuten.

## Vorher und nachher

Gleiche Aufgabe, gleiche Geräte, am selben Abend. Jeder Lauf ist ein Einzellauf, kein Mittelwert.

**40 Python-Pakete: aktuelle Version**

| Stand | Dauer | belegt | Tokens Subagenten | Tokens Haupt-Agent |
|---|---|---|---|---|
| Ausgangsstand | 174 s | 2 von 40 | 122.380 | 51.891 |
| Subagenten ohne langes Nachdenken, PyPI-Schnittstelle | 87 s | 18 von 40 | 9.430 | 52.113 |
| Ladegrenze angehoben, Wikidata | 123 s | 20 von 40 | 26.247 | 123.624 |
| Adressen ohne `https://` erkannt | **60 s** | **40 von 40** | 21.363 | 63.368 |

**40 deutsche Städte: Gründungsjahr und Einwohnerzahl**

| Stand | Dauer | Themen ohne Treffer | Tokens Subagenten | Tokens Haupt-Agent |
|---|---|---|---|---|
| Ausgangsstand (kein einziges Gründungsjahr) | 168 s | 19 | 90.773 | 51.808 |
| Wikipedia nach Namen durchsucht, ganzer Artikel, Wikidata | 207 s | **1** | 163.088 | 80.990 |

Zwischen den Läufen merkt sich der Haupt-Agent, was er gelernt hat. Der letzte PyPI-Lauf profitierte davon: Er formulierte die Aufträge richtig, weil der vorige Lauf an der Form gescheitert war. Ein fünfter Städte-Lauf mit derselben Frage ist nicht in der Tabelle: Der Agent griff auf sein Gedächtnis zurück, startete nur 8 Subagenten und brauchte 700.346 Tokens in 21 Runden. Wiederholte Fragen sind kein sauberer Vergleich.

„Belegt“ heißt: Der Haupt-Agent hat eine Quelle dafür genannt. Quellen können selbst falsch sein, Wikidata wird von Freiwilligen gepflegt.

## Was den Unterschied gemacht hat

| Änderung | gemessene Wirkung |
|---|---|
| Kurze Suchbegriffe statt ganzer Sätze | 40 von 40 Treffern statt 22 von 40 |
| Offizielle Adresse im Auftrag | 40 von 40 Treffern |
| Kurze Begriffe auf Deutsch statt Englisch | 40 gegen 34 bis 38 von 40, Englisch bringt hier nichts |
| Subagenten fassen ohne „Nachdenken“ zusammen (`think: false`) | 2.186 statt 15.423 Ausgabe-Tokens bei vier gleichen Aufträgen, 10,8 s statt 50,2 s |
| Wikipedia als reiner Text statt Webseite | Jahreszahlen aus dem Geschichtsteil kommen an |

## Wie viele Subagenten verträgt ein Pi?

| Subagenten je Pi | RAM-Spitze (3B+ / 2 B) | Befund |
|---|---|---|
| 10 | 66 % / 45 % | läuft locker |
| 20 | 75 % / 54 % | Optimum |
| 30 | 79 % / 64 % | Prozessor staut sich, der 3B+ lagert aus |

Rund 9 MB je Subagent. Temperaturen höchstens 54 °C. Die Wellengröße (5, 10, 20) änderte die Trefferquote nicht, 20 war am schnellsten. Melden Suchseiten Sperren, verkleinert jeder Pi seine Welle selbst und wächst danach wieder.

## Verbrauch

Abgelesen auf der Verbrauchsseite von Ollama. Über die gesamte Messreihe, inklusive aller Proben und Fehlversuche, stieg das 5-Stunden-Fenster von 15,2 % auf 23,2 % und das Wochenkontingent von 63,4 % auf 64,8 %. Die Werte gelten für das ganze Konto in dieser Zeit.

Der größte Posten ist nicht der Schwarm, sondern der Haupt-Agent: Braucht er viele Runden, liest er jedes Mal den ganzen Verlauf erneut.

## Selbst nachmessen

```bash
python3 ~/pipix/schwarmtest.py --form kurz --welle 20 --anzahl 40
```

Der Messlauf sucht und liest nur, ohne Modell, und kostet keine Tokens. Jeder Modellaufruf eines Subagenten steht mit Tokens in `~/.config/pipix/modellrufe.log`.

---

## English

**Keep chatting while the second Pi works** (one large job, a short question 5 s later): the short answer took 59 and 71 s on one Pi, 59 and 97 s when the main agent delegated and waited, and **2 to 10 s with the new background hand-off**. The large job itself is not faster that way: 71 to 643 s on the older, undervolted and throttled Pi 2. Say “Lass pipix2 das im Hintergrund erledigen: …” or use `/hintergrund …`.

**One Pi vs two** (same topics, two runs each, swarm only): 40 package versions 128 s vs 93 s, 40 licences 71 s vs 49 s, 40 cities 62 s vs 39 s, 10 packages 32 s vs 26 s. Token use and quality are the same; the second Pi only adds speed (1.3x to 1.6x) and a fallback: with its service stopped mid-run, the main Pi finished all 40 in 131 s.

**Clean runs (new topics, after all fixes):** two sets of 40 Python packages, **40 of 40 versions correct each** (checked against PyPI), 48 s and 87 s. German cities 84 s (7 of 40 without a result), Austrian and Swiss cities 207 s (2 without), 40 software licences 75 s (9 without). For cities and licences only the presence of a result was counted, not its correctness.

Measured on 12 December 2026. A Raspberry Pi 3B+ (1 GB) and a Raspberry Pi 2 B (1 GB), linked by a network cable. Each Pi runs up to 20 subagents, each as its own process. The language model does **not** run on the Pis; it runs in the cloud (Ollama Cloud, paid Pro plan, `glm-5.3-flash`).

Single runs, not averages. The main agent remembers earlier runs, which helped the last PyPI run phrase its tasks correctly. "Sourced" means the main agent cited a source; sources can be wrong.

**Current version of 40 Python packages**

| State | Time | Sourced | Subagent tokens | Main agent tokens |
|---|---|---|---|---|
| Start | 174 s | 2 of 40 | 122,380 | 51,891 |
| No extended thinking in subagents, PyPI JSON API | 87 s | 18 of 40 | 9,430 | 52,113 |
| Larger download limit, Wikidata | 123 s | 20 of 40 | 26,247 | 123,624 |
| Addresses without `https://` recognised | **60 s** | **40 of 40** | 21,363 | 63,368 |

**Founding year and population of 40 German cities:** topics without any result went from 19 to 1 by searching Wikipedia for the name only, reading the whole article as plain text and adding Wikidata. It costs more tokens (90,773 to 163,088 for the subagents) because there is now material to read.

**What helped:** short search terms (40 of 40 hits instead of 22 of 40), official addresses in the task, turning off extended thinking for subagents (7 times fewer output tokens on four identical tasks).

**Limit per Pi:** 20 subagents is the sweet spot (about 9 MB of RAM each, at most 54 °C). With 30 the CPU backs up and the 3B+ starts swapping.

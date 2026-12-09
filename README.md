# PIpix Landingpage

Statische Seite, kein Backend. Öffnen (wegen ES-Modulen und Modell nicht per Doppelklick):

    cd landingpage && python3 -m http.server 8000   # dann http://localhost:8000

- `index.html`, `style.css`, `main.js` – Seite, three.js-Szene, Maus-/Scroll-Reaktion
- `assets/pipix.glb` – unveränderte Kopie des Meshy-Modells (Färbung/Augen nur per Shader in `main.js`)
- `vendor/` – three.js 0.170 lokal (kein CDN)
- `?ruhig` erzwingt den Ruhemodus (wie prefers-reduced-motion), `?at=N` springt zu Abschnitt N
- `screenshots/` – Vorschaubilder
- `install.md` – Installationsanleitung für KI-Agenten (die Seite verlinkt sie; der Kopier-Satz im Hero zeigt darauf)
- `assets/display.mp4`, `assets/terminal.mp4` – Videos (IP/Rechnername darin sind überdeckt)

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

## Veröffentlichen (Cloudflare Pages)
Die Seite liegt im Cloudflare-Pages-Projekt `pipix-agent` (Domain `pipix-agent.d4sn3st.dev`). Wrangler muss einmal angemeldet sein (`npx wrangler login`).
Nur die Seitendateien in einen leeren Ordner kopieren (ohne `screenshots/`, `README.md`) und von dort hochladen:

    S=$(mktemp -d) && cp -R index.html main.js bau.js i18n.js style.css assets vendor install.md "$S" && cd "$S"
    npx wrangler@latest pages deploy . --project-name pipix-agent --branch main --commit-dirty=true

Nicht `wrangler deploy` verwenden: das schreibt in den gleichnamigen Worker, nicht in die Pages-Seite.

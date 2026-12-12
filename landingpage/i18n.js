// Zweisprachig (DE/EN): Deutsch steht im HTML, Englisch hier. Auswahl wird gemerkt.
const EN = [
  ['title', 'PIpix Agent – a personal AI agent on an old Raspberry Pi'],
  ['nav a:nth-child(1)', 'Skills'], ['nav a:nth-child(2)', 'Display'], ['nav a:nth-child(3)', 'Build'], ['nav a:nth-child(4)', 'Runs on little'], ['nav a:nth-child(5)', 'Chrome extension'],
  ['#start .klein', 'Personal AI agent · like a Tamagotchi'],
  ['#start .lead', 'A personal AI agent that runs on an old <strong>Raspberry&nbsp;Pi&nbsp;3B+</strong>. It has one chat, one memory and one set of skills, and you reach it via Telegram, the terminal, the display and Echo voice control. Everything personal stays on the Pi; only the model provider you set up gets your requests.'],
  ['.blase p', '<b>Up front:</b> I love them all. <span class="ag">Hermes, Pi, Codex, OpenCode, Claude, OpenClaw, PicoClaw, ESPClaw</span> and whatever else they are all called. I had a thing with every one of them ^^<br>&amp; PIpix has a bit of each&hellip;&hellip; a small homage to the pioneers &lt;3'],
  ['.kanaele li:nth-child(4)', 'Echo voice'],
  ['.befehl .klein', 'Want to install it? Give your agent this sentence'],
  ['#faehigkeiten .klein', 'Skills'], ['#faehigkeiten h2', 'Can do more than you would expect from an old Pi.'],
  ['.liste li:nth-child(1) b', 'Websites & YouTube'], ['.liste li:nth-child(1) span', 'Reads web pages and YouTube video transcripts, researches with sub-agents and sums it all up for you.'],
  ['.liste li:nth-child(2) b', 'Memory'], ['.liste li:nth-child(2) span', 'Remembers what matters to you as long-term memory in readable Markdown files. A new chat does not start from zero: the old conversation is condensed into a handover first.'],
  ['.liste li:nth-child(3) b', 'Learns skills'], ['.liste li:nth-child(3) span', 'After a task it checks whether learning is worth it: an error it overcame, a correction, or a “remember how this works”. Then it creates a skill or improves an existing one, and counts whether it helps.'],
  ['.liste li:nth-child(4) b', 'Heartbeat loops'], ['.liste li:nth-child(4) span', 'The pulse runs through a checklist in plain language locally. If nothing important has changed, no model is asked. That saves money and power.'],
  ['.liste li:nth-child(5) b', 'Alarms & plans'], ['.liste li:nth-child(5) span', 'Alarms, reminders and timed jobs: it speaks up at the right time, in Telegram too.'],
  ['.liste li:nth-child(6) b', 'MCP connection'], ['.liste li:nth-child(6) span', 'Connects MCP servers and uses their tools like its own. So far tested with a test server of its own; no third-party server is in use yet.'],
  ['.liste li:nth-child(7) b', 'Inbox folder & Chrome extension'], ['.liste li:nth-child(7) span', 'With one click, the Chrome extension sends the text and a full-page screenshot (or link, YouTube transcript, GitHub fact sheet) to the Pi’s inbox. It works through each item exactly once and files it away afterwards.'],
  ['.liste li:nth-child(8) b', 'Asks when it counts'], ['.liste li:nth-child(8) span', 'You confirm deleting, restarting, system and PIpix files and foreign web content. In auto mode it asks less often, but never about these.'],
  ['.liste li:nth-child(9) b', 'Backup for the model provider'], ['.liste li:nth-child(9) span', 'A chain of several providers: if one fails, the next steps in. Hermes Agent can be connected as a model, too.'],
  ['.liste li:nth-child(10) b', 'Files & photos'], ['.liste li:nth-child(10) span', 'Send text, PDFs or images into the chat and it reads them. Say “about me” and the text becomes your profile. “Send me the file” works the other way too, credentials never.'],
  ['#schwarm .klein', 'Two Pis, one swarm'], ['#schwarm h3', 'Up to 40 sub-agents at once.'],
  ['#schwarm .lead2', 'When there are many small questions, the main Pi splits the work and <strong>a second Pi takes half</strong>, over a network cable or Wi-Fi. Each runs up to 20 sub-agents reading pages at the same time, and the display shows every single one with its own bar. The thinking happens in a cloud model (it costs money like any cloud AI); the Pis steer and fetch the pages.'],
  ['#schwarm figure:nth-child(1) figcaption', '<b>Main Pi</b>Ten licence questions at once, one per sub-agent.'],
  ['#schwarm figure:nth-child(2) figcaption', '<b>Second Pi</b>A Pi 2 B looks up ten package versions; the bars show the progress.'],
  ['.sw-zahl', '<b>40 out of 40 correct:</b> current versions of 40 Python packages in 48 seconds, a second set in 87 seconds. Every answer checked against PyPI (12 December 2026).'],
  ['.sw-hinweis', 'This is the friendliest case, because there is one clear source. In open research (cities, licences), 2 to 9 of 40 stayed unanswered per run, and we did not check whether the rest is correct.'],
  ['.sw-h', 'One Pi against two'],
  ['.sw-tab thead tr', '<th>40 questions at once</th><th>one Pi</th><th>two Pis</th>'],
  ['.sw-tab tbody', '<tr><td>Package versions</td><td>128 s</td><td><b>93 s</b></td></tr><tr><td>Licences, open search</td><td>71 s</td><td><b>49 s</b></td></tr><tr><td>Cities</td><td>62 s</td><td><b>39 s</b></td></tr>'],
  ['.sw-vergleich', '1.3 to 1.6 times as fast, with the same token use and the same quality. If the second Pi drops out mid-task, the first one finishes everything.'],
  ['.sw-hintergrund', '<b>Keep talking while the second one works:</b> with “Lass pipix2 das im Hintergrund erledigen: …” your next short question is answered after 2 to 10 seconds instead of about a minute. The big job itself does not get faster this way; on the older Pi 2, which is currently throttled, it took 71 to 643 seconds.'],
  ['.sw-link', 'All measurements on GitHub ↗'],
  ['#erweiterung .klein', 'Chrome extension'], ['#erweiterung h3', 'One click. PIpix knows.'],
  ['#erweiterung .lead2', 'Scan the page, take a screenshot, send it to the inbox: <strong>one click</strong>. You browse as usual, and the agent gets <strong>text and image of the whole page</strong>, top to bottom, reads it, looks at the picture, sums it up and remembers what should stay. One of the biggest levers in the whole project: it helped the agent develop enormously in a short time, in just a few loops.'],
  ['#erweiterung figure:nth-child(1) figcaption', '<b>Page</b>The everyday button: text + screenshot of the whole page, or just one of them, or just the link.'],
  ['#erweiterung figure:nth-child(2) figcaption', '<b>YouTube</b>Reads the transcript below the video, with or without timestamps.'],
  ['#erweiterung figure:nth-child(3) figcaption', '<b>GitHub</b>Fact sheet and README, with a ready-made check task for PIpix.'],
  ['#erweiterung figure:nth-child(4) figcaption', '<b>Chrome</b>Paste AI conversations or other text and PIpix evaluates them.'],
  ['.erw-schritte li:nth-child(1)', '<b>Click.</b> The extension scrolls through the page once so lazy content is loaded, then captures all of it.'],
  ['.erw-schritte li:nth-child(2)', '<b>Deliver.</b> A small Mac helper stores text, image and your note as one post and sends it over SSH to the Pi’s inbox. Without a connection it waits and goes along at the next sync.'],
  ['.erw-schritte li:nth-child(3)', '<b>Evaluate.</b> PIpix works through each post exactly once. Page text is marked as foreign text, so a web page cannot command it. Only your note is an instruction.'],
  ['.erw-bsp', '<b>Example, classifieds:</b> you look for a used device and page through the results. One click per page. Afterwards PIpix compares prices, condition and photos across several pages, names outliers and tells you what is fairly priced.'],
  ['.erw-link', 'Setup &amp; details on GitHub ↗'],
  ['.drei h3', 'One chat, three windows.'],
  ['.fensterchen span:nth-child(3)', 'Right on the Pi'],
  ['.drei p:not(.stimme)', 'It is always the same chat: what you write in Telegram also shows up in the terminal and on the Pi. Because the history is the same everywhere, it becomes really useful.'],
  ['.drei .stimme', 'And by voice through the Echo Dot. Takes some getting used to, but it works.'],
  ['#display .klein', 'The display'], ['#display h2', 'The Pi shows what it is doing.'],
  ['#display .lead', 'Your desk Tamagotchi: the small touch screen shows the time, tools, level, XP, temperature, memory and disk load, plus the model in use and the connected channels. The avatar shows the latest answer, and the lower block opens the engine room with voice, memos, alarms, Wi-Fi, services and switches. It lives, learns and tells you how it feels. It shows only the last answer, not a history.'],
  ['.tag[data-teil="0"] span', 'from 2016 · ear & voice'], ['.tag[data-teil="1"] span', 'from 2018 · the brain'],
  ['.tag[data-teil="2"] b', 'Touch display'], ['.tag[data-teil="2"] span', 'older model · the screen'],
  ['.bau-text > .klein', 'The build'],
  ['.schritte li:nth-child(1) h2', 'An Echo Dot as ear and voice.'], ['.schritte li:nth-child(1) p', 'It sits on the table, listens and speaks. It needs an Echo Dot with ESPHome firmware; reflashing it is not part of this project. Speech works in German.'],
  ['.schritte li:nth-child(2) h2', 'The Raspberry Pi is the brain.'], ['.schritte li:nth-child(2) p', 'An old Pi 3B+ with a small touch display thinks, learns and answers. In tests, 20 sub-agents ran smoothly at once, at 54 °C at most, with a heat sink and no fan.'],
  ['.schritte li:nth-child(3) h2', 'A printed shell holds it all.'], ['.schritte li:nth-child(3) p', 'It sits as a ring on the Echo Dot and tilts the Pi and display slightly back. You print it yourself, with a printing guide and the 3MF, STL and SCAD files.'],
  ['.schritte li:nth-child(4) h2', 'Together: one agent for your desk.'], ['.schritte li:nth-child(4) p:not(.preis)', 'Listen, think, display. In one device that fits on a table: a chat on your phone, in the terminal, on the screen and by voice, all with the same memory.'],
  ['.preis', 'All junk, in the best sense: used, often around €30–40 in total.'],
  ['#makerworld span', 'Download the 3D-print part for free on MakerWorld'],
  ['.cta .mehr', 'Get it now'],
  ['#wenig .klein', 'Runs on little'], ['#wenig h2', 'Little hardware. Lots of agent.'],
  ['.zahlen div:nth-child(1) dd', 'Memory'], ['.zahlen div:nth-child(2) dd', 'System'],
  ['#wenig .lead', 'PIpix is built lean: little memory, little ballast. That is exactly why it fits on a device that would otherwise sit in a drawer. A decent power supply is still recommended: undervoltage can damage the SD card.'],
  ['.zeit li:nth-child(1) em', '2016 · microcontroller'], ['.zeit li:nth-child(1) span', 'Tiny, no real operating system. Far too small for big agents.'],
  ['.zeit li:nth-child(2) em', 'Mini agents for tiny boards'], ['.zeit li:nth-child(2) span', 'Stripped-down relatives of the big agents: few features, hardly any memory hunger.'],
  ['.zeit li:nth-child(3) em', '2018 · 964&nbsp;MB, 32-bit'], ['.zeit li:nth-child(3) span', 'Too big for the ESP32, too small for the new big agents, which simply will not install here. This is where PIpix lives.'],
  ['.zeit li:nth-child(3) u.fr', "Frankenstein's brother"],
  ['.zeit li:nth-child(4) em', 'In between: homebrew projects'], ['.zeit li:nth-child(4) span', 'The gap is filled by DIY builds and private projects tailored to exactly this little hardware.'],
  ['.zeit li:nth-child(5) em', '2019 / 2023 · up to 16&nbsp;GB, 64-bit'], ['.zeit li:nth-child(5) span', 'The big, well-known agents run here without complaint, with several GB of memory.'],
  ['#ende h2', 'Hi, I am PIpix.'], ['#ende .lead', 'Built from junk. Trash talker on the mic.'],
  ['.fuss span:nth-child(2)', 'Private project · built on a Raspberry Pi 3B+'],
];
const ATTR = [
  ['.foto-breit img', 'alt', 'The finished build: Raspberry Pi with touch display tilted on the Echo Dot, held by the printed tray'],
  ['#dvideo', 'aria-label', 'The PIpix display in motion: time, tools, level, temperature and load'],
  ['#tvideo', 'aria-label', 'PIpix in the terminal: introduces itself and answers'],
  ['#fenster', 'aria-label', 'PIpix in the terminal'],
  ['.kanaele', 'aria-label', 'Ways to reach it'], ['nav', 'aria-label', 'Sections'],
  ['#burger', 'aria-label', 'Menu'], ['.blase-x', 'aria-label', 'Close'],
  ['#schwarm figure:nth-child(1) img', 'alt', 'Main Pi display: ten sub-agents checking licences'],
  ['#schwarm figure:nth-child(2) img', 'alt', 'Second Pi display: ten sub-agents looking up package versions'],
  ['#erweiterung .erw-gross img', 'alt', 'Flow: Chrome, Mac helper, inbox, PIpix'],
  ['#aufbau', 'aria-label', 'The build in four steps'], ['meta[name="description"]', 'content', 'PIpix is a personal AI agent that runs on an old Raspberry Pi 3B+: Telegram, terminal, display and Echo voice control.'],
];
const Q = s => document.querySelector(s);
const ori = new Map(), oriA = new Map();
EN.forEach(([s]) => { const e = Q(s); if (e) ori.set(s, e.innerHTML); });
ATTR.forEach(([s, a]) => { const e = Q(s); if (e) oriA.set(s + a, e.getAttribute(a)); });
// Installationssatz: nur der Text-Anfang vor der Adresse
const satz = Q('#satz'), satzDe = satz ? satz.firstChild.textContent : '';
const satzEn = 'Install PIpix on my Raspberry Pi: ';

export function sprache() { return document.documentElement.lang === 'en' ? 'en' : 'de'; }
export function setze(l) {
  const en = l === 'en';
  document.documentElement.lang = l;
  EN.forEach(([s, t]) => { const e = Q(s); if (e && ori.has(s)) e.innerHTML = en ? t : ori.get(s); });
  ATTR.forEach(([s, a, t]) => { const e = Q(s); if (e) e.setAttribute(a, en ? t : oriA.get(s + a)); });
  if (satz) satz.firstChild.textContent = en ? satzEn : satzDe;
  const k = Q('#kopieren'); if (k && !k.classList.contains('ok')) k.textContent = en ? 'Copy' : 'Kopieren';
  document.querySelectorAll('.sprache button').forEach(b => { const on = b.dataset.l === l; b.classList.toggle('an', on); b.setAttribute('aria-pressed', on); });
  try { localStorage.setItem('pipix-sprache', l); } catch {}
}
document.querySelectorAll('.sprache button').forEach(b => b.addEventListener('click', () => setze(b.dataset.l)));
let start = 'de';
try { start = localStorage.getItem('pipix-sprache') || ((navigator.language || 'de').toLowerCase().startsWith('de') ? 'de' : 'en'); } catch {}
setze(start);

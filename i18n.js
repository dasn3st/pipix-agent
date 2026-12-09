// Zweisprachig (DE/EN): Deutsch steht im HTML, Englisch hier. Auswahl wird gemerkt.
const EN = [
  ['title', 'PIpix Agent – a personal AI agent on an old Raspberry Pi'],
  ['nav a:nth-child(1)', 'Skills'], ['nav a:nth-child(2)', 'Display'], ['nav a:nth-child(3)', 'Build'], ['nav a:nth-child(4)', 'Runs on little'],
  ['#start .klein', 'Personal AI agent · like a Tamagotchi'],
  ['#start .lead', 'A personal AI agent that runs on an old <strong>Raspberry&nbsp;Pi&nbsp;3B+</strong>. Reach it via Telegram, the terminal, the display and Echo voice control.'],
  ['.blase p', '<b>Up front:</b> I love them all. <span class="ag">Hermes, Pi, Codex, OpenCode, Claude, OpenClaw, PicoClaw, ESPClaw</span> and whatever else they are all called. I had a thing with every one of them ^^<br>&amp; PIpix has a bit of each&hellip;&hellip; a small homage to the pioneers &lt;3'],
  ['.kanaele li:nth-child(4)', 'Echo voice'],
  ['.befehl .klein', 'Want to install it? Give your agent this sentence'],
  ['#faehigkeiten .klein', 'Skills'], ['#faehigkeiten h2', 'Can do more than you would expect from an old Pi.'],
  ['.liste li:nth-child(1) b', 'Websites & YouTube'], ['.liste li:nth-child(1) span', 'Reads pages and videos and sums them up for you.'],
  ['.liste li:nth-child(2) b', 'Memory'], ['.liste li:nth-child(2) span', 'Remembers what matters to you and still knows it next time.'],
  ['.liste li:nth-child(3) b', 'Learns skills'], ['.liste li:nth-child(3) span', 'Teaches itself new abilities and keeps them.'],
  ['.liste li:nth-child(4) b', 'Heartbeat loops'], ['.liste li:nth-child(4) span', 'Beats on its own at regular intervals, checks for anything new and keeps working without a nudge.'],
  ['.liste li:nth-child(5) b', 'Alarms & plans'], ['.liste li:nth-child(5) span', 'Reminds you in time and keeps your plans in view.'],
  ['.liste li:nth-child(6) b', 'MCP connection'], ['.liste li:nth-child(6) span', 'Talks to other tools and services via MCP and uses them like its own tools.'],
  ['.liste li:nth-child(7) b', 'Inbox folder & Chrome extension'], ['.liste li:nth-child(7) span', 'Send it a page, a screenshot or a link, and it works through each item exactly once.'],
  ['.drei h3', 'One chat, three windows.'],
  ['.fensterchen span:nth-child(3)', 'Right on the Pi'],
  ['.drei p:not(.stimme)', 'It is always the same chat: what you write in Telegram also shows up in the terminal and on the Pi. Because the history is the same everywhere, it becomes really useful.'],
  ['.drei .stimme', 'And by voice through the Echo Dot. Takes some getting used to, but it works.'],
  ['#display .klein', 'The display'], ['#display h2', 'The Pi shows what it is doing.'],
  ['#display .lead', 'Your desk Tamagotchi: the small screen shows the time, tools, level, temperature and load. It lives, learns and tells you how it feels.'],
  ['.tag[data-teil="0"] span', 'from 2016 · ear & voice'], ['.tag[data-teil="1"] span', 'from 2018 · the brain'],
  ['.tag[data-teil="2"] b', 'Touch display'], ['.tag[data-teil="2"] span', 'older model · the screen'],
  ['.bau-text > .klein', 'The build'],
  ['.schritte li:nth-child(1) h2', 'An Echo Dot as ear and voice.'], ['.schritte li:nth-child(1) p', 'It sits on the table, listens and speaks.'],
  ['.schritte li:nth-child(2) h2', 'The Raspberry Pi is the brain.'], ['.schritte li:nth-child(2) p', 'An old Pi 3B+ with a small display thinks, learns and answers.'],
  ['.schritte li:nth-child(3) h2', 'A printed shell holds it all.'], ['.schritte li:nth-child(3) p', 'It sits as a ring on the Echo Dot and tilts the Pi and display slightly back.'],
  ['.schritte li:nth-child(4) h2', 'Together: one agent for your desk.'], ['.schritte li:nth-child(4) p:not(.preis)', 'Listen, think, display. In one device that fits on a table.'],
  ['.preis', 'All junk, in the best sense: used, often around €30–40 in total.'],
  ['#makerworld span', 'Download the 3D-print part for free on MakerWorld'],
  ['.cta .mehr', 'Get it now'],
  ['#wenig .klein', 'Runs on little'], ['#wenig h2', 'Little hardware. Lots of agent.'],
  ['.zahlen div:nth-child(1) dd', 'Memory'], ['.zahlen div:nth-child(2) dd', 'System'],
  ['#wenig .lead', 'PIpix is built lean: little memory, little ballast. That is exactly why it fits on a device that would otherwise sit in a drawer.'],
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
  ['#dvideo', 'aria-label', 'The PIpix display in motion: time, tools, level, temperature and load'],
  ['#tvideo', 'aria-label', 'PIpix in the terminal: introduces itself and answers'],
  ['#fenster', 'aria-label', 'PIpix in the terminal'],
  ['.kanaele', 'aria-label', 'Ways to reach it'], ['nav', 'aria-label', 'Sections'],
  ['#burger', 'aria-label', 'Menu'], ['.blase-x', 'aria-label', 'Close'],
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

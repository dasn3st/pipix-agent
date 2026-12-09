// Zweisprachig (DE/EN): Deutsch steht im HTML, Englisch hier. Auswahl wird gemerkt.
const EN = [
  ['title', 'PIpix Agent – a personal AI agent on an old Raspberry Pi'],
  ['nav a:nth-child(1)', 'Skills'], ['nav a:nth-child(2)', 'Display'], ['nav a:nth-child(3)', 'Build'], ['nav a:nth-child(4)', 'Runs on little'],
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
  ['.liste li:nth-child(7) b', 'Inbox folder & Chrome extension'], ['.liste li:nth-child(7) span', 'The Chrome extension sends a page, screenshot, link or YouTube transcript to the Pi’s inbox. It works through each item exactly once and files it away afterwards.'],
  ['.liste li:nth-child(8) b', 'Asks when it counts'], ['.liste li:nth-child(8) span', 'You confirm deleting, restarting, system and PIpix files and foreign web content. In auto mode it asks less often, but never about these.'],
  ['.liste li:nth-child(9) b', 'Backup for the model provider'], ['.liste li:nth-child(9) span', 'A chain of several providers: if one fails, the next steps in. Hermes Agent can be connected as a model, too.'],
  ['.liste li:nth-child(10) b', 'Files & photos'], ['.liste li:nth-child(10) span', 'Send text, PDFs or images into the chat and it reads them. Say “about me” and the text becomes your profile. “Send me the file” works the other way too, credentials never.'],
  ['.start-hilfe h3:nth-of-type(1)', 'Let’s go: what you need.'],
  ['.braucht li:nth-child(1)', '<b>Raspberry Pi</b> The 3B+ is the tested one. Older and newer ones should work.'],
  ['.braucht li:nth-child(2)', '<b>microSD card</b> Preferably 16&nbsp;GB or more, plus a card reader for your computer.'],
  ['.braucht li:nth-child(3)', '<b>Power supply</b> A decent one. Weak ones make the Pi throttle and can damage the card.'],
  ['.braucht li:nth-child(4)', '<b>Wi-Fi or cable</b> The Pi needs internet.'],
  ['.braucht li:nth-child(5)', '<b>Telegram bot</b> You get a token for free from @BotFather.'],
  ['.braucht li:nth-child(6)', '<b>Model key</b> For a language model, tested with Ollama Cloud. You add other providers later.'],
  ['.braucht li:nth-child(7)', '<b>Optional</b> Echo Dot with ESPHome, touch display, printed shell, Deepgram for better speech.'],
  ['.start-hilfe h3:nth-of-type(2)', 'The way: flash the SD card.'],
  ['.weg li:nth-child(1)', '<b>Get the operating system.</b> Tested is Kali Linux for the Raspberry Pi (kali.org/get-kali, “ARM” section). Raspberry Pi OS (raspberrypi.com/software) and Armbian should work but are untested.'],
  ['.weg li:nth-child(2)', '<b>Download the flashing tool.</b> “Raspberry Pi Imager” is free for Mac, Windows and Linux at raspberrypi.com/software.'],
  ['.weg li:nth-child(3)', '<b>Insert the card and start Imager.</b> Pick the Pi model, then the operating system. You choose a downloaded Kali image via “Custom image”.'],
  ['.weg li:nth-child(4)', '<b>Choose the storage card.</b> Check carefully that it is the right one: writing erases everything on it.'],
  ['.weg li:nth-child(5)', '<b>Set the options,</b> if Imager offers them: host name, user with password, Wi-Fi and SSH on. That saves typing later.'],
  ['.weg li:nth-child(6)', '<b>Let it write.</b> It takes a few minutes. Then eject the card safely.'],
  ['.weg li:nth-child(7)', '<b>Card into the Pi, plug in power.</b> Be patient on the first boot. Then log in via SSH.'],
  ['.weg li:nth-child(8)', '<b>Install PIpix.</b> Give your agent the sentence from the top of the page or run <code>sh install.sh</code> on the Pi. At the end an address appears where you enter the Telegram token and keys.'],
  ['.wichtig', 'The most important part: the display.'],
  ['.di-intro', 'This is where most people fail. Setting up the Pi is quick, but a small SPI display that is upright, sharp and has working touch needs five things that fit together.'],
  ['.di-hw', '<b>The display:</b> 3.5 inch, SPI (no HDMI), 320 × 480 pixels upright. Display chip ILI9486, touch chip ADS7846 (resistive: press with a finger or stylus, do not swipe). It runs with the overlay <code>tft35a</code>. Other 3.5 inch clones may need a different overlay.'],
  ['.bausteine li:nth-child(1)', '<b>Turn on SPI.</b> In <code>config.txt</code> the line <code>dtparam=spi=on</code>.'],
  ['.bausteine li:nth-child(2)', '<b>Load the driver for image and touch.</b> In <code>config.txt</code> the line <code>dtoverlay=tft35a:rotate=0</code>. <code>rotate=0</code> is upright, which is how PIpix draws the display.'],
  ['.bausteine li:nth-child(3)', '<b>Make X draw on the SPI display.</b> Driver <code>fbdev</code> on <code>/dev/fb0</code>, because the HDMI driver does not know this display.'],
  ['.bausteine li:nth-child(4)', '<b>Fit the touch.</b> A <code>CalibrationMatrix</code> in the X configuration. It comes from the calibration.'],
  ['.bausteine li:nth-child(5)', '<b>Log in without a keyboard.</b> Automatic login to the desktop, so the Pi shows the display straight after power on.'],
  ['.di-skript', 'All five are set by a script, you do not have to enter them by hand:'],
  ['.di-nach', 'The script can be repeated as often as you like; an existing calibration stays. During calibration you press exactly the centre of the four crosses and then OK. With <code>--pruefen</code> you see in one place whether image driver, touch, X and the display work.'],
  ['.start-hilfe h4', 'If something does not work'],
  ['.probleme li:nth-child(1)', '<b>White screen.</b> Check with <code>dmesg | grep -iE "ili9486|ads7846"</code>. No match: check <code>config.txt</code> and reboot. Match with an error: check the cable and the plug-on board.'],
  ['.probleme li:nth-child(2)', '<b>Image sideways or mirrored.</b> Change <code>rotate=</code> (0, 90, 180, 270), reboot, recalibrate the touch.'],
  ['.probleme li:nth-child(3)', '<b>Touch misses.</b> Run <code>kalibrieren.py</code> again and press the centre of the crosses more precisely.'],
  ['.probleme li:nth-child(4)', '<b>Touch completely dead.</b> If <code>grep ADS7846 /proc/bus/input/devices</code> finds nothing, the SPI connection is wrong.'],
  ['.probleme li:nth-child(5)', '<b>X shows an HDMI image.</b> Move aside a file with <code>PrimaryGPU</code> in <code>/etc/X11/xorg.conf.d/</code>.'],
  ['.probleme li:nth-child(6)', '<b>No desktop after reboot.</b> Look at <code>systemctl status lightdm</code>.'],
  ['.start-hilfe .ehrlich', 'Honestly: the script was tested in a dry run and compared with the running reference Pi, but not yet on a fresh SD card. That is the real test.'],
  ['.startbild figcaption', 'This is what PIpix looks like in the terminal, right after starting.'],
  ['.bedienung h3', 'How you use it.'],
  ['.bedienung dl > div:nth-child(1) dt', 'Telegram'], ['.bedienung dl > div:nth-child(1) dd', 'Just write or send a voice message. <code>/status</code>, <code>/puls</code>, <code>/skills</code> and <code>/foto</code> (screenshot of the display) tell you what is going on, <code>/stopp</code> cancels.'],
  ['.bedienung dl > div:nth-child(2) dt', 'Terminal'], ['.bedienung dl > div:nth-child(2) dd', 'Log in via SSH and type <code>pipix</code>. A <code>/</code> opens the menu of commands and skills. <code>Shift+Tab</code> switches between normal, auto and plan mode.'],
  ['.bedienung dl > div:nth-child(3) dt', 'Display & Echo'], ['.bedienung dl > div:nth-child(3) dd', 'On the display you tap the avatar and the engine room; with the Echo Dot you just talk to it. Everything ends up in the same chat.'],
  ['.stand h3', 'Honestly: where it stands.'],
  ['.stand dl > div:nth-child(1) dt', 'Works'], ['.stand dl > div:nth-child(1) dd', 'Telegram, terminal, display and Echo Dot with a shared conversation, provider chain, learning loop, pulse and its own MCP client.'],
  ['.stand dl > div:nth-child(2) dt', 'Not tested enough yet'], ['.stand dl > div:nth-child(2) dd', 'Installing on a fresh SD card, auto mode in Telegram with real commands, and voice messages after the latest fix.'],
  ['.stand dl > div:nth-child(3) dt', 'Known limits'], ['.stand dl > div:nth-child(3) dd', 'Speech in German only, the display shows only the last answer, you calibrate the touch at the device, and now and then the screen turns white (suspect: weak power supply).'],
  ['.daten h3', 'Your data stays with you.'],
  ['.daten p', 'Keys, conversation, memory, skills and settings live on your Pi, not in the program folder. Only the model provider, Telegram and optionally speech recognition receive requests, and with them parts of the conversation.'],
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
  ['.schritte li:nth-child(2) h2', 'The Raspberry Pi is the brain.'], ['.schritte li:nth-child(2) p', 'An old Pi 3B+ with a small touch display thinks, learns and answers. In tests, 10 to 11 sub-agents ran smoothly at once at around 52 °C with a heat sink and no fan.'],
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
  ['.startbild img', 'alt', 'The PIpix start screen in the terminal: Telegram connected, 22 skills, 37 tools, Pi 3 B Plus'],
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

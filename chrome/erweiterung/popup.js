const boardWahl = document.getElementById('board');
if (localStorage.getItem('board') !== null) boardWahl.value = localStorage.getItem('board');
boardWahl.onchange = () => localStorage.setItem('board', boardWahl.value);
const schicke = post => chrome.runtime.sendNativeMessage('de.pipix.post', { ...post, board: boardWahl.value });

// PIpix Post: schickt die aktuelle Seite an den Mac-Helfer, der sie in den Postkasten legt.
// Es wird nur auf Knopfdruck etwas gelesen (activeTab).
const stand = document.getElementById('stand');
const knoepfe = [...document.querySelectorAll('#seite-reiter button')];

const aktiverTab = async () => (await chrome.tabs.query({ active: true, currentWindow: true }))[0];
aktiverTab().then(t => { document.getElementById('seite').textContent = t.title || t.url; });

// Ganze Seite als Bild: erst durchscrollen (laedt Nachlade-Bilder/Listen), dann in einem Rutsch ueber das DevTools-Protokoll.
const MAX_HOEHE = 16000; // darueber scheitert Chrome beim Rendern

async function seiteDurchscrollen(tabId) {
  await chrome.scripting.executeScript({
    target: { tabId },
    func: async () => {
      const warte = ms => new Promise(r => setTimeout(r, ms));
      const oben = window.scrollY;
      for (let i = 0, y = 0; i < 40; i++) {
        y += Math.max(400, innerHeight * 0.8);
        window.scrollTo(0, y);
        await warte(120);
        if (y >= document.documentElement.scrollHeight) break;
      }
      window.scrollTo(0, oben);
      await warte(150);
    },
  });
}

async function ganzeSeiteBild(tab) {
  await seiteDurchscrollen(tab.id).catch(() => {});
  const ziel = { tabId: tab.id };
  try {
    await chrome.debugger.attach(ziel, '1.3');
  } catch (e) {
    // DevTools offen o. ae.: wenigstens den sichtbaren Teil schicken
    const v = await chrome.tabs.captureVisibleTab(tab.windowId, { format: 'png' });
    return { bild: v.split(',')[1], format: 'png', hinweis: ' (nur sichtbarer Teil: ' + e.message + ')' };
  }
  try {
    await chrome.debugger.sendCommand(ziel, 'Page.enable');
    const m = await chrome.debugger.sendCommand(ziel, 'Page.getLayoutMetrics');
    const c = m.cssContentSize || m.contentSize;
    const hoehe = Math.min(Math.ceil(c.height), MAX_HOEHE);
    const r = await chrome.debugger.sendCommand(ziel, 'Page.captureScreenshot', {
      format: 'jpeg', quality: 85, captureBeyondViewport: true, fromSurface: true,
      clip: { x: 0, y: 0, width: Math.ceil(c.width), height: hoehe, scale: 1 },
    });
    return { bild: r.data, format: 'jpeg', hinweis: c.height > MAX_HOEHE ? ' (Seite gekürzt auf ' + MAX_HOEHE + ' px)' : '' };
  } finally {
    await chrome.debugger.detach(ziel).catch(() => {});
  }
}

async function seitenText(tab, nurMarkiertes) {
  const [r] = await chrome.scripting.executeScript({
    target: { tabId: tab.id },
    args: [nurMarkiertes],
    func: m => ((m && String(window.getSelection()).trim()) || document.body.innerText).slice(0, 200000),
  });
  return r.result;
}

let hinweis = '';
async function sammeln(art) {
  const tab = await aktiverTab();
  const post = { art, titel: tab.title || '', url: tab.url || '', notiz: document.getElementById('notiz').value.trim() };
  hinweis = '';
  if (art === 'bild' || art === 'beides') {
    stand.textContent = 'Fotografiere die ganze Seite …';
    const b = await ganzeSeiteBild(tab);
    post.bild = b.bild; post.format = b.format; hinweis = b.hinweis;
  }
  if (art === 'text' || art === 'beides') post.text = await seitenText(tab, art === 'text');
  return post;
}

knoepfe.forEach(k => k.addEventListener('click', async () => {
  knoepfe.forEach(b => (b.disabled = true));
  stand.textContent = 'Schicke …';
  try {
    const post = await sammeln(k.dataset.art);
    const a = await schicke(post);
    stand.textContent = (a.meldung || 'Keine Antwort.') + hinweis;
  } catch (e) {
    stand.textContent = /native messaging host/i.test(e.message)
      ? 'Mac-Helfer fehlt: einrichten-mac.sh ausführen.'
      : /Cannot access|chrome:\/\//i.test(e.message)
        ? 'Diese Seite erlaubt Chrome nicht zu lesen.'
        : 'Ging nicht: ' + e.message;
  }
  knoepfe.forEach(b => (b.disabled = false));
}));

// --- Reiter -----------------------------------------------------------------
const REITER = ['seite', 'yt', 'gh', 'ch'];
function reiter(name) {
  REITER.forEach(n => {
    document.getElementById(n === 'seite' ? 'seite-reiter' : n + '-reiter').hidden = n !== name;
    document.getElementById('r-' + n).classList.toggle('an', n === name);
  });
  stand.textContent = '';
}
REITER.forEach(n => document.getElementById('r-' + n).addEventListener('click', () => reiter(n)));
aktiverTab().then(t => {
  const u = t.url || '';
  if (/^https:\/\/(www\.|m\.)?youtube\.com\/(watch|shorts)/.test(u)) reiter('yt');
  else if (/^https:\/\/github\.com\/[^/]+\/[^/?#]+/.test(u)) reiter('gh');
});

async function transkriptHolen() {
  const tab = await aktiverTab();
  const [r] = await chrome.scripting.executeScript({
    target: { tabId: tab.id },
    func: transkriptAuslesen,
    args: [document.getElementById('yt-zeit').checked],
  });
  if (!r || !r.result) throw new Error('Keine Antwort von der Seite.');
  if (r.result.fehler) throw new Error(r.result.fehler);
  return r.result;
}

async function ytAktion(aktion) {
  const alle = [document.getElementById('yt-schicken'), document.getElementById('yt-kopieren')];
  alle.forEach(b => (b.disabled = true));
  stand.textContent = 'Lese das Transkript …';
  try {
    const t = await transkriptHolen();
    if (aktion === 'kopieren') {
      await navigator.clipboard.writeText('# ' + t.titel + '\n' + t.kanal + ' · ' + t.url + '\n\n' + t.text);
      stand.textContent = '✓ ' + t.segmente + ' Zeilen kopiert (' + Math.round(t.text.length / 1000) + ' k Zeichen).';
    } else {
      const a = await schicke({
        art: 'transkript', titel: t.titel, kanal: t.kanal, url: t.url, text: t.text,
        notiz: document.getElementById('yt-notiz').value.trim(),
      });
      stand.textContent = a.meldung || 'Keine Antwort.';
    }
  } catch (e) {
    stand.textContent = /native messaging host/i.test(e.message) ? 'Mac-Helfer fehlt: einrichten-mac.sh ausführen.' : e.message;
  }
  alle.forEach(b => (b.disabled = false));
}
document.getElementById('yt-schicken').addEventListener('click', () => ytAktion('schicken'));
document.getElementById('yt-kopieren').addEventListener('click', () => ytAktion('kopieren'));

// --- GitHub -------------------------------------------------------------------
async function repoHolen() {
  const tab = await aktiverTab();
  const [r] = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: githubAuslesen });
  if (!r || !r.result) throw new Error('Keine Antwort von der Seite.');
  if (r.result.fehler) throw new Error(r.result.fehler);
  return r.result;
}
function steckbrief(g) {
  const z = [['Projekt', g.besitzer + '/' + g.projekt], ['Link', g.url], ['Beschreibung', g.beschreibung], ['Sterne', g.sterne],
    ['Forks', g.forks], ['Commits', g.commits], ['Sprachen', g.sprachen], ['Themen', g.themen], ['Lizenz', g.lizenz],
    ['Letzter Release', g.release], ['Letzte Änderung', g.letzteAenderung]];
  return z.filter(([, v]) => v).map(([k, v]) => '- **' + k + ':** ' + v).join('\n');
}
async function ghAktion(aktion) {
  const knoepfe2 = [document.getElementById('gh-schicken'), document.getElementById('gh-kopieren')];
  knoepfe2.forEach(b => (b.disabled = true));
  stand.textContent = 'Lese das Repo …';
  try {
    const g = await repoHolen();
    if (aktion === 'kopieren') {
      await navigator.clipboard.writeText('# ' + g.besitzer + '/' + g.projekt + '\n\n' + steckbrief(g) + '\n\n## README\n' + g.readme);
      stand.textContent = '✓ Steckbrief und README kopiert.';
    } else {
      const a = await schicke({
        art: 'github', titel: g.besitzer + '/' + g.projekt, url: g.url, steckbrief: steckbrief(g), text: g.readme,
        notiz: document.getElementById('gh-notiz').value.trim(),
      });
      stand.textContent = a.meldung || 'Keine Antwort.';
    }
  } catch (e) {
    stand.textContent = /native messaging host/i.test(e.message) ? 'Mac-Helfer fehlt: einrichten-mac.sh ausführen.' : e.message;
  }
  knoepfe2.forEach(b => (b.disabled = false));
}
document.getElementById('gh-schicken').addEventListener('click', () => ghAktion('schicken'));
document.getElementById('gh-kopieren').addEventListener('click', () => ghAktion('kopieren'));

// --- Chrome (eingefuegte Gespraeche) -------------------------------------------
document.getElementById('ch-schicken').addEventListener('click', async () => {
  const text = document.getElementById('ch-text').value.trim();
  if (!text) { stand.textContent = 'Erst etwas einfügen.'; return; }
  const k = document.getElementById('ch-schicken');
  k.disabled = true; stand.textContent = 'Schicke …';
  try {
    const a = await schicke({
      art: 'gespraech', titel: text.split('\n')[0].slice(0, 70), url: '', text, notiz: document.getElementById('ch-notiz').value.trim(),
    });
    stand.textContent = a.meldung || 'Keine Antwort.';
    if (a.ok) document.getElementById('ch-text').value = '';
  } catch (e) {
    stand.textContent = /native messaging host/i.test(e.message) ? 'Mac-Helfer fehlt: einrichten-mac.sh ausführen.' : e.message;
  }
  k.disabled = false;
});

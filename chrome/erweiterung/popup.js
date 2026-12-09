// PIpix Post: schickt die aktuelle Seite an den Mac-Helfer, der sie in den Postkasten legt.
// Es wird nur auf Knopfdruck etwas gelesen (activeTab).
const stand = document.getElementById('stand');
const knoepfe = [...document.querySelectorAll('button:not(.reiter button)')];

const aktiverTab = async () => (await chrome.tabs.query({ active: true, currentWindow: true }))[0];
aktiverTab().then(t => { document.getElementById('seite').textContent = t.title || t.url; });

async function sammeln(art) {
  const tab = await aktiverTab();
  const post = { art, titel: tab.title || '', url: tab.url || '', notiz: document.getElementById('notiz').value.trim() };
  if (art === 'bild') {
    post.bild = (await chrome.tabs.captureVisibleTab(tab.windowId, { format: 'png' })).split(',')[1];
  }
  if (art === 'text') {
    const [r] = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: () => (String(window.getSelection()).trim() || document.body.innerText).slice(0, 200000),
    });
    post.text = r.result;
  }
  return post;
}

knoepfe.forEach(k => k.addEventListener('click', async () => {
  knoepfe.forEach(b => (b.disabled = true));
  stand.textContent = 'Schicke …';
  try {
    const post = await sammeln(k.dataset.art);
    const a = await chrome.runtime.sendNativeMessage('de.pipix.post', post);
    stand.textContent = a.meldung || 'Keine Antwort.';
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
function reiter(yt) {
  document.getElementById('seite-reiter').hidden = yt;
  document.getElementById('yt-reiter').hidden = !yt;
  document.getElementById('r-seite').classList.toggle('an', !yt);
  document.getElementById('r-yt').classList.toggle('an', yt);
  stand.textContent = '';
}
document.getElementById('r-seite').addEventListener('click', () => reiter(false));
document.getElementById('r-yt').addEventListener('click', () => reiter(true));
aktiverTab().then(t => { if (/^https:\/\/(www\.|m\.)?youtube\.com\/(watch|shorts)/.test(t.url || '')) reiter(true); });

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
      const a = await chrome.runtime.sendNativeMessage('de.pipix.post', {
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

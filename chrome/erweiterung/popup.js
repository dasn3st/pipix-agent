// PIpix Post: schickt die aktuelle Seite an den Mac-Helfer, der sie in den Postkasten legt.
// Es wird nur auf Knopfdruck etwas gelesen (activeTab).
const stand = document.getElementById('stand');
const knoepfe = [...document.querySelectorAll('button')];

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

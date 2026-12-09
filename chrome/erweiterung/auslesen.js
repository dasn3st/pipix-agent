// Wird in die YouTube-Seite eingesetzt (chrome.scripting.executeScript) und muss ganz in sich geschlossen sein.
async function transkriptAuslesen(mitZeit) {
  const warte = ms => new Promise(r => setTimeout(r, ms));
  const segmente = () => [...document.querySelectorAll('ytd-transcript-segment-renderer, transcript-segment-view-model')];
  if (!/youtube\.com$/.test(location.hostname) || !/[?&]v=|\/shorts\//.test(location.href)) {
    return { fehler: 'Das ist keine YouTube-Videoseite.' };
  }
  if (!segmente().length) {
    const mehr = document.querySelector('#description-inline-expander #expand, ytd-text-inline-expander #expand, tp-yt-paper-button#expand');
    if (mehr) { mehr.click(); await warte(400); }
    const knopf = [...document.querySelectorAll('ytd-video-description-transcript-section-renderer button, button')]
      .find(b => /transkript anzeigen|show transcript/i.test(((b.getAttribute('aria-label') || '') + ' ' + b.textContent).trim()));
    if (!knopf) return { fehler: 'Kein Transkript-Knopf gefunden. Hat das Video ein Transkript?' };
    knopf.click();
    for (let i = 0; i < 50 && !segmente().length; i++) await warte(200);
  }
  const alle = segmente();
  if (!alle.length) return { fehler: 'Das Transkript wurde nicht geladen. Bitte nochmal versuchen.' };
  const sauber = t => t.replace(/\s+/g, ' ').trim();
  const zeilen = alle.map(s => {
    const zeitEl = s.querySelector('.segment-timestamp, [class*="Timestamp"]:not([class*="A11y"])');
    const textEl = s.querySelector('.segment-text, [class*="AttributedString"]');
    const zeit = zeitEl ? (sauber(zeitEl.textContent).match(/\d+(?::\d\d)+/) || [''])[0] : '';
    let text = textEl ? textEl.textContent : s.textContent;
    if (!textEl && zeitEl) text = text.replace(zeitEl.textContent, '');
    return { zeit, text: sauber(text) };
  }).filter(z => z.text);
  const kanal = (document.querySelector('ytd-channel-name a, #owner #channel-name a') || {}).textContent || '';
  return {
    titel: document.title.replace(/ - YouTube$/, '').replace(/^\(\d+\) /, ''),
    kanal: sauber(kanal),
    url: location.href.split('&')[0],
    segmente: zeilen.length,
    text: zeilen.map(z => (mitZeit && z.zeit ? '[' + z.zeit + '] ' : '') + z.text).join('\n'),
  };
}

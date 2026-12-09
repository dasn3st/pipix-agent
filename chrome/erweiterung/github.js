// Wird in die GitHub-Seite eingesetzt (chrome.scripting.executeScript) und muss ganz in sich geschlossen sein.
function githubAuslesen() {
  const teile = location.pathname.split('/').filter(Boolean);
  const reserviert = ['orgs', 'settings', 'topics', 'marketplace', 'features', 'sponsors', 'search', 'notifications', 'pulls', 'issues', 'explore', 'login', 'new'];
  if (location.hostname !== 'github.com' || teile.length < 2 || reserviert.includes(teile[0])) {
    return { fehler: 'Das ist keine GitHub-Projektseite (github.com/besitzer/projekt).' };
  }
  const q = (s, w = document) => w.querySelector(s);
  const t = e => (e ? e.textContent.replace(/\s+/g, ' ').trim() : '');
  const gleich = (e, re) => { const m = t(e).match(re); return m ? m[1] : ''; };
  const meta = (q('meta[name="description"]') || {}).content || '';
  const beschreibung = (t(q('.f4.my-3, p.f4')) || meta.replace(/\s*Contribute to .* on GitHub\.?$/i, '')).trim();
  const stern = [...document.querySelectorAll('a')].map(a => t(a).match(/^(?:Star|Starred|Unstar)\s*([\d.,]+[kM]?)/)).find(Boolean);
  const forks = gleich(q('a[href$="/forks"]'), /^([\d.,]+[kM]?)\s*forks?/i);
  const sprachen = [...document.querySelectorAll('a[href*="search?l="], [itemprop="programmingLanguage"]')].map(t).filter(Boolean);
  const release = t(q('a[href*="/releases/tag/"]')).replace(/(Latest|Pre-release).*$/i, '').trim();
  const lizenz = [...document.querySelectorAll('a')].find(a => /license/i.test(t(a)) && /\/blob\/|#license/.test(a.href));
  const zeit = (q('relative-time') || {}).getAttribute ? q('relative-time').getAttribute('datetime') : '';
  const readme = q('article.markdown-body');
  return {
    besitzer: teile[0],
    projekt: teile[1],
    url: 'https://github.com/' + teile[0] + '/' + teile[1],
    beschreibung,
    sterne: stern ? stern[1] : '',
    forks,
    commits: gleich([...document.querySelectorAll('a[href*="/commits/"]')].find(a => /\d+\s+Commits?/i.test(t(a))), /([\d.,]+)\s+Commits?/i),
    sprachen: sprachen.slice(0, 5).join(', '),
    themen: [...document.querySelectorAll('a.topic-tag, a[href^="/topics/"]')].map(t).slice(0, 12).join(', '),
    lizenz: lizenz ? t(lizenz) + ' (Datei im Repo, genaue Art dort pruefen)' : '',
    release: release.slice(0, 120),
    letzteAenderung: zeit ? zeit.slice(0, 10) : '',
    readme: readme ? readme.innerText.replace(/\n{3,}/g, '\n\n').trim().slice(0, 12000) : '',
  };
}

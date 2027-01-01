/* SPDX-License-Identifier: AGPL-3.0-only - Copyright (C) 2026-2027 NELVIS ASSURANCES ET CREDIT */
const APP = 'https://crawl.nelvis.app', $ = i => document.getElementById(i);
let onglet, fichier;
const dire = t => { $('info').textContent = t; };
const derouler = async () => {
  const pause = n => new Promise(r => setTimeout(r, n)), y = scrollY;
  for (let i = 0; i < 40; i++) { scrollBy(0, innerHeight * 1.5); await pause(200); if (scrollY + innerHeight >= document.documentElement.scrollHeight - 5) break; }
  scrollTo(0, y); await pause(150);
};
async function capturer(selection) {
  const target = { tabId: onglet.id };
  if (!selection && $('tout').checked) { dire('Chargement de toute la page…'); await chrome.scripting.executeScript({ target, func: derouler }); }
  dire('Lecture…');
  await chrome.scripting.executeScript({ target, files: ['lecture.js'] });
  const [r] = await chrome.scripting.executeScript({ target, func: s => { try { return globalThis.__nelvisLire({ selection: s }); } catch (e) { return { souci: e.message }; } }, args: [selection] });
  if (r?.result?.souci === 'SELECTION') throw Error('Sélectionne d\'abord un passage avec la souris.');
  if (!r?.result?.html) throw Error('Cette page ne peut pas être lue.');
  return r.result;
}
async function lire(selection) {
  $('page').disabled = $('choix').disabled = true; $('garder').hidden = $('ouvrir').hidden = true;
  try {
    const d = await capturer(selection);
    if (fichier) URL.revokeObjectURL(fichier);
    fichier = URL.createObjectURL(new Blob([JSON.stringify(d)], { type: 'application/json' }));
    $('garder').href = fichier; $('garder').download = 'page.nelvis';
    dire('Envoi…');
    const r = await fetch(APP + '/api/recevoir', { method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(d) }).catch(() => null);
    const j = r ? await r.json().catch(() => ({})) : {};
    if (r?.ok) dire(`Page reçue : ${j.caracteres.toLocaleString('fr-FR')} caractères. Dis à Claude : « lis ma dernière page reçue ».`);
    else { dire(r?.status === 401 ? 'Connecte-toi une fois à NELVIS CRAWL, puis recommence.' : (j.error || 'NELVIS CRAWL ne répond pas. Tu peux garder la page en fichier.')); $('ouvrir').hidden = r?.status !== 401; $('garder').hidden = false; }
  } catch (e) { dire(/Cannot access|chrome:|extensions gallery/i.test(e.message) ? 'Le navigateur interdit de lire cette page.' : e.message); }
  finally { $('page').disabled = $('choix').disabled = false; }
}
chrome.tabs.query({ currentWindow: true, active: true }).then(([t]) => {
  if (!/^https?:\/\//.test(t?.url || '') || t.url.startsWith(APP)) return dire('Ouvre d\'abord la page à lire.');
  onglet = t; $('site').textContent = new URL(t.url).hostname; $('page').disabled = $('choix').disabled = false;
});
$('page').onclick = () => lire(false); $('choix').onclick = () => lire(true);

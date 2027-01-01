/* SPDX-License-Identifier: AGPL-3.0-only - Copyright (C) 2026-2027 NELVIS ASSURANCES ET CREDIT */
export const $ = (s, n = document) => n.querySelector(s);
export const el = (t, a = {}, ...c) => {
  const e = document.createElement(t);
  for (const [k, v] of Object.entries(a)) k.startsWith('on') ? e.addEventListener(k.slice(2), v) : k === 'text' ? e.textContent = v : v === true ? e.setAttribute(k, '') : v != null && v !== false && e.setAttribute(k, v);
  e.append(...c.filter(x => x != null)); return e;
};
export async function api(chemin, corps, methode) {
  const r = await fetch('/api/' + chemin, { method: methode || (corps ? 'POST' : 'GET'), headers: corps ? { 'Content-Type': 'application/json' } : {}, body: corps ? JSON.stringify(corps) : undefined });
  const j = await r.json().catch(() => ({ error: 'Le serveur n\'a pas répondu.' }));
  if (!r.ok) { const e = Error(j.error || 'Demande refusée.'); e.code = r.status; throw e; }
  return j;
}
export function porte(zone, suite, titre = 'NELVIS CRAWL', mot = 'Entre ton code d\'accès.') {
  const info = el('p', { class: 'infos', role: 'status' }), champ = el('input', { type: 'password', id: 'code', autocomplete: 'current-password', required: true });
  const f = el('form', {}, el('label', { for: 'code', text: 'Code d\'accès' }), champ, el('button', { class: 'agir seul', text: 'Entrer' }), info);
  f.addEventListener('submit', async e => { e.preventDefault(); info.textContent = ''; try { await api('entrer', { code: champ.value }); suite(); } catch (x) { info.textContent = x.message; champ.select(); } });
  zone.replaceChildren(el('div', { class: 'porte' }, el('h1', { text: titre }), el('p', { class: 'sous', text: mot }), el('div', { class: 'carte' }, f))); champ.focus();
}
/* mise en page du texte lu, sans jamais insérer de HTML venu d'une page */
export function rendre(md) {
  const d = el('div', { class: 'texte' }); let liste = null, tab = null;
  const dans = (n, t) => { let i = 0; for (const x of t.matchAll(/!?\[([^\]]*)\]\((https?:[^)\s]+|mailto:[^)\s]+|tel:[^)\s]+)\)|\*\*([^*]+)\*\*/g)) { n.append(t.slice(i, x.index)); n.append(x[3] ? el('strong', { text: x[3] }) : el('a', { href: x[2], target: '_blank', rel: 'noopener noreferrer', text: x[1] || 'lien' })); i = x.index + x[0].length; } n.append(t.slice(i)); return n; };
  for (const l of md.split('\n').slice(0, 6000)) {
    const t = l.trim();
    if (t.startsWith('|')) { if (/^\|[\s|:-]+\|$/.test(t)) continue; if (!tab) { tab = el('table'); d.append(el('div', { class: 'large' }, tab)); } const e = tab.rows.length ? 'td' : 'th'; tab.append(el('tr', {}, ...t.replace(/^\||\|$/g, '').split(/(?<!\\)\|/).map(c => dans(el(e), c.trim().replace(/\\\|/g, '|'))))); liste = null; continue; }
    tab = null;
    if (!t) { continue; }
    let m;
    if ((m = t.match(/^(#{1,6})\s+(.*)/))) { d.append(dans(el(m[1].length < 3 ? 'h3' : 'h4'), m[2])); liste = null; }
    else if ((m = t.match(/^(?:-|\d+\.)\s+(.*)/))) { if (!liste) d.append(liste = el('ul')); liste.append(dans(el('li'), m[1])); }
    else { liste = null; d.append(dans(el('p'), t)); }
  }
  return d;
}
export const telecharger = (nom, texte, type = 'text/markdown') => { const a = el('a', { href: URL.createObjectURL(new Blob([texte], { type: type + ';charset=utf-8' })), download: nom }); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000); };
export const nomFichier = t => (t || 'page').normalize('NFD').replace(/[^\w -]/g, '').trim().replace(/\s+/g, '-').slice(0, 60) || 'page';

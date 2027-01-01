/* SPDX-License-Identifier: AGPL-3.0-only - Copyright (C) 2026-2027 NELVIS ASSURANCES ET CREDIT */
import { $, el, api, porte } from './commun.js';
const vue = $('#vue'); let page = null, connecte = false;
const dire = (t, s, ...x) => vue.replaceChildren(el('h1', { text: t }), el('p', { class: 'sous', text: s }), ...x);
function montrer() {
  if (!connecte) return porte(vue, () => { connecte = true; montrer(); });
  if (!page) return dire('En attente de la page', 'Retourne sur la page à lire et clique de nouveau sur « Lire avec NELVIS ».');
  const b = el('button', { class: 'agir seul', text: 'Garder cette page', onclick: async () => {
    b.disabled = true;
    try { const r = await api('recevoir', page); dire('Page gardée', `« ${r.titre} », ${r.caracteres.toLocaleString('fr-FR')} caractères. Dis à Claude : « lis ma dernière page reçue ».`, el('div', { class: 'gestes' }, el('a', { class: 'simple', href: '/#recues', text: 'Voir mes pages reçues' }))); }
    catch (e) { b.disabled = false; e.code === 401 ? (connecte = false, montrer()) : dire('Page non gardée', e.message, b); }
  } });
  dire(page.titre || 'Page sans titre', `${page.selection ? 'Ta sélection sur ' : 'Page entière de '}${new URL(page.url).hostname}. Elle sera gardée 30 jours sur ton serveur.`, b);
}
addEventListener('message', e => {
  if (e.source !== window.opener || e.data?.format !== 'NELVIS-DOM-8' || typeof e.data.html !== 'string') return;
  try { if (new URL(e.data.url).origin !== e.origin) return; } catch { return; }  /* une page ne peut se présenter que sous sa propre adresse */
  page = e.data; if (connecte) montrer();
});
api('moi').then(r => { connecte = r.connecte; montrer(); window.opener?.postMessage('nelvis-pret', '*'); });

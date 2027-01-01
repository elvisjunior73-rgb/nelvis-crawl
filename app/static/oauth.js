/* SPDX-License-Identifier: AGPL-3.0-only - Copyright (C) 2026-2027 NELVIS ASSURANCES ET CREDIT */
import { $, el, api, porte } from './commun.js';
const vue = $('#vue'), demande = Object.fromEntries(new URLSearchParams(location.search));
const echec = t => vue.replaceChildren(el('div', { class: 'porte' }, el('h1', { text: 'Connexion impossible' }), el('p', { class: 'sous', text: t })));
async function suite() {
  const r = await fetch('/oauth/demande' + location.search), j = await r.json();
  if (!r.ok) return echec(j.error);
  if (!j.connecte) return porte(vue, suite, `Brancher ${j.ia}`);
  const rep = oui => async () => {
    const x = await fetch('/oauth/accorder', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ demande, oui }) }), k = await x.json();
    x.ok ? location.href = k.suite : echec(k.error);
  };
  vue.replaceChildren(el('div', { class: 'porte' }, el('h1', { text: `Brancher ${j.ia}` }), el('p', { class: 'sous', text: `${j.ia} pourra lire des pages web avec ton serveur et voir les pages que tu lui as envoyées. Il ne peut rien publier ni envoyer.` }),
    el('div', { class: 'carte' }, el('button', { class: 'agir seul', text: 'Autoriser', onclick: rep(true) }), el('p', {}, el('button', { class: 'simple', text: 'Refuser', onclick: rep(false) })))));
}
suite();

/* SPDX-License-Identifier: AGPL-3.0-only - Copyright (C) 2026-2027 NELVIS ASSURANCES ET CREDIT */
import { $, el, api, porte, rendre, telecharger, nomFichier } from './commun.js';
const vue = $('#vue'), nav = $('#nav');
const quand = t => new Date(t * 1000).toLocaleString('fr-FR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
const VOIES = { rapide: 'lecture rapide', navigateur: 'vrai navigateur', document: 'document', extension: 'reçue de ton navigateur' };
let tour = 0;
const souci = e => { if (e.code === 401) return entree(); const d = $('.etat') || vue.appendChild(el('p')); d.className = 'etat mal'; d.textContent = e.message; d.hidden = false; };

function fiche(r, plus = []) {
  const corps = el('div'), vues = { Texte: () => rendre(r.markdown || '') };
  if (r.tableaux?.length) vues[`Tableaux (${r.tableaux.length})`] = () => el('div', {}, ...r.tableaux.map(t => el('div', { class: 'large' }, el('table', {}, ...t.lignes.slice(0, 300).map((l, i) => el('tr', {}, ...l.map(c => el(i ? 'td' : 'th', { text: c }))))))));
  const c = r.contacts;
  if (c && (c.emails.length || c.telephones.length || c.reseaux.length)) vues['Contacts'] = () => el('ul', { class: 'liste' }, ...[['E-mails', c.emails, 'mailto:'], ['Téléphones', c.telephones, 'tel:'], ['Réseaux', c.reseaux, '']].filter(x => x[1].length).map(([n, l, p]) => el('li', {}, el('span', { class: 't', text: n }), ...l.map(x => el('small', {}, el('a', { href: p + x, target: '_blank', rel: 'noopener noreferrer', text: x }))))));
  if (r.liens?.length) vues[`Liens (${r.liens.length})`] = () => el('ul', { class: 'liste' }, ...r.liens.slice(0, 500).map(x => el('li', {}, el('span', { class: 't', text: x.texte || 'Sans titre' }), el('small', {}, el('a', { href: x.url, target: '_blank', rel: 'noopener noreferrer', text: x.url })))));
  const on = el('div', { class: 'onglets', role: 'tablist' });
  const ouvrir = n => { corps.replaceChildren(vues[n]()); for (const b of on.children) b.setAttribute('aria-selected', b.dataset.n === n); };
  for (const n of Object.keys(vues)) on.append(el('button', { role: 'tab', 'data-n': n, text: n, onclick: () => ouvrir(n) }));
  ouvrir('Texte');
  const copier = el('button', { class: 'simple', text: 'Copier le texte', onclick: async () => { await navigator.clipboard.writeText(r.markdown); copier.textContent = 'Copié'; setTimeout(() => copier.textContent = 'Copier le texte', 1500); } });
  return el('section', { class: 'carte' }, el('div', { class: 'tete' }, el('div', {}, el('h2', { text: r.titre || r.url }), el('div', { class: 'infos' }, el('a', { href: r.url, target: '_blank', rel: 'noopener noreferrer', text: r.url }), el('br'), `${r.lu ? quand(r.lu) + ', ' : ''}${VOIES[r.voie] || ''}${r.voie ? ', ' : ''}${(r.markdown || '').length.toLocaleString('fr-FR')} caractères${r.notes?.length ? '. ' + r.notes.join('. ') : ''}`)),
    el('div', { class: 'gestes' }, copier, el('button', { class: 'simple', text: 'Télécharger', onclick: () => telecharger(nomFichier(r.titre) + '.md', `# ${r.titre}\n\n${r.url}\n\n${r.markdown}`) }), ...plus)), on, corps);
}

const MODES = {
  lire: ['Lire une page', 'Adresse de la page, du PDF ou du document', 'Lire'],
  chercher: ['Chercher', 'Ce que tu cherches', 'Chercher'],
  site: ['Tout un site', 'Adresse du site', 'Explorer'],
  photo: ['Photographier', 'Adresse de la page', 'Photographier'],
};
function accueil(mode = 'lire', valeur = '') {
  const champ = el('input', { id: 'q', type: 'text', inputmode: 'url', autocomplete: 'off', spellcheck: 'false', value: valeur, required: true }), bouton = el('button', { class: 'agir' });
  const modes = el('div', { class: 'modes' }), options = el('div', { class: 'options' }), etat = el('p', { class: 'etat', hidden: true, role: 'status' }), res = el('div');
  const o = {
    limite: el('input', { type: 'number', min: 1, max: 1000, value: 30 }), prof: el('input', { type: 'number', min: 0, max: 10, value: 3 }), filtre: el('input', { type: 'text', placeholder: '/produits/' }),
    frais: el('input', { type: 'checkbox' }), entier: el('input', { type: 'checkbox' }), tel: el('input', { type: 'checkbox' }), periode: el('select', {}, ...[['', 'Toutes les dates'], ['week', 'Cette semaine'], ['month', 'Ce mois-ci'], ['year', 'Cette année']].map(([v, t]) => el('option', { value: v, text: t }))),
  };
  const mettre = m => {
    mode = m; champ.placeholder = MODES[m][1]; champ.setAttribute('aria-label', MODES[m][1]); bouton.textContent = MODES[m][2];
    for (const b of modes.children) b.setAttribute('aria-pressed', b.dataset.m === m);
    options.replaceChildren(...{
      lire: [el('label', {}, o.frais, ' Relire maintenant, sans utiliser la dernière lecture')], chercher: [el('label', {}, 'Période ', o.periode)],
      site: [el('label', {}, 'Pages au maximum ', o.limite), el('label', {}, 'Clics depuis le départ ', o.prof), el('label', {}, 'Seulement les adresses contenant ', o.filtre)],
      photo: [el('label', {}, o.entier, ' Toute la page'), el('label', {}, o.tel, ' Version téléphone')],
    }[m]);
  };
  for (const [m, t] of Object.entries(MODES)) modes.append(el('button', { type: 'button', 'data-m': m, text: t[0], onclick: () => { mettre(m); champ.focus(); } }));
  const f = el('form', {}, modes, el('div', { class: 'barre' }, champ, bouton), options);
  f.addEventListener('submit', async e => {
    e.preventDefault(); const v = champ.value.trim(); if (!v) return;
    if (mode === 'lire' && !/^\S+\.\S+$/.test(v)) mettre('chercher');
    bouton.disabled = true; res.replaceChildren(); etat.hidden = false; etat.className = 'etat cours'; etat.textContent = { lire: 'Lecture de la page', chercher: 'Recherche', site: 'Repérage du site', photo: 'Ouverture de la page' }[mode];
    try {
      if (mode === 'lire') { const r = await api('lire', { url: v, frais: o.frais.checked }); if (r.erreur) throw Error(r.erreur); res.replaceChildren(fiche(r)); }
      else if (mode === 'chercher') {
        const r = await api('chercher', { q: v, periode: o.periode.value });
        res.replaceChildren(el('section', { class: 'carte' }, r.resultats.length ? el('ul', { class: 'liste' }, ...r.resultats.map(x => el('li', { class: 'ligne' }, el('div', {}, el('a', { class: 't', href: x.url, target: '_blank', rel: 'noopener noreferrer', text: x.titre || x.url }), el('small', { text: x.url }), el('small', { text: x.extrait })), el('button', { class: 'simple', text: 'Lire', onclick: () => { accueil('lire', x.url); $('form').requestSubmit(); } })))) : el('p', { class: 'vide', text: 'Aucun résultat. Essaie avec d\'autres mots.' })));
      } else if (mode === 'photo') {
        const r = await api('capture', { url: v, entiere: o.entier.checked, mobile: o.tel.checked });
        res.replaceChildren(el('section', { class: 'carte photos' }, el('h2', { text: r.titre || r.url }), r.erreur ? el('p', { class: 'infos', text: r.erreur }) : null, ...r.captures.map((c, i) => el('a', { href: c, download: `${nomFichier(r.titre)}-${i + 1}.jpg`, title: 'Télécharger' }, el('img', { src: c, alt: `Partie ${i + 1}` })))));
      } else { const x = o.filtre.value.trim().replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); const r = await api('explorer', { url: v, limite: +o.limite.value, profondeur: +o.prof.value, inclure: x }); return travail(r.id); }
      etat.hidden = true;
    } catch (x) { souci(x); } finally { bouton.disabled = false; }
  });
  mettre(mode);
  vue.replaceChildren(el('h1', { text: 'Lis une page, un document ou tout un site' }), el('p', { class: 'sous', text: 'Colle une adresse ou écris ce que tu cherches. Tout passe par ton serveur, sans crédit ni abonnement.' }), f, etat, res);
}

async function travaux() {
  const moi = ++tour, liste = el('ul', { class: 'liste' });
  const zone = el('textarea', { 'aria-label': 'Adresses à lire', placeholder: 'https://…\nhttps://…' });
  vue.replaceChildren(el('h1', { text: 'Explorations' }), el('p', { class: 'sous', text: 'Les sites et les listes de pages lus sur le serveur. Ils sont gardés 30 jours.' }), el('section', { class: 'carte' }, liste),
    el('section', { class: 'carte' }, el('h2', { text: 'Lire une liste de pages' }), el('p', { class: 'infos', text: 'Une adresse par ligne, 200 au maximum.' }), zone, el('p', {}, el('button', { class: 'agir seul', text: 'Lire la liste', onclick: async () => { try { travail((await api('explorer', { urls: zone.value })).id); } catch (e) { souci(e); } } }))));
  while (moi === tour) {
    try {
      const l = await api('travaux'); if (moi !== tour) return;
      liste.replaceChildren(...(l.length ? l.map(t => el('li', { class: 'ligne' }, el('div', {}, el('span', { class: 't', text: t.titre }), el('small', { text: `${quand(t.cree)}, ${t.etat}, ${t.lues} pages lues${t.erreurs ? `, ${t.erreurs} en erreur` : ''}` })), el('button', { class: 'simple', text: 'Ouvrir', onclick: () => travail(t.id) }))) : [el('li', { class: 'vide', text: 'Aucune exploration. Lance la première depuis « Lire », avec « Tout un site ».' })]));
      if (!l.some(t => t.etat === 'en cours')) return;
    } catch (e) { return souci(e); }
    await new Promise(r => setTimeout(r, 3000));
  }
}

async function travail(id) {
  const moi = ++tour; marquer('travaux'); let motif = '';
  const tete = el('div'), liste = el('ul', { class: 'liste' }), lu = el('div'), q = el('input', { type: 'text', placeholder: 'Mots à trouver dans les pages', 'aria-label': 'Mots à trouver dans les pages' });
  const f = el('form', { class: 'options' }, q, el('button', { class: 'simple', text: 'Trouver' }));
  f.addEventListener('submit', e => { e.preventDefault(); motif = q.value.trim(); une().catch(souci); });
  vue.replaceChildren(tete, f, lu, el('section', { class: 'carte' }, liste));
  const une = async () => {
    const t = await api(`travaux/${id}?motif=${encodeURIComponent(motif)}`); if (moi !== tour) return t;
    const cours = t.etat === 'en cours';
    tete.replaceChildren(el('div', { class: 'tete' }, el('div', {}, el('h1', { text: t.titre }), el('p', { class: 'infos', text: `${t.etat}${t.note ? ', ' + t.note : ''}. ${t.lues} pages lues, ${t.erreurs} en erreur, ${t.exclues} interdites par le site.` })),
      el('div', { class: 'gestes' }, cours ? el('button', { class: 'simple', text: 'Arrêter', onclick: async () => { await api(`travaux/${id}/annuler`, {}); une(); } }) : null, t.lues ? el('a', { class: 'simple', href: `/api/travaux/${id}/export`, text: 'Tout en texte' }) : null, t.lues ? el('a', { class: 'simple', href: `/api/travaux/${id}/export?format=jsonl`, text: 'Données (JSONL)' }) : null)),
      ...(cours ? [el('div', { class: 'jauge' }, el('i', { style: `width:${Math.min(100, 100 * t.lues / t.limite)}%` }))] : []));
    liste.replaceChildren(...(t.pages.length ? t.pages.map(p => el('li', { class: 'ligne' }, el('div', {}, el('span', { class: 't', text: p.titre || p.url }), el('small', { text: p.url }), ...(p.extraits || []).map(x => el('small', { text: '… ' + x + ' …' })), p.erreur ? el('small', { text: p.erreur }) : null),
      p.etat === 'fait' ? el('button', { class: 'simple', text: 'Lire', onclick: async () => { try { lu.replaceChildren(fiche(await api(`travaux/${id}/page?url=${encodeURIComponent(p.url)}`))); lu.scrollIntoView({ block: 'start' }); } catch (e) { souci(e); } } }) : null)) : [el('li', { class: 'vide', text: motif ? 'Aucune page ne contient ces mots.' : 'Les pages arrivent ici dès qu\'elles sont lues.' })]));
    return t;
  };
  try { while (moi === tour) { const t = await une(); if (t.etat !== 'en cours') return; await new Promise(r => setTimeout(r, 2000)); } } catch (e) { souci(e); }
}

async function recues() {
  const moi = ++tour, liste = el('ul', { class: 'liste' }), lu = el('div'), choix = el('input', { type: 'file', accept: '.ncv4,.json,.nelvis', hidden: true });
  choix.addEventListener('change', async () => { try { await api('recevoir', JSON.parse(await choix.files[0].text())); recues(); } catch (e) { souci(e instanceof SyntaxError ? Error('Ce fichier n\'est pas une page enregistrée par NELVIS.') : e); } });
  vue.replaceChildren(el('div', { class: 'tete' }, el('div', {}, el('h1', { text: 'Pages reçues' }), el('p', { class: 'sous', text: 'Les pages envoyées depuis ton navigateur avec « Lire avec NELVIS ». Claude peut les lire. Elles sont effacées après 30 jours.' })), el('button', { class: 'simple', text: 'Importer un fichier', onclick: () => choix.click() }), choix), lu, el('section', { class: 'carte' }, liste));
  try {
    const l = await api('recus'); if (moi !== tour) return;
    liste.replaceChildren(...(l.length ? l.map(x => { const li = el('li', { class: 'ligne' }, el('div', {}, el('span', { class: 't', text: x.titre }), el('small', { text: `${quand(x.le)}, ${x.url}` })), el('div', { class: 'gestes' }, el('button', { class: 'simple', text: 'Lire', onclick: async () => { try { lu.replaceChildren(fiche(await api('recus/' + x.id))); lu.scrollIntoView({ block: 'start' }); } catch (e) { souci(e); } } }), el('button', { class: 'simple', text: 'Effacer', onclick: async () => { try { await api('recus/' + x.id, null, 'DELETE'); li.remove(); lu.replaceChildren(); } catch (e) { souci(e); } } }))); return li; }) : [el('li', { class: 'vide', text: 'Aucune page reçue. Le bouton à installer est dans « Brancher ».' })]));
  } catch (e) { souci(e); }
}

async function brancher() {
  ++tour; const lien = el('a', { class: 'favori', href: '#', text: 'Lire avec NELVIS', onclick: e => e.preventDefault() });
  vue.replaceChildren(el('h1', { text: 'Brancher NELVIS CRAWL' }), el('p', { class: 'sous', text: 'Le bouton pour ton navigateur, et l\'adresse pour Claude et ChatGPT.' }),
    el('section', { class: 'carte' }, el('h2', { text: 'Le bouton « Lire avec NELVIS »' }), el('p', { text: 'Il envoie à NELVIS CRAWL la page que tu as devant toi, même si elle demande ton compte. Rien ne part tant que tu ne cliques pas, et tes mots de passe ne sont jamais lus.' }), el('p', {}, lien),
      el('ol', { class: 'pas' }, el('li', { text: 'Affiche la barre de favoris : Ctrl + Maj + B.' }), el('li', { text: 'Fais glisser le bouton orange dans cette barre.' }), el('li', { text: 'Sur la page voulue, clique dessus, puis sur « Garder cette page ».' }))),
    el('section', { class: 'carte' }, el('h2', { text: 'L\'extension Chrome et Edge (V8)' }), el('p', { text: 'Pour les sites qui bloquent le bouton. Elle charge toute la page d\'abord et envoie en un clic.' }), el('p', {}, el('a', { class: 'simple', href: '/extension', text: 'Télécharger l\'extension V8' })),
      el('ol', { class: 'pas' }, el('li', { text: 'Décompresse le fichier dans un dossier que tu gardes.' }), el('li', {}, 'Ouvre ', el('code', { text: 'chrome://extensions' }), ' et active le mode développeur.'), el('li', { text: 'Clique sur « Charger l\'extension non empaquetée » et choisis le dossier. Retire l\'ancienne V7.' }))),
    el('section', { class: 'carte' }, el('h2', { text: 'Claude et ChatGPT' }), el('p', { text: 'Ajoute cette adresse. Dans Claude : Paramètres, Connecteurs, Ajouter un connecteur personnalisé. Dans ChatGPT : Plugins, bouton +, Ajouter un serveur MCP, connexion OAuth.' }), el('p', {}, el('span', { class: 'code', text: location.origin + '/mcp' })),
      el('p', { class: 'infos', text: 'Les outils qui parlaient à Firecrawl peuvent utiliser la même adresse de base avec /v2/scrape, /v2/search, /v2/map et /v2/crawl.' })));
  const src = await (await fetch('/lecture.js')).text(), B = location.origin;
  lien.href = 'javascript:' + encodeURIComponent(`(()=>{${src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\n\s*/g, '\n')};let d;try{const s=getSelection();d=__nelvisLire({selection:!!s&&!s.isCollapsed&&s.toString().trim().length>40})}catch(e){alert("NELVIS : cette page ne peut pas être lue.");return}const f=e=>{if(e.origin===${JSON.stringify(B)}&&e.data==="nelvis-pret"){e.source.postMessage(d,${JSON.stringify(B)});removeEventListener("message",f)}};addEventListener("message",f);open(${JSON.stringify(B + '/recevoir')},"nelvis_recevoir")})()`);
}

const PAGES = { lire: ['Lire', () => { ++tour; accueil(); }], travaux: ['Explorations', travaux], recues: ['Pages reçues', recues], brancher: ['Brancher', brancher] };
const marquer = p => { for (const b of nav.children) b.dataset.p === p ? b.setAttribute('aria-current', 'page') : b.removeAttribute('aria-current'); };
const aller = p => { if (!PAGES[p]) p = 'lire'; marquer(p); history.replaceState(null, '', p === 'lire' ? '/' : '#' + p); PAGES[p][1](); };
function entree() { ++tour; nav.hidden = $('#sortir').hidden = true; porte(vue, ouvert); }
function ouvert() { nav.hidden = $('#sortir').hidden = false; aller(location.hash.slice(1)); }
for (const [p, [t]] of Object.entries(PAGES)) nav.append(el('button', { 'data-p': p, text: t, onclick: () => aller(p) }));
$('#sortir').addEventListener('click', async () => { await api('sortir', {}).catch(() => { }); entree(); });
api('moi').then(r => { if (r.source) document.body.append(el('footer', { class: 'pied' }, el('a', { href: r.source, target: '_blank', rel: 'noopener noreferrer', text: 'Code source, licence AGPL-3.0' }))); r.connecte ? ouvert() : entree(); }, souci);

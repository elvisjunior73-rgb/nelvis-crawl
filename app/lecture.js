/* SPDX-License-Identifier: AGPL-3.0-only - Copyright (C) 2026-2027 NELVIS ASSURANCES ET CREDIT */
/* NELVIS CRAWL 8 : lecture de ce qui est affiché dans la page. Base : lecture.js du Navigateur V7.
   complet:true (serveur) garde les adresses entières et les données de l'en-tête ; sinon (extension) les paramètres d'adresse sont retirés. */
globalThis.__nelvisLire = (o = {}) => {
  if (!/^https?:$/.test(location.protocol) || !document.body) throw Error('Page non accessible.');
  const permis = new Set('article main h1 h2 h3 h4 h5 h6 p a b i u em strong code pre ul ol li section aside header footer nav table thead tbody tfoot tr th td caption blockquote br hr figure figcaption dl dt dd div span img time address'.split(' '));
  const sauter = new Set('style script noscript template canvas object video audio svg input textarea button select option datalist embed'.split(' '));
  const MAX_N = o.complet ? 200000 : 120000, MAX_C = o.complet ? 9e6 : 4e6;
  let n = 0, taille = 0, tronque = false;
  const source = new URL(location.href); source.hash = ''; source.password = ''; source.username = '';
  if (!o.complet) source.search = '';
  const lien = brut => {
    try {
      const u = new URL(brut, document.baseURI);
      if (o.complet && /^(mailto|tel):$/.test(u.protocol)) return u.href;
      if (!/^https?:$/.test(u.protocol) || u.username || u.password) return '';
      u.hash = ''; if (!o.complet) u.search = '';
      return u.href;
    } catch { return ''; }
  };
  const copie = document.implementation.createHTMLDocument(document.title);
  copie.documentElement.lang = document.documentElement.lang || '';
  const tete = o.complet ? 'meta[name],meta[property],link[rel=canonical],base[href]' : 'meta[name=description],meta[property="og:site_name"],meta[property="article:published_time"]';
  for (const m of document.querySelectorAll(tete)) copie.head.append(copie.importNode(m, false));
  if (o.complet) for (const s of document.querySelectorAll('script[type="application/ld+json"]')) {
    const c = copie.createElement('script'); c.type = 'application/ld+json'; c.textContent = s.textContent.slice(0, 4e5); copie.head.append(c);
  }
  const invisible = (e, st) => {
    if (st.display === 'none' || st.visibility === 'hidden') return true;
    /* opacité nulle : masqué, sauf si une animation doit faire apparaître le bloc */
    return st.opacity === '0' && st.animationName === 'none' && /^0s(, 0s)*$/.test(st.transitionDuration) && !/aos|reveal|fade|anim|wow/i.test(e.className?.toString?.() || '');
  };
  const choix = o.selection ? getSelection() : null;
  const portee = choix && choix.rangeCount && !choix.isCollapsed ? choix.getRangeAt(0) : null;
  if (o.selection && !portee) throw Error('SELECTION');
  const marche = (x, parent, prof) => {
    if (tronque) return;
    if (++n > MAX_N || taille > MAX_C) { tronque = true; return; }
    if (prof > 220) return;
    if (portee && !portee.intersectsNode(x)) return;
    if (x.nodeType === 3) {
      let t = x.nodeValue;
      if (portee) t = t.slice(x === portee.startContainer ? portee.startOffset : 0, x === portee.endContainer ? portee.endOffset : undefined);
      taille += t.length; parent.append(t); return;
    }
    if (x.nodeType !== 1) return;
    const nom = x.localName;
    if (nom === 'iframe') {
      let d = null; try { d = x.contentDocument; } catch { }
      if (d?.body && !invisible(x, getComputedStyle(x))) { const e = copie.createElement('div'); parent.append(e); for (const c of d.body.childNodes) marche(c, e, prof + 1); }
      return;
    }
    if (sauter.has(nom) || x.hidden || x.isContentEditable || x.getAttribute('aria-hidden') === 'true') return;
    const st = getComputedStyle(x);
    if (invisible(x, st)) return;
    const e = copie.createElement(permis.has(nom) && !(nom === 'span' && !/^(inline|contents)/.test(st.display)) ? nom : st.display.startsWith('inline') || st.display === 'contents' ? 'span' : 'div');
    if (nom === 'a' && x.hasAttribute('href')) { const a = lien(x.href); if (a) e.setAttribute('href', a); }
    if (nom === 'img') { const s = lien(x.currentSrc || x.src || x.dataset.src || ''); if (s) e.setAttribute('src', s); e.setAttribute('alt', x.alt || ''); }
    for (const k of ['colspan', 'rowspan', 'datetime']) if (x.hasAttribute(k)) e.setAttribute(k, x.getAttribute(k));
    const role = x.getAttribute('role');
    if (/^(main|navigation|banner|contentinfo|dialog)$/.test(role || '')) e.setAttribute('role', role);
    if (o.complet) { if (x.id) e.id = x.id; const c = x.getAttribute('class'); if (c) e.setAttribute('class', c.slice(0, 300)); }
    parent.append(e);
    const prevus = nom === 'slot' ? x.assignedNodes({ flatten: true }) : null;
    for (const c of prevus?.length ? prevus : (x.shadowRoot || x).childNodes) marche(c, e, prof + 1);
  };
  marche(document.body, copie.body, 0);
  return { format: 'NELVIS-DOM-8', url: source.href, titre: document.title.slice(0, 300), html: copie.documentElement.outerHTML, tronque, selection: !!portee };
};

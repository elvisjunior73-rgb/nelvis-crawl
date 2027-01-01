# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026-2027 NELVIS ASSURANCES ET CRÉDIT
"""NELVIS CRAWL 8 - mémoire, lecture avec cache, plan de site, recherche, explorations en tâche de fond, suivi des changements."""
import asyncio, difflib, gzip, hashlib, json, os, re, sqlite3, time, zlib
from urllib.parse import urljoin, urlsplit

import aiohttp
from bs4 import BeautifulSoup

import moteur as m
from moteur import Refus

DATA = os.environ.get("NCRAWL_DATA", os.path.join(m.ICI, "data"))
SEARX = os.environ.get("NCRAWL_SEARX", "http://127.0.0.1:8888/search")
GARDE_CACHE, GARDE_TRAVAUX, GARDE_RECUS = 3 * 86400, 30 * 86400, 30 * 86400
BINAIRE = re.compile(r"\.(jpe?g|png|gif|webp|svg|ico|bmp|tiff?|mp[34]|avi|mov|webm|wav|ogg|zip|rar|7z|t?gz|exe|dmg|apk|iso|css|js|mjs|woff2?|ttf|eot|map)$", re.I)
DOCS = re.compile(r"\.(pdf|docx?|xlsx?|pptx?|csv)$", re.I)

SCHEMA = """
CREATE TABLE IF NOT EXISTS cache(cle TEXT PRIMARY KEY, le REAL, page BLOB);
CREATE TABLE IF NOT EXISTS versions(n INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT, le REAL, sha TEXT, md BLOB);
CREATE INDEX IF NOT EXISTS iv ON versions(url, le);
CREATE TABLE IF NOT EXISTS travaux(id TEXT PRIMARY KEY, genre TEXT, titre TEXT, params TEXT, etat TEXT, cree REAL, maj REAL, note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS file(n INTEGER PRIMARY KEY AUTOINCREMENT, travail TEXT, url TEXT, prof INT, etat TEXT DEFAULT 'attente', titre TEXT DEFAULT '', statut INT, voie TEXT DEFAULT '',
 taille INT DEFAULT 0, md BLOB, erreur TEXT DEFAULT '', le REAL, UNIQUE(travail, url));
CREATE INDEX IF NOT EXISTS ifile ON file(travail, etat, n);
CREATE TABLE IF NOT EXISTS recus(id TEXT PRIMARY KEY, le REAL, url TEXT, titre TEXT, page BLOB);
CREATE TABLE IF NOT EXISTS compteur(jour TEXT, genre TEXT, n INT, PRIMARY KEY(jour, genre));
CREATE TABLE IF NOT EXISTS oclients(id TEXT PRIMARY KEY, name TEXT, uris TEXT, at REAL);
CREATE TABLE IF NOT EXISTS ocodes(h TEXT PRIMARY KEY, client TEXT, uri TEXT, defi TEXT, exp REAL);
CREATE TABLE IF NOT EXISTS ojetons(id TEXT PRIMARY KEY, client TEXT, acces TEXT, acces_exp REAL, refresh TEXT, refresh_exp REAL, at REAL, vu REAL);
"""
serre = lambda x: zlib.compress(x.encode(), 6)
ouvre = lambda b: zlib.decompress(b).decode() if b else ""


class Robots:
    """robots.txt selon la RFC 9309 : groupe NELVISCrawl, sinon *, règle la plus longue, jokers * et $."""
    def __init__(self, texte=""):
        groupes, noms, regles, self.delai, self.plans = {}, [], True, 0.0, []
        for l in texte.splitlines():
            k, _, v = l.split("#", 1)[0].partition(":"); k, v = k.strip().lower(), v.strip()
            if k == "user-agent":
                if regles: noms, regles = [], False
                noms.append(v.lower()); groupes.setdefault(v.lower(), [])
            elif k in ("allow", "disallow", "crawl-delay"):
                regles = True
                for n in noms: groupes[n].append((k, v))
            elif k == "sitemap" and v: self.plans.append(v)
        propres = [n for n in groupes if n and n != "*" and n in "nelviscrawl"]
        self.r = []
        for k, v in groupes[max(propres, key=len)] if propres else groupes.get("*", []):
            if k == "crawl-delay":
                try: self.delai = min(float(v), 15)
                except ValueError: pass
            elif v and len(v) < 500:
                v = re.sub(r"\*+", "*", v)
                if v.count("*") > 8: continue
                x = re.escape(v.rstrip("$") if v.endswith("$") else v).replace(r"\*", ".*")
                self.r.append((len(v), k == "allow", re.compile(x + ("$" if v.endswith("$") else ""))))

    def permis(self, url):
        u = urlsplit(url); c = (u.path or "/") + ("?" + u.query if u.query else "")
        ok = [(n, a) for n, a, r in self.r if r.match(c)]
        return max(ok)[1] if ok else True


class Crawl:
    async def demarrer(self):
        os.makedirs(DATA, exist_ok=True)
        self.db = sqlite3.connect(os.path.join(DATA, "crawl.db"), timeout=20, isolation_level=None); self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL"); self.db.execute("PRAGMA synchronous=NORMAL"); self.db.executescript(SCHEMA)
        self.filtre = await m.Filtre().demarrer()
        self.lecteur = await m.Lecteur().demarrer()
        self.nav = m.Navigateur(self.filtre, int(os.environ.get("NCRAWL_NAVIGATEURS", "3")))
        self.interne = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=25))
        self.fond, self.prochain, self._robots, self.enlecture = {}, {}, {}, {}
        self.fond_sem = asyncio.Semaphore(4)
        self.db.execute("UPDATE file SET etat='attente' WHERE etat='lecture'")
        for t in self.db.execute("SELECT id FROM travaux WHERE etat='en cours'").fetchall(): self._lancer(t["id"])
        self.menage = asyncio.create_task(self._menage())
        return self

    async def fermer(self):
        self.menage.cancel()
        for t in list(self.fond.values()): t.cancel()
        await self.nav.fermer(); await self.lecteur.fermer(); await self.interne.close(); self.db.close()

    async def _menage(self):
        while True:
            t = time.time()
            self.db.execute("DELETE FROM cache WHERE le<?", (t - GARDE_CACHE,))
            self.db.execute("DELETE FROM recus WHERE le<?", (t - GARDE_RECUS,))
            self.db.execute("DELETE FROM file WHERE travail IN (SELECT id FROM travaux WHERE maj<? AND etat!='en cours')", (t - GARDE_TRAVAUX,))
            self.db.execute("DELETE FROM travaux WHERE maj<? AND etat!='en cours'", (t - GARDE_TRAVAUX,))
            self.db.execute("DELETE FROM versions WHERE n NOT IN (SELECT n FROM (SELECT n, ROW_NUMBER() OVER (PARTITION BY url ORDER BY le DESC) r FROM versions) WHERE r<=10)")
            for k in [k for k, v in self._robots.items() if t - v[0] > 3600]: del self._robots[k]
            await asyncio.sleep(3600)

    def compter(self, genre, n=1):
        self.db.execute("INSERT INTO compteur VALUES(?,?,?) ON CONFLICT(jour,genre) DO UPDATE SET n=n+?", (time.strftime("%Y-%m-%d"), genre, n, n))

    # ---------- une page ----------
    async def obtenir(self, url, rendu="auto", age_max=3600, attendre=0, selecteur="", actions=None, mobile=False, capture=""):
        """Rend la page brute. Une page déjà lue depuis moins de age_max secondes n'est pas redemandée au site."""
        url = m.normaliser(url)
        special = bool(attendre or selecteur or actions or mobile or capture)
        if special: rendu = "navigateur"
        cle = hashlib.sha256(f"{rendu}|{url}".encode()).hexdigest()
        if not special and age_max > 0:
            x = self.db.execute("SELECT * FROM cache WHERE cle=? AND le>?", (cle, time.time() - age_max)).fetchone()
            if x: return {**json.loads(ouvre(x["page"])), "cache": True}
        if not special and cle in self.enlecture: return await asyncio.shield(self.enlecture[cle])
        tache = asyncio.ensure_future(self._obtenir(url, rendu, attendre, selecteur, actions, mobile, capture))
        if not special:
            self.enlecture[cle] = tache
            tache.add_done_callback(lambda t: (self.enlecture.pop(cle, None), t.cancelled() or t.exception()))
        p = await tache
        self.compter("pages"); self.compter("voie " + p["voie"])
        if not special and not p.get("erreur"):
            self.db.execute("INSERT OR REPLACE INTO cache VALUES(?,?,?)", (cle, p["lu"], serre(json.dumps(p, ensure_ascii=False))))
        return p

    async def _obtenir(self, url, rendu, attendre, selecteur, actions, mobile, capture):
        base = {"url": url, "lu": time.time(), "notes": []}
        simple, souci, mots = None, "", 0
        if rendu != "navigateur":
            try: simple = await self.lecteur.prendre(url)
            except Refus as e:
                souci = str(e)
                if "interne" in souci or "introuvable" in souci or rendu == "rapide": raise
            if simple:
                st = simple["statut"]
                if st == 429: return {**base, "voie": "refus", "statut": 429, "html": "", "erreur": "Ce site demande de ralentir" + (f" (réessayer dans {simple['attente']} s)." if simple["attente"].isdigit() else ".")}
                if st in (404, 410): return {**base, "voie": "rapide", "statut": st, "html": "", "erreur": f"Page introuvable sur le site (code {st})."}
                if st < 400:
                    doc = await asyncio.to_thread(m.document, simple["corps"], simple["type"], simple["url"], simple["nom"])
                    if doc:
                        nom = re.search(r"filename\*?=(?:UTF-8'')?\"?([^\";]+)", simple["nom"] or "")
                        return {**base, "url": simple["url"], "voie": "document", "statut": st, "doc": doc[0], "md": doc[1], "notes": doc[2] + (["fichier très lourd : lu en partie"] if simple["coupe"] else []),
                                "titre": nom[1] if nom else urlsplit(simple["url"]).path.rsplit("/", 1)[-1]}
                    html = m.decoder(simple["corps"][:m.MAXI_PAGE], simple["type"])
                    mots, scripts = await asyncio.to_thread(m.utile, html)
                    suspect = (mots < 1500 and m.REFUS.search(html[:200_000])) or (scripts and m.VIDE.search(html))
                    if rendu == "rapide" or (not suspect and (mots >= 700 or (mots >= 250 and scripts < 4))):
                        return {**base, "url": simple["url"], "voie": "rapide", "statut": st, "html": html}
                    simple["html"] = html
        try: n = await self.nav.ouvrir(url, attendre, selecteur, actions or (), mobile, capture)
        except Refus as e:
            if str(e) == "TELECHARGEMENT" and rendu == "navigateur": return await self._obtenir(url, "rapide", 0, "", None, False, "")
            if simple and simple.get("html") and mots > 60: return {**base, "url": simple["url"], "voie": "rapide", "statut": simple["statut"], "html": simple["html"], "notes": ["navigateur sans réponse : version simple de la page"]}
            raise Refus(souci or ("Ce lien déclenche un téléchargement non pris en charge." if str(e) == "TELECHARGEMENT" else str(e)))
        long_n, _ = await asyncio.to_thread(m.utile, n["html"])
        refuse = n["statut"] in (401, 403, 429) or (long_n < 1500 and m.REFUS.search(n["titre"] + " " + BeautifulSoup(n["html"], "lxml").get_text(" ")[:6000]))
        r = {**base, "url": n["url"], "voie": "navigateur", "statut": n["statut"], "html": n["html"], "titre": n["titre"], "notes": n["notes"] + (["page très longue : lue en partie"] if n["coupe"] else [])}
        if capture: r["captures"] = n["images"]
        if refuse: return {**r, "voie": "refus", "erreur": "Ce site refuse les robots. NELVIS CRAWL ne contourne pas : ouvrir la page soi-même et utiliser le bouton « Lire avec NELVIS »."}
        if n["statut"] >= 400: return {**r, "erreur": f"Le site a répondu par une erreur (code {n['statut']})."}
        if simple and simple.get("html") and mots > long_n * 1.3: return {**base, "url": simple["url"], "voie": "rapide", "statut": simple["statut"], "html": simple["html"]}
        if long_n < 40 and not capture: r["notes"].append("presque aucun texte sur cette page")
        return r

    async def lire(self, url, formats=("markdown",), principal=True, images=False, inclure="", exclure="", champs=None, **k):
        p = await self.obtenir(url, **k)
        if p.get("erreur") and not p.get("captures"): return {x: p[x] for x in ("url", "statut", "voie", "erreur", "lu")}
        r = await asyncio.to_thread(m.presenter, p, formats, principal, images, inclure, exclure, champs)
        for x in ("cache", "captures", "erreur"):
            if p.get(x): r[x] = p[x]
        return r

    # ---------- robots.txt et plan du site ----------
    async def robots(self, url):
        y = m.adresse(url); o = str(y.origin())
        x = self._robots.get(o)
        if x and time.time() - x[0] < 3600: return x[1]
        try:
            r = await self.lecteur.prendre(o + "/robots.txt", maxi=600_000, delai=12)
            if r["statut"] >= 500: raise Refus("Le site est en erreur : exploration arrêtée par prudence.")
            b = Robots(m.decoder(r["corps"], r["type"]) if r["statut"] < 400 and b"<html" not in r["corps"][:500].lower() else "")
        except Refus as e:
            if "temps" in str(e) or "Connexion" in str(e): b = Robots()
            else: raise
        self._robots[o] = (time.time(), b)
        return b

    async def plan(self, url, chercher="", limite=200, sous_domaines=False):
        """Liste les adresses d'un site : plans déclarés (sitemap) puis liens de la page de départ."""
        url = m.normaliser(url); o = str(m.adresse(url).origin()); trouve, sources = {}, []
        rb = await self.robots(url)
        afaire, vus = list(dict.fromkeys(rb.plans + [o + "/sitemap.xml", o + "/sitemap_index.xml", o + "/wp-sitemap.xml"])), set()
        fin = time.time() + 40
        while afaire and len(vus) < 40 and len(trouve) < 20000 and time.time() < fin:
            s = afaire.pop(0)
            if s in vus or not self._meme_site(s, url, True): continue
            vus.add(s)
            try: r = await self.lecteur.prendre(s, maxi=15_000_000, delai=15)
            except Refus: continue
            if r["statut"] >= 400: continue
            c = r["corps"]
            if c[:2] == b"\x1f\x8b":
                try: c = zlib.decompressobj(31).decompress(c, 60_000_000)
                except zlib.error: continue
            locs = re.findall(rb"<loc>\s*(?:<!\[CDATA\[)?\s*(.*?)\s*(?:\]\]>)?\s*</loc>", c, re.S)
            if not locs: continue
            sources.append(s)
            l = [x.decode("utf-8", "replace").replace("&amp;", "&") for x in locs]
            if b"<sitemapindex" in c[:3000]: afaire += l
            else:
                for x in l: trouve.setdefault(x, "")
        try:
            p = await self.lire(url, formats=("liens",))
            for x in p.get("liens", []): trouve[x["url"]] = trouve.get(x["url"]) or x["texte"]
        except Refus:
            if not trouve: raise
        res, mots = [], [w for w in re.split(r"\W+", chercher.lower()) if len(w) > 1]
        deja = set()
        for u, t in trouve.items():
            try: u = m.normaliser(u)
            except Refus: continue
            if u in deja or not self._meme_site(u, url, sous_domaines) or BINAIRE.search(urlsplit(u).path): continue
            deja.add(u)
            note = sum((w in u.lower()) * 2 + (w in t.lower()) for w in mots)
            if not mots or note: res.append((-note, u, t))
        res.sort(key=lambda x: x[0])
        self.compter("plans")
        return {"url": url, "total": len(res), "adresses": [{"url": u, "texte": t} for _, u, t in res[:limite]], "sources": sources}

    @staticmethod
    def _meme_site(u, ref, sous=False):
        a, b = ((urlsplit(x).hostname or "").lower().removeprefix("www.") for x in (u, ref))
        return a == b or (sous and (a.endswith("." + b) or b.endswith("." + a)))

    # ---------- recherche ----------
    async def chercher(self, q, nombre=10, langue="fr", periode="", genre="general", lire=0):
        q = str(q or "").strip()[:400]
        if not q: raise Refus("Recherche vide.")
        r, vus, rates = [], set(), []
        for page in (1, 2, 3):
            prm = {"q": q, "format": "json", "pageno": str(page), "language": langue or "auto", "categories": {"actualites": "news", "images": "images"}.get(genre, "general")}
            if periode in ("day", "week", "month", "year"): prm["time_range"] = periode
            try:
                async with self.interne.get(SEARX, params=prm) as x: j = await x.json(content_type=None)
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
                if not r: raise Refus("Le moteur de recherche n'a pas répondu. Réessayer dans une minute, ou vérifier l'adresse NCRAWL_SEARX.")
                break
            rates = [e[0] for e in j.get("unresponsive_engines", []) if e]
            for y in j.get("results", []):
                u = y.get("url") or ""
                if u.startswith("http") and u not in vus:
                    vus.add(u); r.append({"titre": (y.get("title") or "")[:200], "url": u, "extrait": (y.get("content") or "")[:400], "date": (y.get("publishedDate") or "")[:10], **({"image": y.get("img_src")} if genre == "images" else {})})
            if len(r) >= nombre or not j.get("results"): break
        r = r[:nombre]; self.compter("recherches")
        if lire:
            async def une(x):
                try:
                    async with asyncio.timeout(40): p = await self.lire(x["url"])
                    x["contenu"] = (p.get("markdown") or "")[:6000] or p.get("erreur", "")
                except (Refus, TimeoutError) as e: x["contenu"] = "non lu : " + (str(e) or "trop long")
            await asyncio.gather(*(une(x) for x in r[:min(int(lire), 5)]))
        return {"recherche": q, "resultats": r, "moteurs_muets": rates}

    # ---------- travaux en tâche de fond ----------
    def creer(self, genre, titre, params, urls):
        if self.db.execute("SELECT COUNT(*) FROM travaux WHERE etat='en cours'").fetchone()[0] >= 6: raise Refus("6 explorations tournent déjà. Attendre la fin de l'une d'elles ou en annuler une.")
        tid = hashlib.sha256(os.urandom(16)).hexdigest()[:10]; t = time.time()
        self.db.execute("INSERT INTO travaux VALUES(?,?,?,?,?,?,?,'')", (tid, genre, titre[:200], json.dumps(params), "en cours", t, t))
        self.db.executemany("INSERT OR IGNORE INTO file(travail,url,prof) VALUES(?,?,0)", [(tid, u) for u in urls])
        self.compter("explorations"); self._lancer(tid)
        return tid

    async def explorer(self, url, limite=30, profondeur=3, inclure="", exclure="", sous_domaines=False, plan=True, documents=True, rendu="auto"):
        url = m.normaliser(url)
        for x in (inclure, exclure):
            try: re.compile(x or "")
            except re.error: raise Refus("Filtre invalide : expression incorrecte.")
        rb = await self.robots(url)
        if not rb.permis(url): raise Refus("Le fichier robots.txt de ce site interdit cette page aux robots. Exploration refusée.")
        prm = dict(depart=url, limite=max(1, min(int(limite), 1000)), profondeur=max(0, min(int(profondeur), 10)), inclure=inclure or "", exclure=exclure or "", sous=bool(sous_domaines), docs=bool(documents), rendu=rendu)
        urls = [url]
        if plan and prm["limite"] > 1:
            try: urls += [x["url"] for x in (await self.plan(url, limite=5000, sous_domaines=sous_domaines))["adresses"] if self._retenu(x["url"], prm)]
            except Refus: pass
        return self.creer("exploration", url, prm, urls[:prm["limite"] * 3])

    def lot(self, urls, rendu="auto"):
        bons, faux = [], []
        for u in urls[:200]:
            try: bons.append(m.normaliser(u))
            except Refus: faux.append(u)
        if not bons: raise Refus("Aucune adresse valable dans la liste.")
        return self.creer("lot", f"{len(bons)} pages", {"limite": len(bons), "profondeur": 0, "rendu": rendu, "robots": False}, bons), faux

    def _retenu(self, u, p):
        c = urlsplit(u); chemin = c.path + ("?" + c.query if c.query else "")
        if not self._meme_site(u, p["depart"], p["sous"]) or BINAIRE.search(c.path) or (DOCS.search(c.path) and not p["docs"]): return False
        if p["inclure"] and not re.search(p["inclure"], chemin[:500]): return False
        if p["exclure"] and re.search(p["exclure"], chemin[:500]): return False
        return not re.search(r"/(wp-login|wp-admin|login|logout|signin|cart|panier|checkout|cdn-cgi)(/|$|\.)", c.path, re.I) and len(u) < 600

    def _lancer(self, tid):
        t = asyncio.create_task(self._mener(tid)); self.fond[tid] = t
        t.add_done_callback(lambda _: self.fond.pop(tid, None))

    def _etat(self, tid, etat, note=""): self.db.execute("UPDATE travaux SET etat=?, note=?, maj=? WHERE id=?", (etat, note, time.time(), tid))

    async def _mener(self, tid):
        t = self.db.execute("SELECT * FROM travaux WHERE id=?", (tid,)).fetchone(); p = json.loads(t["params"])
        actifs, fin = 0, time.time() + 3 * 3600

        def faits(): return self.db.execute("SELECT COUNT(*) FROM file WHERE travail=? AND etat IN ('fait','lecture')", (tid,)).fetchone()[0]

        async def ouvrier():
            nonlocal actifs
            while time.time() < fin and self.db.execute("SELECT etat FROM travaux WHERE id=?", (tid,)).fetchone()["etat"] == "en cours":
                x = self.db.execute("SELECT * FROM file WHERE travail=? AND etat='attente' ORDER BY prof, n LIMIT 1", (tid,)).fetchone() if faits() < p["limite"] else None
                if not x:
                    if not actifs: return
                    await asyncio.sleep(.4); continue
                self.db.execute("UPDATE file SET etat='lecture' WHERE n=?", (x["n"],)); actifs += 1
                try: await self._une(tid, x, p)
                except asyncio.CancelledError: raise
                except Exception as e:
                    self.db.execute("UPDATE file SET etat='erreur', erreur=?, le=? WHERE n=?", ((str(e) if isinstance(e, Refus) else "erreur de lecture")[:300], time.time(), x["n"]))
                    if not isinstance(e, Refus): print("travail:", type(e).__name__, str(e)[:200], flush=True)
                finally: actifs -= 1
                self.db.execute("UPDATE travaux SET maj=? WHERE id=?", (time.time(), tid))
        try:
            await asyncio.gather(*(ouvrier() for _ in range(3)))
            if self.db.execute("SELECT etat FROM travaux WHERE id=?", (tid,)).fetchone()["etat"] == "en cours":
                reste = self.db.execute("SELECT COUNT(*) FROM file WHERE travail=? AND etat='attente'", (tid,)).fetchone()[0]
                self._etat(tid, "terminé", f"limite de {p['limite']} pages atteinte, {reste} adresses connues non lues" if reste and t["genre"] == "exploration" else "")
        except asyncio.CancelledError: pass
        except Exception as e: self._etat(tid, "arrêté", "erreur interne"); print("travail:", type(e).__name__, str(e)[:200], flush=True)

    async def _une(self, tid, x, p):
        hote = urlsplit(x["url"]).hostname; delai = .7
        if p.get("robots", True):
            rb = await self.robots(x["url"])
            if not rb.permis(x["url"]): self.db.execute("UPDATE file SET etat='exclu', erreur='interdit par robots.txt', le=? WHERE n=?", (time.time(), x["n"])); return
            delai = max(delai, rb.delai)
        t = time.time(); quand = max(t, self.prochain.get(hote, 0)); self.prochain[hote] = quand + delai
        await asyncio.sleep(quand - t)
        async with self.fond_sem: r = await self.lire(x["url"], formats=("markdown", "liens"), rendu=p.get("rendu", "auto"), age_max=6 * 3600)
        if r.get("erreur"): self.db.execute("UPDATE file SET etat='erreur', erreur=?, statut=?, voie=?, le=? WHERE n=?", (r["erreur"], r.get("statut"), r["voie"], time.time(), x["n"])); return
        md = (r.get("markdown") or "")[:600_000]
        self.db.execute("UPDATE file SET etat='fait', titre=?, statut=?, voie=?, taille=?, md=?, le=? WHERE n=?", ((r.get("titre") or "")[:300], r.get("statut"), r["voie"], len(md), serre(md), time.time(), x["n"]))
        if x["prof"] < p["profondeur"]:
            neufs = []
            for l in r.get("liens", []):
                try: u = m.normaliser(l["url"])
                except Refus: continue
                if self._retenu(u, p): neufs.append((tid, u, x["prof"] + 1))
            if self.db.execute("SELECT COUNT(*) FROM file WHERE travail=?", (tid,)).fetchone()[0] < p["limite"] * 20:
                self.db.executemany("INSERT OR IGNORE INTO file(travail,url,prof) VALUES(?,?,?)", neufs[:400])

    def etat(self, tid):
        t = self.db.execute("SELECT * FROM travaux WHERE id=?", (str(tid),)).fetchone()
        if not t: raise Refus("Travail inconnu. Les résultats sont gardés 30 jours.")
        c = dict(self.db.execute("SELECT etat, COUNT(*) FROM file WHERE travail=? GROUP BY etat", (t["id"],)).fetchall())
        return {"id": t["id"], "genre": t["genre"], "titre": t["titre"], "etat": t["etat"], "note": t["note"], "cree": t["cree"], "maj": t["maj"], "limite": json.loads(t["params"])["limite"],
                "lues": c.get("fait", 0), "erreurs": c.get("erreur", 0), "exclues": c.get("exclu", 0), "en_attente": c.get("attente", 0) + c.get("lecture", 0)}

    def pages(self, tid, debut=0, nombre=20, motif="", contenu=True):
        l = self.db.execute("SELECT n,url,titre,statut,voie,taille,etat,erreur,md FROM file WHERE travail=? AND etat IN ('fait','erreur','exclu') ORDER BY etat='fait' DESC, n", (tid,)).fetchall()
        mots = [w.lower() for w in re.split(r"[\s,;]+", motif) if len(w) > 1]; r = []
        for x in l:
            d = {k: x[k] for k in ("url", "titre", "statut", "voie", "taille", "etat", "erreur")}
            if contenu or mots:
                t = ouvre(x["md"])
                if mots:
                    sans = re.sub(r"\]\([^)\s]*\)", "]", t)
                    bas = (x["titre"] + "\n" + t).lower()
                    if not all(w in bas for w in mots): continue
                    d["extraits"] = [re.sub(r"\s+", " ", sans[max(0, i - 160):i + 240]).strip() for w in mots for i in [sans.lower().find(w)] if i >= 0][:4]
                if contenu: d["markdown"] = t
            r.append(d)
        return {"total": len(r), "pages": r[debut:debut + nombre]}

    def annuler(self, tid):
        e = self.etat(tid)
        if e["etat"] == "en cours": self._etat(tid, "annulé", "arrêté à la demande")
        return self.etat(tid)

    async def attendre(self, tid, secondes):
        fin = time.time() + secondes
        while time.time() < fin:
            e = self.etat(tid)
            if e["etat"] != "en cours": return e
            await asyncio.sleep(.5)
        return self.etat(tid)

    # ---------- suivi des changements ----------
    async def comparer(self, url, **k):
        url = m.normaliser(url); r = await self.lire(url, age_max=0, **k)
        if r.get("erreur"): raise Refus(r["erreur"])
        md = r["markdown"]; h = hashlib.sha256(re.sub(r"\s+", " ", md).encode()).hexdigest(); t = time.time()
        a = self.db.execute("SELECT * FROM versions WHERE url=? ORDER BY le DESC LIMIT 1", (url,)).fetchone()
        if not a or a["sha"] != h: self.db.execute("INSERT INTO versions(url,le,sha,md) VALUES(?,?,?,?)", (url, t, h, serre(md)))
        o = {"url": url, "titre": r["titre"], "lu": t, "premiere": not a, "change": bool(a and a["sha"] != h), "avant": a["le"] if a else None, "plus": [], "moins": []}
        if o["change"]:
            propre = lambda x: [l.strip() for l in x.split("\n") if l.strip()]
            for l in difflib.unified_diff(propre(ouvre(a["md"])), propre(md), lineterm="", n=0):
                if l[:3] in ("+++", "---") or l[:2] == "@@": continue
                o["plus" if l[0] == "+" else "moins"].append(l[1:][:400])
        return o

    # ---------- pages reçues de l'extension ----------
    def recevoir(self, j):
        f, html = j.get("format"), j.get("html")
        if f not in ("NELVIS-DOM-4", "NELVIS-DOM-8") or not isinstance(html, str) or not 20 < len(html) <= 9_000_000: raise Refus("Page reçue invalide.")
        y = m.URL(str(j.get("url") or ""))
        if y.scheme not in ("http", "https") or not y.host: raise Refus("Adresse de la page reçue invalide.")
        s = m.soupe(html)
        titre = (str(j.get("titre") or "") or (s.title.get_text() if s.title else "") or y.host)[:300]
        rid, t = hashlib.sha256(os.urandom(16)).hexdigest()[:10], time.time()
        p = {"url": str(y.with_user(None))[:2000], "lu": t, "voie": "extension", "statut": 200, "html": html, "titre": titre,
             "notes": (["sélection seulement"] if j.get("selection") else []) + (["page très longue : reçue en partie"] if j.get("tronque") else [])}
        self.db.execute("INSERT INTO recus VALUES(?,?,?,?,?)", (rid, t, p["url"], titre, serre(json.dumps(p, ensure_ascii=False)))); self.compter("reçues")
        return {"id": rid, "titre": titre, "caracteres": len(m.presenter(p)["markdown"])}

    def recus(self, n=30): return [dict(x) for x in self.db.execute("SELECT id,le,url,titre,LENGTH(page) octets FROM recus ORDER BY le DESC LIMIT ?", (n,))]

    def recu(self, rid="", **k):
        x = self.db.execute("SELECT * FROM recus WHERE id=?", (rid,)).fetchone() if rid else self.db.execute("SELECT * FROM recus ORDER BY le DESC LIMIT 1").fetchone()
        if not x: raise Refus("Aucune page reçue" + (" avec ce numéro." if rid else " pour le moment."))
        return {"id": x["id"], **m.presenter(json.loads(ouvre(x["page"])), **k)}

    def oublier(self, rid): return self.db.execute("DELETE FROM recus WHERE id=?", (rid,)).rowcount

    def bilan(self):
        j = {}
        for x in self.db.execute("SELECT jour,genre,n FROM compteur WHERE jour>=? ORDER BY jour DESC", (time.strftime("%Y-%m-%d", time.localtime(time.time() - 30 * 86400)),)): j.setdefault(x["jour"], {})[x["genre"]] = x["n"]
        return j

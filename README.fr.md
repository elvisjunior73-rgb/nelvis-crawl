# NELVIS CRAWL

Donne le web à Claude et ChatGPT, depuis ton propre serveur. Lire une page, un PDF ou un site entier, chercher, extraire contacts et tableaux, photographier une page, suivre ses changements. Deux conteneurs (ce service et SearXNG), aucun crédit.

[English version](README.md)

## Ce qui le distingue

- **Prêt pour Claude et ChatGPT.** Le connecteur MCP avec connexion OAuth est inclus : une adresse à coller, un code à entrer.
- **Il lit ce que toi seul peux ouvrir.** Le bouton « Lire avec NELVIS » envoie à ton serveur la page que tu as devant toi, même derrière ton compte. Les champs de formulaire et les mots de passe ne sont jamais lus.
- **Fermé par défaut.** Tout demande ton code ou ta clé. Le réseau interne est inaccessible.
- **Léger.** Un service Python avec SQLite, et SearXNG pour la recherche.
- **Un robot correct.** Il se nomme, respecte robots.txt pour les explorations, va doucement et s'arrête quand un site refuse. Il ne résout aucun CAPTCHA.

## Installer

Il faut Docker et environ 3 Go de disque.

```sh
git clone https://github.com/elvisjunior73-rgb/nelvis-crawl && cd nelvis-crawl
./install.sh https://crawl.exemple.com
```

Le script affiche ton code d'accès et lance le service sur `127.0.0.1:8280`. Place devant un serveur HTTPS (Caddy ou nginx).

## Brancher l'assistant

Adresse : `https://crawl.exemple.com/mcp`, connexion OAuth.

- **Claude** : Paramètres, Connecteurs, Ajouter un connecteur personnalisé.
- **ChatGPT** (site web) : Plugins, bouton +, Ajouter un serveur MCP. OpenAI décide des abonnements qui y ont droit.

## Gratuit et payant

Tout ce dépôt est gratuit sous licence [AGPL-3.0](LICENSE). Si tu le modifies et que d'autres l'utilisent en ligne, tu dois partager tes changements. L'hébergement, la surveillance de pages avec alertes, les comptes d'équipe, l'assistance et la licence commerciale sont à part : voir [COMMERCIAL.md](COMMERCIAL.md).

La liste des outils, l'usage depuis du code et les limites sont dans la [version anglaise](README.md).

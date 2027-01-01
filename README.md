# NELVIS CRAWL

Give Claude and ChatGPT the web, from your own server. Read a page, a PDF or a whole site, search, extract contacts and tables, take screenshots, track changes. Two containers (this service and SearXNG), no credits.

[Version française](README.fr.md)

## Why this one

- **Ready for Claude and ChatGPT.** A remote MCP server with OAuth is built in: paste one address, sign in, done.
- **Reads what only you can open.** The "Lire avec NELVIS" button sends the page in front of you, even behind your login, to your server. Your assistant can then read it. Form fields and passwords are never read.
- **Closed by default.** Every route needs your access code or your key. Internal networks are unreachable, in the fast reader and in the browser.
- **Small.** One Python service with SQLite, plus SearXNG for search. No Redis, no queue server.
- **Honest crawler.** It names itself, obeys robots.txt when crawling, slows down, and stops when a site refuses. It does not solve CAPTCHAs or hide behind proxies.

## Install

You need Docker and about 3 GB of disk.

```sh
git clone https://github.com/elvisjunior73-rgb/nelvis-crawl && cd nelvis-crawl
./install.sh https://crawl.example.com     # your address, behind HTTPS
```

The script prints your access code and starts the service on `127.0.0.1:8280`. Put an HTTPS reverse proxy in front. With Caddy, two lines are enough:

```
crawl.example.com
reverse_proxy 127.0.0.1:8280
```

To try it on your own computer, run `./install.sh` without an address. Claude and ChatGPT need the HTTPS version.

## Connect your assistant

Address: `https://crawl.example.com/mcp`, sign-in: OAuth.

- **Claude**: Settings, Connectors, Add custom connector.
- **ChatGPT** (web): Plugins, the plus button, Add custom MCP server. OpenAI decides which plans can do this.

## Tools

| MCP tool | What it does |
| --- | --- |
| `crawl_lire` | Read a page or a document (PDF, Word, Excel, PowerPoint, CSV, JSON, feeds) as Markdown. Opens a real browser only when the page needs it |
| `crawl_chercher` | Search the web, and read the first results if asked |
| `crawl_plan_site` | List the addresses of a site |
| `crawl_explorer` | Crawl a site in the background, up to 1,000 pages |
| `crawl_lot` | Read up to 200 addresses |
| `crawl_resultats`, `crawl_annuler` | Get or stop a crawl, or find words in its pages |
| `crawl_extraire` | Tables, contacts, structured data, or your own CSS selectors, without AI |
| `crawl_capture` | Screenshot, desktop or phone, full page |
| `crawl_comparer` | What changed on a page since last time |
| `crawl_recus` | Pages you sent from your own browser |

## Use it from code

The main endpoints follow the shape of the Firecrawl v2 API (`/v2/scrape`, `/v2/search`, `/v2/map`, `/v2/crawl`, `/v2/batch/scrape`), so existing clients can often switch by changing the base address. AI-based formats such as `json` and `summary` are not supported. This project is not affiliated with Firecrawl and contains none of its code.

```sh
curl https://crawl.example.com/v2/scrape -H "Authorization: Bearer $NCRAWL_JETON" \
  -H "Content-Type: application/json" -d '{"url":"https://example.com"}'
```

## Limits

- One user per server.
- The interface and the tool descriptions are in French. Translations are welcome.
- Sites that refuse robots stay closed. Use the button for those.
- Cached pages are kept 3 days, crawls and received pages 30 days.

## Free and paid

Everything in this repository is free under the [AGPL-3.0](LICENSE). If you change it and let others use it over a network, you must share your changes. Hosting, page monitoring with alerts, team accounts, support and a commercial licence are separate: see [COMMERCIAL.md](COMMERCIAL.md).

You are responsible for what you read with it: respect the sites' terms, copyright and personal data law.

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Third-party software](NOTICE.md)

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="imgs/socminttoys-logo-light.png">
    <img src="imgs/socminttoys-logo.png" width="360" alt="SOCMINT Toys">
  </picture>
</p>
<p align="center"><code>#OSINTforGood</code></p>

SOCMINT Toys is a social media intelligence (SOCMINT) tool. Give it a username,
an e-mail, a domain, a hashtag or a profile URL. It checks 29 public sources at
the same time, links the accounts it finds, and builds one relationship graph,
one timeline and one report.

<p align="center"><img src="imgs/overview.png" alt="One search across every source"></p>

## Install

You need Linux or macOS, Python 3.11+ and git.

```shell
git clone https://github.com/osintcommunity/socminttoys
cd socminttoys
./socminttoys doctor
```

The first run creates a `.venv` in the folder and installs the requirements.
`doctor` then checks the packages, the tools, Tor and whether each source can be
reached from your network.

## Run

```shell
./socminttoys            # then open http://127.0.0.1:8000
./socminttoys --port 9000 --no-browser
```

Type a username, e-mail, domain, `#hashtag` or profile URL into the search box
and press Enter (or `/` from anywhere). Every source that accepts that kind of
input runs in parallel, and a live grid shows what was found, what is missing
and which sources need a key. From there, open the relationship graph, the
timeline, identity matching or the report.

**Docker**

```shell
docker compose up -d --build   # then open http://127.0.0.1:8000
```

## Sources

| Group | Sources |
|---|---|
| **Social networks** | X (Twitter) · Instagram · Bluesky · LinkedIn · YouTube · TikTok · Twitch · Kick · Snapchat · Reddit · Mastodon · Telegram · Discord · Steam |
| **Developer** | GitHub · GitLab · Stack Exchange · Hacker News · DEV · Medium |
| **Identity and archives** | Keybase · Gravatar · Wayback Machine · Linktree |
| **Games and learning** | Lichess · Chess.com · Duolingo |
| **Search and map** | Keyword search (Bluesky, Reddit, Mastodon) · Hashtag map |

Every module reads public data only, or an official API when you add a key.

## Example

**Relationship graph** of the OSINT Community's own accounts

<p align="center"><img src="imgs/graph.png" alt="Relationship graph"></p>

**Timeline**: posts, articles, archive captures and account events on one axis,
with an hour heatmap

<p align="center"><img src="imgs/timeline.png" alt="Timeline"></p>

**Module page**: profile, statistics, charts, findings and its own graph

<p align="center"><img src="imgs/module.png" alt="Lichess module"></p>

## Features

- **One search**: one input, every matching source, a live result grid.
- **Relationship graph**: all scans merged; shared e-mails, domains and usernames
  are linked automatically. Double-click a node to scan it.
- **Timeline**: activity of every account on one axis, hour overlap and hour
  similarity.
- **Identity matching**: a 0–100 "same person?" score for each pair of accounts,
  with the reasons.
- **Comparison**, **analyst marks**, **cases** and **monitoring** (scheduled
  rescans that record what changed).
- **Evidence integrity**: each raw result is hashed with SHA-256 when it is
  collected.
- **Exports**: HTML and PDF report, Excel, GraphML, GEXF, Maltego CSV, JSON.
- **Automatic Tor retry**: when a site blocks your connection (TikTok, Discord
  and others block some countries and data centres), the scan runs once more
  through Tor. It only needs a running Tor service (`sudo apt install tor`).

## API keys

Most sources work without a key. Open **Settings → API keys** to add the ones
you have. Keys stay on the server and are never sent back to the browser.

| Source | Key |
|---|---|
| YouTube | `YOUTUBE_API_KEY` (YouTube Data API v3) |
| X (Twitter) | `X_BEARER_TOKEN` |
| Instagram | `HIKERAPI_TOKEN` |
| Twitch | `TWITCH_CLIENT_ID`, `TWITCH_CLIENT_SECRET` |
| Reddit | `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET` (free "script" app) |
| Optional | Steam, Stack Exchange, Gravatar, GitLab, Google search, Flickr |

A source without its key shows **needs key** and a link to Settings. It never
shows sample data.

<p align="center"><img src="imgs/settings.png" alt="Settings"></p>

The web UI has no login, so keep it on localhost.

## Responsible use

Investigate only people and organisations you are authorised to. A matching
username does not prove that two accounts belong to the same person.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE), [NOTICE](NOTICE) and
[CREDITS](CREDITS.md).

## Contributors

<p>
  <a href="https://github.com/emrekybs"><img src="https://github.com/emrekybs.png" width="64" alt="emrekybs"></a>
  <a href="https://github.com/dogucyber"><img src="https://github.com/dogucyber.png" width="64" alt="dogucyber"></a>
</p>

[@emrekybs](https://github.com/emrekybs) · [@dogucyber](https://github.com/dogucyber)

---

<p align="center">
  <b>Powered by OSINT Community</b><br>
  <code>#OSINTforGood</code><br><br>
  <img src="imgs/osint-community.jpg" width="220" alt="OSINT Community"><br><br>
  <a href="https://www.linkedin.com/company/osintcommunity">LinkedIn</a> ·
  <a href="https://osint.community/">osint.community</a>
</p>

# AGENTS.md — bengt.no

Working rules for any AI assistant on this repository (Claude, ChatGPT, Gemini, Cursor). `CLAUDE.md` imports this file; edit only this one.

## What this is

Bengt Grønås's personal site and article archive. Hugo Extended 0.169.0 + Blowfish v3.11.0, Markdown page bundles in Git, GitHub Actions builds and uploads over FTPS to Gigahost. Norwegian at `/`, English at `/en/`. Git is the CMS: no database, no SaaS editor required.

## Where things are

| What | Where |
| --- | --- |
| Working copy on Bengt's PC | `E:\DATA\Dropbox (Personal)\HUGO\Sites\bengt.no` |
| Live site | `https://bengt.no/`, document root `/domains/bengt.no/public_html` on Gigahost (FTPS `ftp.bengt.no`, user `bengt`) |
| Draft preview (optional) | `https://preview.bengt.no/`, see `docs/preview.md` |
| Sister site with the same construct | `bgronas/slekt` (`slekt.bengt.no`) |

## Writing an article for Bengt

The normal flow. Bengt gives a topic, notes or a rough draft; the assistant does the rest.

1. Branch from `main`: `post/<slug>`.
2. Create the bundle `content/<no|en>/posts/<YYYY-MM-DD>-<slug>/index.md` (`./publish.sh new <slug> <no|en> --title "<title>"`, or copy `archetypes/posts/index.md`). Norwegian unless Bengt asks for English.
3. Write the text in Bengt's voice. Use the skills `voice-profile-bengt` and `personal-blog-writer` when they are available, then `anti-ai-writing-style` as the last pass. Technical posts: evidence first, sources at the end.
4. Fill the front matter yourself. Required to publish: `title`, `summary` (one or two sentences, at most 320 characters), 1–2 `categories` and at least one tag, both from `data/taxonomy-policy.yaml`. `description` (150–160 characters is ideal) and `keywords` are recommended, not required. Keep `auto_enrich: false`: the assistant writes the metadata, so no API call is billed.
5. A new tag or category goes into `data/taxonomy-policy.yaml` first, then run `./publish.sh cms-sync`.
6. Leave `draft: true`. Open a pull request with the article; the `Preview` workflow puts it on `preview.bengt.no` when that is switched on.
7. Only when Bengt says publish ("publiser", "kjør", "ut med den") in his own words: set `draft: false` (`./publish.sh ready <path>`), and merge. The Publish workflow deploys within a few minutes.

Images: put them in the bundle folder, reference them by file name, always with alt text. No remote images.

## Hard rules

- Nothing goes live without Bengt's explicit go-ahead for that article. A merge to `main` deploys.
- Never publish private details about Bengt's family, health or finances unless he wrote them himself for this article.
- Claims of fact carry a source. Mark what is assumed.
- Never edit files under `themes/`. Configure in `config/_default/` and override in `layouts/` and `assets/`.
- Never commit `.env`, tokens, passwords or keys. `ship` refuses most of them; don't bypass it.
- Upgrade Blowfish together with `bgronas/slekt`, and keep Hugo inside the theme's supported range.

## Commands

PowerShell or cmd in the working copy: `.\publish.cmd <command>`. Git Bash, Linux or a cloud session: `./publish.sh <command>`.

| Command | Does |
| --- | --- |
| `sync` | Pull `main`, theme and pinned tools. Run first on a new day |
| `new <slug> <no\|en> --title "<title>"` | New draft bundle |
| `preview` | Local preview with drafts at http://localhost:1313/ |
| `ready <index.md>` / `draft <index.md>` | Set or clear the publication gate |
| `check` | Validation plus a production build |
| `ship "<message>"` | Import, validate, commit and push to `main` (deploys) |
| `test` | Linters, type check and tests |
| `deploy --check` / `--dry-run` | Test the FTPS login, or show what would change |

`enrich`, `translate` and `social` call the Anthropic API with `ANTHROPIC_API_KEY` and are billed separately; use them only when Bengt asks.

## Site and design

- Colour scheme `assets/css/schemes/bengt.css`, layout and typography in `assets/css/custom.css`, tokens documented in `docs/design-system.md`. Roboto and Roboto Mono are self-hosted.
- Home page: `layouts/partials/home/custom.html`. Featured articles use `featured: true`.
- Site text lives in `i18n/nb.yaml` and `i18n/en.yaml`, the tagline in `config/_default/languages.*.toml`.

## Writing in the repo

- Repo docs in British English. Dates ISO `YYYY-MM-DD`.
- Conventional Commits (`feat:`, `fix:`, `docs:`, `chore:`, `post:` for an article).
- Short sentences.

## Map

| Path | Purpose |
| --- | --- |
| `content/<lang>/posts/` | Articles, one folder each |
| `inbox/<lang>/` | Rough Markdown from Pages CMS; `ship` and the workflow import it as drafts |
| `data/taxonomy-policy.yaml`, `data/automation-policy.yaml` | Allowed categories and tags; limits and automation switches |
| `scripts/` | Validation, import, enrichment, cards, deploy |
| `.github/workflows/` | `check.yml` (pull requests), `deploy.yml` (Publish on `main`), `preview.yml` (drafts to preview.bengt.no) |
| `docs/` | `editorial-workflow.md`, `operations.md`, `hosting.md`, `preview.md`, `design-system.md`, `decisions.md` |

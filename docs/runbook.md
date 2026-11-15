# Operator runbook

The short path from the delivered bundle to a live site and a daily routine. Each step links to the document with the detail.

## 1. Clean start (once per machine)

The repository is delivered as one Git bundle file with full history. Needs Git, Bash (Git Bash on Windows) and [uv](https://docs.astral.sh/uv/getting-started/installation/).

If an earlier attempt exists, set it aside first. Stop a running preview and close editors that have the folder open, then rename it:

```bash
cd ~/Dropbox/HUGO/Sites                 # the folder that holds the working copy
rm -rf bengt.no/.venv                   # optional: 10,000 regenerable files less to carry along
mv bengt.no bengt.no_OLD
```

Then:

```bash
git clone /path/to/bengt-no-site.bundle bengt.no      # the newest delivered bundle file
cd bengt.no
git remote set-url origin https://github.com/bgronas/bengt.no.git
./publish.sh setup          # locked dependencies, Hugo, the Blowfish submodule from GitHub, then doctor
./publish.sh preview        # http://localhost:1313/ once Hugo prints "Web Server is available"
```

Expected from `setup`: `doctor: 0 failure(s)`. Nothing has touched GitHub at this point.

On Windows use Git Bash for these commands, or `publish setup` and `publish preview` from cmd.exe or PowerShell. `setup` installs nothing system-wide.

Synced folders: a working copy holds more than 12,000 small files (`.venv/`, the theme, `.git/`). Prefer a folder outside Dropbox or OneDrive. If it stays in one, put the virtual environment elsewhere **before** `setup`: `export UV_PROJECT_ENVIRONMENT="$HOME/.venvs/bengt.no"` in `~/.bashrc`. Reasons: [operations.md](operations.md#working-copy-on-windows-and-in-synced-folders).

## 2. Activate (once)

Full detail and troubleshooting: [hosting.md](hosting.md). The site stays on the web host that serves `bengt.no` today; GitHub Actions uploads it there over FTPS. GitHub Pages is not used and DNS is not changed. `bgronas/bgronas.github.io` and `bgronas/test666` are not touched. Order:

1. In the Misshosting control panel, find the FTP details: the server's own host name, user, password, and the web folder of `bengt.no` as that user sees it. Preferably create an FTP account limited to that folder.
2. Copy `.env.example` to `.env`, fill in `DEPLOY_HOST`, `DEPLOY_USER`, `DEPLOY_PASSWORD`, `DEPLOY_REMOTE_DIR`, then run `./publish.sh deploy --check` and `./publish.sh deploy --dry-run`. Neither uploads anything.
3. Add the same four values as repository secrets: <https://github.com/bgronas/bengt.no/settings/secrets/actions>.
4. Back up the web folder with your FTP program, then delete the old site's files in it. Keep `.well-known/`, `cgi-bin/` and anything that is not part of the old site.
5. `git push origin main`. The Publish run builds the site and the job "Deploy to the web host" uploads it.
6. Check <https://bengt.no/> and an address that does not exist (the site's own 404 page should appear).
7. Later, when needed: secret `ANTHROPIC_API_KEY` for enrichment, translation and social drafts.
8. Optional, for browser editing: install the Pages CMS GitHub App on this repository only ([cms.md](cms.md)).

Steps 1 to 3 change nothing a visitor can see. Step 4 takes the old site down; do step 5 right after it.

## 3. Daily

```bash
./publish.sh new "my-post-slug" en        # or: no
./publish.sh preview
./publish.sh ship "Publish my post"
```

A new article is a draft. To publish it:

```bash
./publish.sh ready content/en/posts/<date>-my-post-slug/index.md
./publish.sh ship "Publish my post"
```

With `auto_enrich: true` (the default for new articles) the workflow fills in description, summary, keywords, categories and tags through the Anthropic API before it deploys. Without an API key, fill those fields yourself and set `auto_enrich: false`. Everything else: [editorial-workflow.md](editorial-workflow.md).

## 4. Social drafts

After each successful deployment: repository → **Actions** → latest **Publish** run → **Artifacts** → `social-drafts-<run id>`. One folder per newly published article with `linkedin.md`, `x.md` and `draft.json`. Kept 30 days. Nothing is posted anywhere.

Again for one article: `gh workflow run deploy.yml --ref main -f mode=social-only -f regenerate="https://bengt.no/en/posts/my-post-slug/"`.

## 5. When something fails

| Symptom | Go to |
|---|---|
| `ship` stops | [operations.md, "Blocked ship"](operations.md#blocked-ship) |
| Run fails at "Final production validation" | [operations.md, "Failed enrichment"](operations.md#failed-enrichment) |
| Run fails at "Commit generated changes" | [operations.md, "Blocked writeback"](operations.md#blocked-writeback) |
| Build or deploy job fails | [operations.md, "Failed deployment"](operations.md#failed-deployment) |
| "Site deployed; social drafts pending" | [operations.md, "Failed social generation"](operations.md#failed-social-generation) |
| Upload fails, login, 404 page, 500 error | [hosting.md, "Troubleshooting"](hosting.md#troubleshooting) |
| Anything local | `./publish.sh doctor` |

## 6. What has and has not been proven

Built and tested locally: [acceptance-report.md](acceptance-report.md). Not yet exercised, because they need your accounts: the first workflow run on GitHub, the first live Anthropic API call, the hosted Pages CMS, DNS and HTTPS.

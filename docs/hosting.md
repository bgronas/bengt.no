# One-time activation: GitHub and the web host

> **Update 2026-12-01:** bengt.no moved to Gigahost on 2026-11-30. FTPS host `ftp.bengt.no` (Gigahost serves a Let's Encrypt certificate for it by SNI; the server name `web1.gigahost.no` also works), port 21, user `bengt`, `DEPLOY_REMOTE_DIR=domains/bengt.no/public_html` (relative to the FTP home `/home/bengt`). The subdomain folders `slekt/` and `health/` inside it are in `deploy.protected_paths`. The Misshosting details below are history.

Author decision, 2026-11-15: `bengt.no` stays on the web host it is on today (Misshosting). GitHub Actions builds the site and uploads it there. GitHub Pages is not used. DNS is not changed.

What this document is based on: the upload was tested end to end against a local FTPS server (`tests/test_deploy.py`). **Nothing was run against Misshosting.** Three things about that host are ASSUMPTIONS until the first deployment proves them: that the account accepts FTP with TLS, that the server is Apache or LiteSpeed and reads `.htaccess`, and that the folder layout matches a standard cPanel account. The steps below are ordered so that each assumption is checked from your own machine before anything is uploaded.

No step here touches `bgronas/bgronas.github.io` or `bgronas/test666`.

## How deployment works

```mermaid
flowchart LR
  A[push to main] --> B[process] --> C[build public/] --> D[upload over FTPS] --> E[social drafts]
```

The `deploy` job runs `scripts/deploy_site.py`. Its rules:

- Only changed files are sent. A state file on the server (`.deploy-state.json`) lists what this tool uploaded, with hashes.
- It deletes only files in that list. A file it did not upload is never changed or deleted.
- Every file is written under a temporary name and renamed, so the web server never sees a half-written file.
- Assets first, HTML after, the homepage and the publication manifest last, the state file at the very end.
- An interrupted run leaves the old state file. The next run sends what is missing.
- The connection is encrypted and the server certificate is verified. Plain FTP is refused unless the policy file says otherwise.
- It never writes to or deletes from `.well-known/` and `cgi-bin/` (`deploy.protected_paths` in `data/automation-policy.yaml`).

Every HTML page carries the commit it was built from, so each deployment re-sends the HTML files. Stylesheets, scripts, fonts and images are sent only when they change.

## Order

1. Find the FTP details (step 1).
2. Test them from your machine (step 2).
3. Store them as GitHub secrets (step 3).
4. Back up and empty the web folder (step 4).
5. Deploy (step 5) and verify (step 6).

## 1. FTP details from the Misshosting control panel

You need four values. They are in the hosting control panel under the FTP accounts section.

| Value | What it is | Typical form (ASSUMPTION, cPanel) |
|---|---|---|
| `DEPLOY_HOST` | The **server's own host name**, as the control panel shows it for FTP. Not `ftp.bengt.no`: the TLS certificate must match the name | `sXX.misshosting.com` or similar |
| `DEPLOY_USER` | FTP user name | `user@bengt.no` for an extra FTP account |
| `DEPLOY_PASSWORD` | Its password | |
| `DEPLOY_REMOTE_DIR` | The folder the web server serves for `bengt.no`, **as this FTP user sees it** | `public_html` for the main account; `.` for an FTP account whose home is the web folder |

Recommended: create a separate FTP account for deployment whose home folder is the web folder of `bengt.no`. It can then reach nothing else on the account, and `DEPLOY_REMOTE_DIR` is `.`.

To find the right folder: log in with your usual FTP program using the same user. The folder where the current `index.html` of `bengt.no` lies is the one. Write its path relative to where the login lands.

## 2. Test from your machine

Nothing is uploaded in this step.

1. In the working copy, copy `.env.example` to `.env` and fill in the four `DEPLOY_` values. Put the password in single quotes. `.env` is ignored by Git and `ship` refuses to commit it.
2. Run:
   ```bash
   ./publish.sh deploy --check
   ```
   Expected: `deploy check: connected to <host>, encrypted (TLS); remote folder entered; no earlier deployment recorded`.
3. Run:
   ```bash
   ./publish.sh deploy --dry-run
   ```
   Expected: a list of `would-upload` lines and no `would-delete` lines. Nothing is changed on the server.

If step 2 fails, the message says which of the four values is wrong; see "Troubleshooting".

## 3. GitHub secrets

Web: <https://github.com/bgronas/bengt.no/settings/secrets/actions> → **New repository secret**, once for each of `DEPLOY_HOST`, `DEPLOY_USER`, `DEPLOY_PASSWORD`, `DEPLOY_REMOTE_DIR`. Names must match exactly.

Or with the GitHub CLI, without the values appearing in shell history:

```bash
for name in DEPLOY_HOST DEPLOY_USER DEPLOY_PASSWORD DEPLOY_REMOTE_DIR; do
  read -rs -p "$name: " value && printf '%s' "$value" | gh secret set "$name" --repo bgronas/bengt.no; echo; unset value
done
```

Optional: a port other than 21 goes into an Actions **variable** named `DEPLOY_PORT` (Variables tab on the same page).

`ANTHROPIC_API_KEY` is a fifth secret, needed only when an article asks for enrichment, translation or social drafts. Optional model override: variable `ANTHROPIC_MODEL`. API usage is billed to the key's account, separately from a Claude subscription.

GitHub Pages: leave it disabled (Settings → Pages → Source "Deploy from a branch", Branch "None"). Nothing in this repository uses it.

Actions permissions (Settings → Actions → General): actions must be allowed. The workflow requests `contents: write` in two jobs to commit generated files and to maintain the `automation-state` branch. INFERENCE from GitHub's documentation: the restricted default token permission is sufficient, because the jobs declare what they need. If "Commit generated changes" fails with HTTP 403, select the read and write option under "Workflow permissions" and re-run.

## 4. Back up and empty the web folder

The deployment adds the new site next to whatever is in the folder. It does not remove the old site, by design. To retire the old site, do this once, by hand:

1. Download the whole web folder with your FTP program as a backup.
2. Delete the old site's files and folders in it.
3. Keep `.well-known/` and `cgi-bin/` if they exist, and anything that belongs to another site or service on the account (for example folders of subdomains).

Between this step and the end of step 5 the domain shows an empty folder or a server error. Do step 5 right after.

## 5. Deploy

Bring the working copy to the version with the deploy job, then push:

```bash
cd ~/Dropbox/HUGO/Sites/bengt.no
git pull --ff-only /path/to/bengt-no-site.bundle main      # the newest delivered bundle
./publish.sh doctor                                       # expect 0 failures
git push origin main
```

The push starts the Publish workflow: <https://github.com/bgronas/bengt.no/actions/workflows/deploy.yml>. The job **Deploy to the web host** prints a summary: host, encrypted or not, files uploaded, deleted and unchanged. With no published articles the first deployment uploads about 45 files, under 1 MB (measured on the production build of 2026-11-15).

Later deployments need nothing from this document: `./publish.sh ship "message"`.

## 6. Verify

```bash
curl -sI https://bengt.no/ | head -n 12
curl -s https://bengt.no/publication-manifest.json | head -n 5
curl -s -o /dev/null -w "%{http_code}\n" https://bengt.no/this-page-does-not-exist
```

Expected: status 200 with `x-content-type-options: nosniff`; a manifest whose `content_commit` equals the commit of the run; `404` for the last command, and in a browser the site's own "not found" page.

HTTPS: the certificate and the redirect from `http://` to `https://` are settings of the web host, not of this repository. Check in the control panel that the domain has a certificate and that HTTPS is enforced.

## When the host has no FTPS

`deploy --check` then fails with "did not accept an encrypted FTP session". Options, best first:

1. Ask the host to enable FTP over TLS for the account, or use the host name that supports it.
2. If the account has SSH, say so: an rsync or SFTP transport can replace FTPS. It is not implemented.
3. Last resort: set `deploy.require_tls: false` in `data/automation-policy.yaml`. The password and the site then travel unencrypted from GitHub's runner to the host. `doctor` warns about it and every run summary says "NOT encrypted". Use a deployment-only FTP account with a password used nowhere else.

## Troubleshooting

| Symptom | Cause and action |
|---|---|
| "missing deployment settings: …" | A secret or `.env` value is absent or empty. Names are case-sensitive |
| "the TLS certificate of … could not be verified" | `DEPLOY_HOST` is an alias. Use the server's own host name from the control panel |
| "the server rejected the user name or password (530)" | Wrong user or password. An extra FTP account's user name often includes `@domain` |
| "the remote folder … does not exist or is not accessible" | `DEPLOY_REMOTE_DIR` is not relative to where this user lands after login. See step 1 |
| "did not accept an encrypted FTP session" | See "When the host has no FTPS" |
| "… failed after 4 attempts" (timeouts, connection reset) | The host blocks or throttles the connection. Re-run the failed job; if it persists, ask the host whether passive FTP from GitHub's address ranges is allowed |
| "the state file on the server is unreadable" | `.deploy-state.json` was edited or damaged. Nothing was changed. Delete that one file on the server and re-run: the run uploads everything again and deletes nothing |
| The whole site answers "500 Internal Server Error" after a deployment | The host rejects a directive in `.htaccess`. Reduce `static/.htaccess` to the single line `ErrorDocument 404 /404.html`, ship, and report which line the host's error log names |
| Unknown addresses show the host's own error page | The host ignores `.htaccess` or `ErrorDocument`. Set the 404 page to `/404.html` in the control panel |
| Old pages are still reachable | They are files of the previous site. Step 4 removes them |
| A deployment ran but the browser shows the old page | Browser or host cache. HTML is not cached by this repository's rules; reload without cache |
| "Site deployed; social drafts pending" | The site is fine. `docs/operations.md`, "Failed social generation" |

## References

- <https://cli.github.com/manual/gh_secret_set>
- <https://docs.python.org/3/library/ftplib.html#ftplib.FTP_TLS>

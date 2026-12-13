# Preview on preview.bengt.no

`.github/workflows/preview.yml` builds the site **with drafts and future articles** and uploads it to `preview.bengt.no`. It runs on every pull request from this repository and from the Actions tab (**Preview → Run workflow**). Production (`bengt.no`) is never touched by it.

It is off until it is switched on. While off, the job is skipped and the pull request still shows the normal `Check` result.

## Switch it on (once)

1. Gigahost control panel → **Domains** → add the subdomain `preview.bengt.no` with its own document root. Expected folder: `/domains/preview.bengt.no/public_html` (the same layout as `slekt.bengt.no`). Confirm it with a `test.txt` in the browser before step 3.
2. Turn on the Let's Encrypt certificate for the subdomain in the same panel.
3. GitHub → `bgronas/bengt.no` → **Settings → Secrets and variables → Actions → Variables**:
   - `PREVIEW_REMOTE_DIR` = `domains/preview.bengt.no/public_html` (relative to the FTP home, like `DEPLOY_REMOTE_DIR`)
   - `PREVIEW_ENABLED` = `true`
4. The FTP secrets (`DEPLOY_HOST`, `DEPLOY_USER`, `DEPLOY_PASSWORD`) are reused. No new secret is needed.

## What protects it

- Every page carries `<meta name="robots" content="noindex, nofollow">`, the server sends `X-Robots-Tag: noindex, nofollow`, and `robots.txt` disallows everything.
- The upload refuses any `PREVIEW_REMOTE_DIR` that does not contain `preview.bengt.no`, so a wrong variable cannot overwrite the live site.
- Pull requests from forks never receive the secrets.

Risk: drafts on the preview are readable by anyone who knows or guesses the address. Do not put anything there that must stay private. Password protection (`.htpasswd` in the Gigahost panel) can be added on the subdomain folder if needed; the uploader leaves files it did not upload alone.

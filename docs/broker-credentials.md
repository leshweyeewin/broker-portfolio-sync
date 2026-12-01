# Broker & service credentials — how to get them, and how to renew

Every credential is **user-provided** and read from env vars / `.env` (see
[`config/settings.py`](../config/settings.py)); nothing is committed
(`.gitignore` enforces it). This doc is the "where do I get this, and what do I
do when it stops working" reference. For the minimal run checklist see
[getting-started.md](getting-started.md); for deploy secrets see
[`DEPLOY.md`](../DEPLOY.md).

## TL;DR — what expires, and how often

| Credential | Expires? | Renew cadence | Symptom when stale |
|---|---|---|---|
| **Longbridge access token** (SDK) | **Yes — ≤ 90 days** | Every ~90 days | SDK error `401003 token expired` → Telegram "API error" alert |
| Longbridge MCP connector (OAuth) | Session can drop | Reconnect when it does | MCP calls fail in the Claude routine / app |
| Longbridge App Key / App Secret | No | Only if rotating | — |
| Tiger RSA keypair | No | Only if compromised | Tiger auth/signature errors |
| MooMoo OpenD login | Session expires | Re-login in OpenD (periodic / after 2FA) | MooMoo leg can't reach the gateway |
| Google service-account key | No (rotate ~yearly) | Good hygiene | Sheet auth errors |
| Telegram bot token | No (unless revoked) | Only if revoked | Alerts stop sending |
| GitHub PAT (optional) | Yes (if you set expiry) | Before expiry | Blog/pancherry auto-PR step fails |

> **The one that bites on a schedule is the Longbridge access token.** It is
> tracked automatically — see [Expiry reminders](#expiry-reminders-automatic) below.

### Expiry reminders (automatic)

Expiry **dates** (never secret values) live in
[`config/credential_expiry.json`](../config/credential_expiry.json). A daily
GitHub Action, [`.github/workflows/credential-expiry.yml`](../.github/workflows/credential-expiry.yml)
(09:00 SGT), runs `python -m alerting.credential_expiry` and:

- **≤ 14 days to expiry** → opens a GitHub issue **🔑 Credential renewal due**,
  assigned to you → **GitHub emails you**.
- **14 / 7 / 3 / 1 days, and daily once expired** → comments on that issue (another
  email) and, if the repo has `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` secrets,
  a Telegram ping.
- **After you renew** → bump the `expires` date in the JSON and push; the push
  triggers a re-check and the issue closes itself.

Setup notes:
- Email arrives only if GitHub → **Settings → Notifications** has email on for
  *Participating / assigned*. (Workflow failures also email you by default.)
- Optional Telegram from GitHub: repo **Settings → Secrets and variables →
  Actions → New repository secret** → add `TELEGRAM_BOT_TOKEN` and
  `TELEGRAM_CHAT_ID` (same values as your `.env`).
- Entries with `"expires": null` are listed as "not tracked" — fill in the Google
  key (creation date + 1 year) and the GitHub PAT (its expiry) when you know them.
- Run the check locally any time: `./.venv/Scripts/python.exe -m alerting.credential_expiry --no-telegram`.

---

## 1. Longbridge — OpenAPI SDK (used by the daily `run.py` sync)

Env vars: `LONGBRIDGE_APP_KEY`, `LONGBRIDGE_APP_SECRET`, `LONGBRIDGE_ACCESS_TOKEN`
→ [`adapters/longbridge.py`](../adapters/longbridge.py) via `Config.from_apikey(...)`.

**Where to get it (first time):**
1. Open the Longbridge app → **Me → Longbridge OpenAPI / Developers** (or the
   developer console at **open.longportapp.com**). Complete developer verification.
2. Create an app. You get a permanent **App Key** + **App Secret**.
3. Issue an **Access Token** for that app. This is the token that expires.
4. Put all three in `.env`:
   ```
   LONGBRIDGE_APP_KEY=...
   LONGBRIDGE_APP_SECRET=...
   LONGBRIDGE_ACCESS_TOKEN=...
   ```

**How to renew (the ≤90-day token):**
1. Back in the developer console, open your app → **refresh / re-issue the
   access token** (App Key and App Secret stay the same — only the token changes).
2. Update **`LONGBRIDGE_ACCESS_TOKEN`** in:
   - local `.env`, **and**
   - the deployment secret (Cloud Run / GitHub Actions — see `DEPLOY.md`).
3. Set the new expiry date (shown in the console when you issue the token) as
   `expires` for `longbridge_access_token` in
   [`config/credential_expiry.json`](../config/credential_expiry.json) and push —
   that resets the reminder.
4. Verify:
   ```bash
   ./.venv/Scripts/python.exe -m pytest tests/test_longbridge.py -q
   ```
   or a quick smoke test — a clean quote means the token is live again.

> This SDK token is **separate** from the Longbridge MCP connector in §2. Renewing
> one does not touch the other.

---

## 2. Longbridge — MCP connector (used by the Claude cloud routine & the app)

This is an **OAuth connector**, not API keys. It powers the 9pm pre-market brief
routine and any Longbridge calls inside Claude.

- **Set up / renew:** claude.ai → **Settings → Connectors → Longbridge** →
  sign in (OAuth). To fix a dropped session, click **Reconnect** there.
- No value goes in `.env`. The cloud routine inherits this connector automatically.
- Occasional transient "connection error" blips self-recover; only reconnect if
  it stays broken.

---

## 3. Tiger — OpenAPI SDK

Env vars: `TIGER_ID`, `TIGER_ACCOUNT`, `TIGER_PRIVATE_KEY` (inline PEM or file path).
Config file: [`tiger_openapi_config.properties`](../tiger_openapi_config.properties)
(`tiger_id`, `account`, `license`, `env`, `private_key_pk1/pk8`).

**Where to get it (first time):**
1. Go to the Tiger developer portal — **developer.itigerup.com** (sign in with
   your Tiger Trade / Tiger Brokers account).
2. **Generate an RSA keypair** locally (the portal shows the exact command).
   Keep the **private** key; it never leaves your machine.
3. **Upload the public key** to the developer portal.
4. Note your **`tiger_id`**, your **account number**, and set **`license`** to
   your entity (e.g. `TBSG` for Tiger Brokers Singapore).
5. Put the private key in `TIGER_PRIVATE_KEY` (inline PEM or a file path).

**How to renew / rotate:** the keypair **does not expire**. Rotate only if the
private key is exposed: generate a new keypair, upload the new public key,
replace `TIGER_PRIVATE_KEY`. `tiger_id` / `account` stay the same.

---

## 4. MooMoo / Futu — OpenD gateway (sidecar, no API key)

Env vars: `MOOMOO_HOST`, `MOOMOO_PORT`, `MOOMOO_SECURITY_FIRM` (`FUTUSG`),
`MOOMOO_TRD_ENV` (`REAL`), `MOOMOO_ACC_ID`, `MOOMOO_MARKETS`
→ [`config/settings.py`](../config/settings.py) `get_moomoo_settings()`.
Gateway setup: [`opend/README.md`](../opend/README.md).

**How it works:** there is **no API key**. You run **OpenD** — moomoo's local
gateway — and log in with your moomoo account. The adapter talks to OpenD over
`127.0.0.1:11111`; the broker login lives *inside* OpenD.

**Where to get it (first time):**
1. Download **OpenD** from the moomoo/Futu OpenAPI download page.
2. Launch it and **log in with your moomoo ID + password** (phone/2FA as prompted).
3. Confirm it's listening on port `11111` (or set `MOOMOO_PORT`).

**How to renew:** OpenD's **login session expires periodically** — just
**re-login in OpenD** (it may re-prompt for 2FA). Keep OpenD running and
authenticated whenever the sync runs. Nothing to rotate in `.env`.

---

## 5. Google Sheets — service account

Env vars: `PORTFOLIO_SPREADSHEET_ID`, and **one of**
`GOOGLE_SERVICE_ACCOUNT_JSON` (JSON string, for Cloud Run / CI) or
`GOOGLE_APPLICATION_CREDENTIALS` (path to the JSON file, for local dev)
→ [`config/settings.py`](../config/settings.py) `get_service_account_info()`.

**Where to get it (first time):**
1. **Google Cloud Console** → create/select a project → **enable the Google
   Sheets API**.
2. **IAM & Admin → Service Accounts → Create**. Then **Keys → Add key → JSON** —
   download the file. (`service-account.json` locally; gitignored.)
3. **Share the target Google Sheet** with the service-account email
   (`...@...iam.gserviceaccount.com`) as **Editor**.
4. `PORTFOLIO_SPREADSHEET_ID` is the `/d/<ID>/edit` segment of the Sheet URL.

**How to renew / rotate:** keys don't expire, but rotate yearly for hygiene:
create a **new JSON key**, swap it into the env/secret, then **delete the old
key** in the console. Re-share the sheet only if the service-account email changes.

---

## 6. Telegram — bot alerts

Env vars: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`
→ [`alerting/notify.py`](../alerting/notify.py).

**Where to get it (first time):**
1. In Telegram, message **@BotFather** → `/newbot` → follow prompts → copy the
   **bot token**.
2. Message your new bot once, then open
   `https://api.telegram.org/bot<TOKEN>/getUpdates` and read `chat.id`
   (or message **@userinfobot**). That's `TELEGRAM_CHAT_ID`.

**How to renew:** the token is permanent unless you `/revoke` it in BotFather
(then update `TELEGRAM_BOT_TOKEN` everywhere). The `chat_id` is stable.

> **Cloud routine note:** the 9pm brief routine posts to Telegram with `curl`, so
> its cloud environment must allow `api.telegram.org` under **Network access →
> Allowed domains**, and the bot token lives in the routine prompt (not `.env`).
> See [`skills/longbridge-scan/SCHEDULED_PROMPTS.md`](../skills/longbridge-scan/SCHEDULED_PROMPTS.md).

---

## 7. GitHub PAT — optional (blog / pancherry auto-PR)

Env vars: `GITHUB_TOKEN` (+ `BLOG_REPO` / `PANCHERRY_REPO_SLUG`). Fail-soft: if
unset, the GitHub step is skipped and the rest of the run is unaffected.

**Where to get it:** GitHub → **Settings → Developer settings → Personal access
tokens** → generate a token with **`repo`** scope.

**How to renew:** if you set an expiry, **regenerate before it lapses** and update
`GITHUB_TOKEN`. The auto-PR step just stops working when it's stale; the sync
itself is fine.

---

## Troubleshooting map

| You see… | It's… | Fix |
|---|---|---|
| Telegram alert: **"API error"** + SDK `401003 token expired` | Longbridge **access token** expired (§1) | Re-issue the token, update `LONGBRIDGE_ACCESS_TOKEN` |
| Longbridge calls fail **inside Claude** / the routine | MCP **connector** session (§2) | Reconnect in claude.ai → Connectors |
| Tiger signature / auth error | Tiger keypair mismatch (§3) | Confirm the uploaded public key matches `TIGER_PRIVATE_KEY` |
| MooMoo leg: connection refused to `127.0.0.1:11111` | OpenD down or logged out (§4) | Start OpenD and log in |
| Sheet write: permission denied | SA not shared / key rotated (§5) | Share sheet as Editor; check the JSON key |
| 9pm brief arrives by **push, not Telegram** | Egress blocks `api.telegram.org` (§6) | Add it to the routine env's Allowed domains |

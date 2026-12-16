<div align="center">
  <img src="static/logo.svg" alt="" width="64" height="64">
  <h1>MailRelay</h1>
  <p><strong>Self-hosted email auto-replies and forwarding over IMAP and SMTP</strong></p>
  <p>Preview rules before sending. Run on Windows, from source, or with Docker.</p>
  <p><a href="README.md">简体中文</a> · <strong>English</strong> · <a href="https://github.com/liuguowei4/auto-reply-email/releases/latest">Releases</a> · <a href="LICENSE">MIT</a></p>
</div>

MailRelay checks one or more inboxes for unread mail. A rule can send a reply, forward the message, or do both. Use it to announce a new contact address, set expectations after hours, or route selected inquiries to a colleague. The dashboard, rules and processing history run on your own computer or server.

**[Download for Windows x64](https://github.com/liuguowei4/auto-reply-email/releases/latest/download/MailRelay-Windows-x64.exe)** · [Try a simulation](#try-a-simulation) · [Connect an inbox](#connect-an-inbox-and-go-live) · [Rules and templates](#rules-and-templates) · [Source and Docker](#source-and-docker) · [Troubleshooting](#troubleshooting) · [API and development](#api-and-development)

## Windows quick start

1. Download **`MailRelay-Windows-x64.exe`** from [Releases](https://github.com/liuguowei4/auto-reply-email/releases/latest) and double-click it. The single executable includes its runtime. You can skip the source archives, Python, Node.js, Docker and `.env` setup.
2. Your default browser opens the dashboard, normally at [http://127.0.0.1:8080](http://127.0.0.1:8080/). If that port is busy, the launcher picks another one. Use the address shown in the launcher or click **Open dashboard**.
3. **Keep the launcher running and your computer awake and online.** You can minimize the launcher or close the browser tab. Exiting the launcher stops polling. For continuous operation, consider an always-on server.

The Windows executable is unsigned. Download it from this project's release page and follow your organization's software policy. Use it on a trusted personal computer. Desktop data lives in `%LOCALAPPDATA%\MailRelay\`, separate from source and Docker deployments.

The browser dashboard uses Simplified Chinese. The steps below pair English instructions with the exact labels to look for.

## Try a simulation

You can test a rule before connecting a mailbox. Global dry run is on by default, and new rules also start in dry run.

1. Open **Rules (规则配置) → New rule (新建规则)**. Name it `Inquiry receipt`. Select **All mailboxes (全部邮箱)** under **Scope (适用范围)** and enter `inquiry` in **Subject contains (主题包含)**.
2. Enable **Auto-reply (自动回复)**. Use `Received — {{subject}}` for **Reply subject (回复标题)** and `Hello {{sender_name}}, thanks for getting in touch.` for **Reply body (回复正文)**. Click **Preview reply (预览回复)** to check the layout.
3. Optionally enable **Forward (自动转发)** to `team@example.org`. Leave **Enabled (启用规则)** and **Dry run (演练模式)** checked. Click **Save rule (保存规则)**.
4. Go to **Simulate (模拟测试)**, select **Global rules only (仅测试全局规则)** and change **Subject (邮件主题)** to `Product inquiry`. Leave the sender name as Alex. Click **Run simulation (运行模拟)**. Try the different **Header presets (邮件头预设)** below.

| Header preset | Expected result for the example |
| --- | --- |
| Ordinary mail (普通来信) | The subject becomes “Received — Product inquiry”. The reply greets Alex. The forward preview appears if enabled. |
| Auto-reply (自动回复) or bulk (群发) | The guard skips the whole message and explains why. |
| Forwarding chain (转发链) | The reply still appears. MailRelay blocks the forward because the sample destination already appears in the chain. |

### Preview, dry run and live delivery

| Action | Input | Sends mail | Writes processing logs |
| --- | --- | --- | --- |
| Preview or simulate | Sample fields | No | No |
| Scan with global or rule dry run enabled | Real unread mail | No | Yes, including planned actions or skip reasons |
| Scan with both dry runs off | Real unread mail | Only after checks pass | Yes, one outcome per action |

**Enabling an account includes existing unread mail in INBOX.** MailRelay reads without marking messages as seen, but it records processed messages locally. Changing rules or going live does not replay mail already handled in dry run, skipped or left unmatched. Send a fresh message for each test.

## Connect an inbox and go live

1. **Prepare a mailbox.** Enable IMAP and SMTP with your provider. Obtain an app password or authorization code if required. MailRelay supports password-based authentication. OAuth-only accounts are currently unsupported.
2. **Test both connections.** Open **Accounts (邮箱账号) → Add mailbox (添加邮箱)**. Choose a preset for Gmail, QQ Mail, NetEase 163, Tencent Exmail or Alibaba Mail, or enter custom hosts and ports. Both protocols require SSL/TLS or STARTTLS with certificate checks. **Test connection (测试连接)** checks both logins without sending a message. Changing the address, host, port or encryption mode requires re-entering credentials.
3. **Run a real inbox test.** Save and enable the test account while global dry run is on. Send a new message containing `inquiry` in the subject from another address. Leave it unread and click **Check once (立即检查一次)**. Under **Logs (执行日志)**, filter by mailbox, outcome or keyword. Expect two `dry_run` entries if both actions pass.
4. **Check the scope.** Replace the example destination with an address authorized to receive this mail, or disable forwarding. Review existing unread messages, selected accounts, attachment options and other enabled rules. Edit the intended rule, clear **Dry run (演练模式)** and save.
5. **Turn off global dry run.** On Windows, click **Enable live sending** in the launcher and confirm. The setting persists across launches. For source and Docker, set `DRY_RUN=false` and restart as described below. Both global and rule dry run must be off for actual delivery.

To stop sending, click **Use dry run** in the launcher or disable the rule or mailbox. **Pause (暂停)** affects scheduled checks only. Manual checks still work, and restarting the service resumes scheduled polling. A message already in progress may finish sending.

## Rules and templates

**The first matching enabled rule wins.** Lower priority numbers run first, then lower rule IDs. Scope a rule to a particular account or all mailboxes. Leaving every condition empty matches all mail that passes the initial checks.

| Condition | How it works |
| --- | --- |
| Sender address and subject | Substring or regular expression, case-insensitive by default. Each regex search has a 50 ms timeout. |
| Body | Enter one keyword per line. A match on any line qualifies. Plain text takes precedence, with text extracted from HTML as a fallback. |
| Time window | Uses processing time in the configured time zone. Start inclusive, end exclusive. An overnight window such as `18:00` to `09:00` is valid. |

All configured conditions must hold. A rule can reply and forward the same message. Forwards always include a summary, with separate options for the body and attachments. Each rule supports one forwarding destination. Supply individual ASCII mailbox addresses.

### Compose a reply

Use a fixed subject or insert variables. Leave it empty to reuse the incoming subject, adding `Re:` only if missing. Custom subjects are used as written. Replies preserve threading references when available.

| Variable | Example or source |
| --- | --- |
| `{{sender_name}}` | Alex |
| `{{sender_email}}` | alex@example.org |
| `{{subject}}` | Product inquiry |
| `{{received_at}}` | Incoming Date header, falling back to current UTC if missing or invalid |

The editor supports bold, italics, underlining, lists, links and horizontal dividers. Paste or insert local PNG, JPEG or GIF images. Click an image to resize it to 1–640 pixels wide or remove it. Each rule allows up to eight images, 2 MiB each and 4 MiB combined. MailRelay embeds images using MIME Content-ID and supplies a plain-text alternative. Variables render as text, and pasted text loses external formatting.

### Cooldowns and loop prevention

- **One timer per receiving account and sender address.** With the default 24-hour cooldown, replying to Alex at 10 am prevents another automatic reply to Alex until 10 am the next day, even if the subject changes. Other senders and forwarding remain unaffected by that timer.
- **Adjust the interval.** Open **Settings (运行设置)** for the default or set **Reply cooldown (回复冷却期)** on a rule, from one minute to 365 days. Changes take effect on save. Rules share the last reply timestamp and apply the current rule's interval. Simulations and dry runs check the limits without consuming them.
- **Filter unwanted mail.** Guards inspect headers including `Auto-Submitted`, `X-Auto-Response-Suppress` and `Precedence`. They filter automated responses, bounces, mail from configured accounts, common system addresses and unsubscribe signals. Forwarding excludes the receiving account, original sender, recognized original recipients and addresses already in the forwarding chain.
- **Limit outbound volume.** Each account defaults to five attempts per rolling minute and 50 per rolling hour. A reply plus a forward costs two attempts. Actions over the limit are skipped and logged.

## Source and Docker

Download the [source](https://github.com/liuguowei4/auto-reply-email) and open the project root. Choose one method below. Run one instance and one Uvicorn worker per data directory. Both methods default to [http://127.0.0.1:8080](http://127.0.0.1:8080/).

### Run from source

Install Python 3.11+ with `venv` and `pip`. The first run creates `.venv` and downloads dependencies. The script repeats installation when the requirements file changes. The dashboard assets ship with the project, so there is no frontend build step.

| Platform | Start command |
| --- | --- |
| Windows PowerShell | `.\run.bat` or double-click the script |
| Linux / macOS | `sh run.sh` |

Stop with Ctrl+C. To choose an interpreter, set `PYTHON` before creating the virtual environment, for example `PYTHON=python3.12 sh run.sh`. With the environment ready, you can also run `.venv\Scripts\python.exe main.py` or `.venv/bin/python main.py`.

### Docker Compose

Install Docker and the Compose plugin, then run the following commands.

~~~sh
docker compose config --quiet
docker compose up -d --build
docker compose logs -f mailrelay
~~~

The container runs as a non-root user on port 8080. Compose publishes it using the host-side `HOST` and `PORT`, limited to loopback by default. The `mailrelay-data` volume mounts at `/app/data` and holds the database and key. Run `docker compose up -d` again after changing environment variables. Stop with `docker compose down`. Deleting the volume removes the data.

### Environment variables

Optionally copy [.env.example](.env.example) to `.env`. Source deployments give process environment variables precedence. Restart after editing. The Windows executable manages its own settings and does not load the project's `.env`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `HOST` / `PORT` | `127.0.0.1` / `8080` | Local listener or Compose host mapping |
| `DATA_DIR` | `./data` | Source deployment storage. Compose uses its own named volume. |
| `MASTER_KEY` | Empty | Fernet key. If absent, MailRelay generates `master.key` in the data directory. |
| `ADMIN_TOKEN` | Empty | Required for non-loopback listeners |
| `DRY_RUN` | `true` | Force all rules into dry run |
| `TIMEZONE` | `Asia/Shanghai` | Rule windows and daily metrics |
| `POLL_INTERVAL` / `MAIL_TIMEOUT` | 30 / 15 | Seconds between completed scans and timeout for mail connections and socket operations |
| `BATCH_SIZE` / `MAX_MESSAGE_MB` | 30 / 20 | Messages fetched per account per scan and size limit per message in MiB |
| `COOLDOWN_HOURS` | 24 | Initial interval. Rule overrides take priority over dashboard defaults, then environment settings. |
| `MAX_PER_MINUTE` / `MAX_PER_HOUR` | 5 / 50 | Rolling limits shared by replies and forwards for each account |
| `SENDER_WHITELIST` | Empty | Comma-separated exact addresses exempt only from system and marketing filters |

### Storage and backups

- MailRelay stores passwords and authorization codes as Fernet ciphertext in `mailrelay.sqlite3`. Rules, images, addresses, subjects and dry-run previews remain readable. Logs are retained until manually removed. Restrict access to the data directory and keep `.env`, keys, databases and real mail logs out of public repositories.
- Stop the service before copying the whole data directory. Back up the key separately and retain the original `MASTER_KEY` if set. Losing it prevents credential decryption. To generate your own key before first launch with dependencies installed, run `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
- Back up before upgrading. Startup adds missing columns to older databases. Existing plain-text templates retain their original contents until edited and saved in the rich editor. Reload the dashboard after updating. Deleting an account removes its scoped rules, deduplication records and cooldowns. Historical logs retain the mailbox address.
- For remote use, deploy from source or with Docker. Set a strong random `ADMIN_TOKEN` and use an HTTPS reverse proxy. Preserve the original Host, forward the correct scheme and limit trusted proxy sources. Use token protection on shared computers too.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Login fails | Check IMAP and SMTP access, the app password, hosts, ports and encryption modes. OAuth-only accounts are unsupported. |
| Connection works but no reply arrives | Check **Logs (执行日志)** and both dry-run settings. Send fresh, ordinary mail from another address and leave it unread. Previously processed or skipped mail is not replayed. |
| A conversation still has its old subject | Some mail clients group replies under the first subject. Open the individual reply to see its actual subject. |
| A forward is blocked | Check the sender, recipients and forwarding history. Aliases are not merged automatically, and upstream systems may rewrite headers. |
| Sending failed | Verify delivery with the provider or recipient before resending manually. SMTP can accept a message and disconnect before confirming. |

Deduplication uses the account, IMAP `UIDVALIDITY` and `UID`. Connection failures are retried on subsequent scans. To reduce duplicate delivery, the worker records a message before processing and reserves capacity before sending. After a crash or an uncertain SMTP result, claimed mail is not automatically retried. Existing reservations and reply cooldowns remain in effect. A change in `UIDVALIDITY` starts a new sequence. Create a new account entry when replacing a mailbox.

## API and development

See [OpenAPI JSON](http://127.0.0.1:8080/api/openapi.json) on the running instance. Adjust the port as needed. When an admin token is configured, send `Authorization: Bearer <token>`.

| Endpoint | Purpose |
| --- | --- |
| `GET /api/overview` | Polling state, daily and hourly totals, provider presets and limits |
| `PUT /api/settings/cooldown` | Set the default with `{"cooldown_minutes":30}`. Pass `null` as the field value to restore the environment default. |
| `POST /api/worker/{pause,resume,scan}` | Pause, resume or queue a scan. A concurrent scan request returns 409. |
| `GET/POST /api/accounts`, `GET/PUT/PATCH/DELETE /api/accounts/{id}` | Manage accounts and toggle polling |
| `POST /api/accounts/test` | Probe both connections. Use `?account_id=1` and a blank password to reuse credentials for unchanged connection settings. |
| `GET/POST /api/rules`, `GET/PUT/PATCH/DELETE /api/rules/{id}` | Manage rules. Add `?summary=true` to omit bodies and images. Both rule and account PATCH accept `{"enabled":false}`. |
| `POST /api/rules/preview`, `POST /api/rules/simulate` | Preview a draft or simulate stored rules without sending |
| `GET /api/logs` | Filter by `action`, `account_id` or `search` and paginate with `limit` and `offset` |

These Bash examples preview a draft without saving it and simulate the “Inquiry receipt” rule above.

~~~sh
curl -sS http://127.0.0.1:8080/api/rules/preview \
  -H 'Content-Type: application/json' \
  -d '{"reply_subject":"Received — {{subject}}","reply_format":"html","reply_template":"<b>Hello {{sender_name}}!</b>"}'

curl -sS http://127.0.0.1:8080/api/rules/simulate \
  -H 'Content-Type: application/json' \
  -d '{"sender_email":"alex@example.org","sender_name":"Alex","subject":"Product inquiry","headers":{}}'
~~~

Simulation returns `rule`, a message-wide `blocked` reason, per-action `outcomes` and the previews `reply_subject`, `reply`, `reply_html` and `forward`. Pass `account_id` to include that account's rules and history. Omit it to test global rules only. To test suppression, set `headers` to `{"Auto-Submitted":"auto-replied"}`.

Rules accept `cooldown_minutes` as an integer or `null` to inherit the default. `reply_subject` accepts one line up to 300 characters. `reply_format` accepts `text` or `html`. Use embedded data URLs such as `data:image/png;base64,...` in `reply_template`. HTML and text outside images are limited to 64 KiB.

### Project structure and tests

~~~text
desktop.py    Windows launcher
main.py       FastAPI, access controls and background task lifecycle
config/       Environment, provider presets and the Fernet key
storage/      SQLite schema, migrations and transactions
mailer/       Standard library IMAP / SMTP, MIME parsing and rich content
engine/       Scheduling, loop prevention, matching and delivery
api/          Accounts, rules, simulation, logs and settings
static/       Vanilla JavaScript, Tailwind CSS and Lucide icons
tests/        Offline unit and integration tests
~~~

Run these commands in the source environment. On Windows, replace `.venv/bin/python` with `.venv\Scripts\python.exe`. Tests use temporary SQLite databases, mail mocks and in-process ASGI requests. No mailbox credentials are needed.

~~~sh
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m unittest discover -v
.venv/bin/python -m unittest tests.test_worker tests.test_mailer -v
~~~

Regenerate assets only when changing Tailwind classes or adding icons. Update the [icon list](scripts/assets.cjs) as needed, then run the following commands.

~~~sh
npm install --prefix .tools --no-save --ignore-scripts tailwindcss@3.4.17 lucide@0.468.0
node scripts/assets.cjs
~~~

### Build the Windows executable

Skip this step if you use the prebuilt executable. On Windows x64, install the full 64-bit CPython 3.12 distribution with Tcl/Tk and the `py` launcher. From the project root, run these PowerShell commands to create a dedicated build environment and package the app.

~~~powershell
py -3.12 -m venv .venv-build
.\.venv-build\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv-build\Scripts\python.exe scripts\build_windows.py
~~~

The [build script](scripts/build_windows.py) creates `dist\MailRelay-Windows-x64.exe` and automatically runs it with `--smoke-test`. This offline check uses a temporary data directory to verify launcher startup, dashboard assets and the default dry-run mode. Once the check passes, the script writes the SHA-256 checksum to `dist\SHA256SUMS.txt`.

## License

[MIT](LICENSE) · [Tailwind CSS license](static/LICENSE-tailwindcss.txt) · [Lucide license](static/LICENSE-lucide.txt)

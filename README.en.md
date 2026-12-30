<div align="center">
  <img src="static/logo.svg" alt="" width="64" height="64">
  <h1>MailRelay</h1>
  <p><strong>Self-hosted email auto-replies and forwarding over IMAP and SMTP</strong></p>
  <p>Preview rules before sending. Run on Windows, from source, or with Docker.</p>
  <p><a href="README.md">简体中文</a> · <strong>English</strong> · <a href="https://github.com/liuguowei4/MailRelay/releases/latest">Releases</a> · <a href="RELEASE_NOTES.md">v1.4.0 release notes</a> · <a href="LICENSE">MIT</a></p>
</div>

MailRelay checks multiple inboxes in parallel. By default it checks unread mail. You can also include new arrivals you have already read. A rule can send a reply, forward the message, or do both. Use it to announce a new contact address, set expectations after hours, or route selected inquiries to a colleague. The dashboard, rules and processing history run on your own computer or server.

**[Download for Windows x64](https://github.com/liuguowei4/MailRelay/releases/latest/download/MailRelay-Windows-x64.exe)** · [Try a simulation](#try-a-simulation) · [Connect an inbox](#connect-an-inbox-and-go-live) · [Rules and templates](#rules-and-templates) · [Protection](#protection) · [Failure center](#alerts-and-the-failure-center) · [Analytics and logs](#analytics-and-logs) · [Backups and upgrades](#backups-and-upgrades) · [Source and Docker](#source-and-docker) · [Troubleshooting](#troubleshooting) · [API and development](#api-and-development)

## Windows quick start

1. Download **`MailRelay-Windows-x64.exe`** from [Releases](https://github.com/liuguowei4/MailRelay/releases/latest) and double-click it. The single executable includes its runtime. You can skip the source archives, Python, Node.js, Docker and `.env` setup.
2. Your default browser opens the dashboard, normally at [http://127.0.0.1:8080](http://127.0.0.1:8080/). If that port is busy, the launcher picks another one. Use the address shown in the launcher or click **Open dashboard**.
3. **Closing the launcher normally leaves MailRelay running in the system tray.** Keep your computer awake and online. Double-click the tray icon to open the dashboard. Right-click for **Show launcher**, **Pause polling**, **Resume polling** or **Quit**. To stop the app, choose **Quit** in the tray or launcher. If the tray is unavailable, the launcher warns you that closing the window stops polling.

**Start at sign-in** is off by default. Move the executable to a permanent location before checking this option in the launcher. The next time the current Windows user signs in, MailRelay starts quietly with `--tray` and resumes the previous dry-run or live mode. Clear the checkbox before moving or deleting the executable.

Windows tray notifications report mailbox problems and recoveries without displaying email addresses or message content. Open **Logs → Failure center** to see affected mailboxes and recommended actions.

The Windows executable is unsigned. Download it from this project's release page. To verify it before opening, run `Get-FileHash .\MailRelay-Windows-x64.exe -Algorithm SHA256` in PowerShell and compare the hash with `SHA256SUMS.txt` from the same release. Use it on a trusted personal computer. Desktop data lives in `%LOCALAPPDATA%\MailRelay\`, separate from source and Docker deployments.

## Try a simulation

**Switch to English.** The dashboard defaults to Simplified Chinese (简体中文). Click the language icon next to the settings gear in the upper right and choose **English**. Your browser remembers this choice for the current site. Only the interface and built-in examples change. Your saved templates, email and other data stay intact.

You can test a rule before connecting a mailbox. Global dry run is on by default, and new rules also start in dry run.

1. Open **Rules → New rule**. Name it `Inquiry receipt`. Select **All mailboxes** under **Scope** and enter `inquiry` in **Subject contains**.
2. Enable **Auto-reply**. Open **Template library**, choose **Receipt confirmation** under **Built-in · English** and click **Use template**. If you already have a draft, review the replacement prompt. Click **Preview reply** to check the subject and layout.
3. Optionally enable **Forward** to `team@example.org`. Leave **Enabled** and **Dry run** checked. Click **Save rule**.
4. Go to **Simulate**, select **Global rules only** and keep the sample subject `Product inquiry` and sender name `Alex`. Click **Run simulation**. Try the different **Header presets** below.

| Header preset | Expected result for the example |
| --- | --- |
| Ordinary mail | The subject becomes “We received your message · Product inquiry”. The reply greets Alex. The forward preview appears if enabled. |
| Auto-reply or Bulk | The guard skips the whole message and explains why. |
| Forwarding chain | The reply still appears. MailRelay blocks the forward because the sample destination already appears in the chain. |

### Preview, dry run and live delivery

| Action | Input | Sends mail | Writes processing logs |
| --- | --- | --- | --- |
| Preview or simulate | Sample fields | No | No |
| Scan with global or rule dry run enabled | Incoming mail in scope | No | Yes, including planned actions or skip reasons |
| Scan with both dry runs off | Incoming mail in scope | Only after checks pass | Yes, one outcome per action |

**New mailboxes default to unread mail arriving after the first successful sync.** Open **Accounts → Add mailbox** or edit a mailbox to choose its scope. Upgrades preserve existing choices.

| Selection | Messages included |
| --- | --- |
| New mail only (recommended) | The first sync skips mail already in INBOX. Subsequent scans process new messages that are still unread. |
| Include new messages already marked as read | Requires **New mail only**. Each time you turn this on, the **next successful sync** sets a new starting point and skips existing mail. Future arrivals still in INBOX are checked even if you opened them on your phone first. |
| Clear New mail only | This also turns off processing read messages. All unprocessed unread messages become eligible, including older mail. Live mode may send many messages. |

MailRelay reads messages without marking them as seen. Switching to live mode, widening the scope or editing rules does not replay messages already recorded as dry runs, skipped or unmatched.

**Test read messages.** Enable the option and save. Click **Check once** and wait until the first sync completes. Keep global dry run on and pause scheduled checks. Send a matching message from another account, read it on your phone, then run a manual check. Verify the dry-run entry in **Logs** and resume polling. Messages moved out of INBOX or deleted before the scan are unavailable.

**Multiple mailboxes.** Open **Settings** to see **Parallel mailbox checks**. By default, up to three mailboxes run concurrently. Other mailboxes can continue while one waits for a connection. Each mailbox still processes one message at a time.

## Connect an inbox and go live

1. **Prepare a mailbox.** Enable IMAP and SMTP with your provider. Obtain an app password or authorization code if required. MailRelay supports password-based authentication. OAuth-only accounts are currently unsupported.
2. **Test both connections.** Open **Accounts → Add mailbox**. Choose a preset for Gmail, QQ Mail, NetEase 163, Tencent Exmail or Alibaba Mail, or enter custom hosts and ports. Both protocols require SSL/TLS or STARTTLS with certificate checks. **Test connection** checks both logins without sending a message. Changing the address, host, port or encryption mode requires re-entering credentials.
3. **Wait for the first sync.** Leave global dry run and **New mail only (recommended)** on. Enable the account and click **Save mailbox**. Click **Check once** and wait for **New mail only · Awaiting first sync** to change to **New mail only**. Testing the connection alone does not sync the inbox.
4. **Run a real inbox test.** Send a new message containing `inquiry` in the subject from another address. Leave it unread and click **Check once** again. In **Analytics**, select the **Dry run** card to open the matching logs. Expect two entries for this message if both actions pass. Open each entry to check the reply preview and forwarding address.
5. **Check the scope.** Replace the example destination with an address authorized to receive this mail, or disable forwarding. Review reply content, selected accounts, schedules, sender lists, attachment options and other enabled rules. Edit the intended rule, clear **Dry run** and save.

### Turn off global dry run

Both global and rule dry run must be off for actual delivery.

**For source and Docker**, set `DRY_RUN=false` in `.env` and restart as described below. Each mailbox keeps its own scope and sync starting point.

**For the Windows executable**, click **Enable live sending** in the launcher. The **Before going live** dialog shows enabled mailbox and rule counts, how many rules can reply or forward, and an estimate of unprocessed unread messages at the last check. It includes older mail and shows a lower bound if any mailbox lacks a count. Actual deliveries depend on your rules and safeguards.

The Windows confirmation applies to **all existing mailboxes, including disabled ones**, and persists across restarts. Both options preserve deduplication records. The unread estimate excludes read messages.

| Option in the launcher | What happens next |
| --- | --- |
| New mail after the next successful sync (recommended, default) | Each mailbox gets a fresh starting point and keeps its preference for including read mail. Run a check and wait for a successful sync before sending a new test message. |
| Unread only, including backlog | This turns off processing read mail for all mailboxes. The next scan can process older unread messages that MailRelay has never handled. Review the inbox first, as this can trigger many deliveries. |

Select **I checked reply content and forwarding destinations** and click **Enable**.

To stop sending, click **Use dry run** in the launcher or disable the rule or mailbox. **Pause** affects scheduled checks only. Manual checks still work, and restarting the service resumes scheduled polling. A message already in progress may finish sending.

## Rules and templates

**The first matching enabled rule wins.** Lower priority numbers run first, then lower rule IDs. Scope a rule to a particular account or all mailboxes. Leaving every condition empty matches all mail that passes the initial checks.

**Review rule order.** Before saving an enabled rule or turning one on, the dashboard compares mailbox scope, dates, weekdays, hours and message conditions. It identifies rules that completely cover another rule and conditions that may overlap. Select **Cancel** to make changes or proceed with **Save anyway** or **Enable anyway** to keep the order. For example, a priority 1 catch-all always wins over a priority 2 rule for quotes, even if the catch-all is in dry run. Put the specific rule first and test it in **Simulate**.

This advisory check covers common cases such as identical or nested keywords and identical regular expressions. Different keywords or regular expressions can still match the same message. Priorities never change automatically.

| Condition | How it works |
| --- | --- |
| Sender address and subject | Substring or regular expression, case-insensitive by default. Each regex search has a 50 ms timeout. |
| Body | Enter one keyword per line. A match on any line qualifies. Plain text takes precedence, with text extracted from HTML as a fallback. |
| Schedule | Dates, weekdays and hours use the local processing time in your configured time zone, which defaults to `Asia/Shanghai`. |

All configured conditions must hold. A rule can reply and forward the same message. Forwards always include a summary, with separate options for the body and attachments. Each rule supports one forwarding destination. Supply individual ASCII mailbox addresses.

### Schedule

Expand **Schedule** just below **Conditions** in the rule editor. Leave it empty to run at any time. MailRelay checks the schedule when processing a message. It never holds a message for the next matching time window.

- **Dates** include both endpoints. Set either date on its own for an open-ended range. For **weekdays**, choose individual days or select **Every day**, **Mon–Fri** or **Weekends**. The Monday–Friday setting includes public holidays that fall on weekdays.
- **Hours** require both a start and an end. The start is inclusive and the end is exclusive. Overnight windows belong to the day they start. For example, select Friday and set `18:00` to `09:00`. Saturday at `08:59` still qualifies, even when Friday is the last date in the range. Saturday at `09:00` falls outside the window.

Save the rule and test both times under **Simulate → Simulation time (optional)** in the displayed time zone. Leave the field blank to use the current time. A custom time affects rule matching and the preview’s `{{received_at}}` value. Cooldowns and sending limits still use the real clock.

### Template library

1. In a new or existing rule, open **Auto-reply → Template library**. Each language has four built-in templates for receipt confirmation, after-hours replies, out-of-office notices and changes of address. You can choose either language directly. **New email address** prompts you for the replacement address.
2. Check the preview, click **Use template**, edit the subject, body or images and click **Save rule**. Applying a template copies only the reply content. The account, conditions, forwarding destination, cooldown and dry-run setting stay unchanged. For after-hours and out-of-office replies, set the schedule separately.
3. Select **Save as template** and give your reply a unique name to reuse it in another rule. Under **Template library → My templates**, you can rename or delete a template or select **Update from draft** to replace its contents. Saved rules keep their own copies.

### Compose a reply

Use a fixed subject or insert variables. Leave it empty to reuse the incoming subject, adding `Re:` only if missing. Custom subjects are used as written. Replies preserve threading references when available.

| Variable | Example or source |
| --- | --- |
| `{{sender_name}}` | Alex |
| `{{sender_email}}` | alex@example.org |
| `{{subject}}` | Product inquiry |
| `{{received_at}}` | Incoming Date header, falling back to current UTC if missing or invalid |

The editor supports bold, italics, underlining, lists, links and horizontal dividers. Paste or insert local PNG, JPEG or GIF images. Click an image to resize it to 1–640 pixels wide or remove it. Each reply or template allows up to eight images, 2 MiB each and 4 MiB combined. MailRelay embeds images using MIME Content-ID and supplies a plain-text alternative. Variables render as text, and pasted text loses external formatting.

## Protection

### Block or allow senders

Open **Protection**, click **Add** on the appropriate list and enter a full address such as `alex@example.org` or a domain such as `@example.org`. Lists apply to all receiving accounts. Matching ignores case and requires an exact address or domain. An entry for `@example.org` excludes `@sales.example.org`. Check which senders a change affects before removing an entry.

- **Blocked senders** receive no automatic replies and their messages are never forwarded. Blocks take priority if an address and its domain match opposite lists. Each entry can appear only once.
- **Allowed senders** bypass only the system address and marketing filters. MailRelay still checks for mail from its own accounts, automatic response headers, bounces, forwarding loops, cooldowns and sending limits. Addresses from `SENDER_WHITELIST` are read-only. Edit the environment and restart to change them.

In **Simulate**, try ordinary mail from a listed sender, then switch to the auto-reply header preset to check why the guard skips a message. Simulations use your current lists.

### Cooldowns and loop prevention

- **One timer per receiving account and sender address.** With the default 24-hour cooldown, replying to Alex at 10 am prevents another automatic reply to Alex until 10 am the next day, even if the subject changes. Other senders and forwarding remain unaffected by that timer.
- **Adjust the interval.** Open **Settings** for the default or set **Reply cooldown** on a rule, from one minute to 365 days. Changes take effect on save. Rules share the last reply timestamp and apply the current rule's interval. Simulations and dry runs check the limits without consuming them.
- **Inspect and clear a cooldown.** Open **Protection → Active cooldowns** and filter by mailbox or sender. Select a rule to see the time left under its mailbox scope and interval. All rules share the last reply time, including attempts with unconfirmed delivery. Click **Clear** and confirm to remove that shared record for this mailbox and sender. Sending limits remain in place and older messages are never replayed.
- **Filter unwanted mail.** Guards inspect headers including `Auto-Submitted`, `X-Auto-Response-Suppress` and `Precedence`. They filter automated responses, bounces, mail from configured accounts, common system addresses and unsubscribe signals. Forwarding excludes the receiving account, original sender, recognized original recipients and addresses already in the forwarding chain.
- **Limit outbound volume.** Each account defaults to five attempts per rolling minute and 50 per rolling hour. A reply plus a forward costs two attempts. Actions over the limit are skipped and logged.

## Alerts and the failure center

The dashboard tracks incoming and outgoing mail separately for each account. Sign-in and sending failures trigger an immediate alert. Other inbox errors trigger an alert after three consecutive failures. Repeated alerts for the same incident are grouped. A successful inbox check clears the inbox alert. Testing saved credentials successfully can clear a sign-in alert. Other sending issues need a successful submission to confirm recovery.

**Recovery does not resend mail.** Active incidents and the latest 20 recoveries stay in memory until restart. The log retention policy controls how long execution records remain available.

1. Follow the alert on the dashboard or open **Logs → Failure center**. Filter by mailbox and status to review the cause, recommended action and recipient.
2. For **Not sent**, resolve the issue first. In live mode, select **Review and retry**. Check the mailbox, subject, rule and recipient, tick the confirmation box and click **Confirm retry**. This sends real mail even when scheduled checks are paused. A retry covers only the selected action, so a failed forward can be retried independently of a successful reply.
3. For **Delivery uncertain**, the server may already have accepted the message. Retries are blocked. Check the provider’s delivery records. **Retried** indicates an attempt was made. Check the subsequent log entry for the result. **Other failures** covers polling, processing and older records without a delivery receipt. These have no retry option.

Retries require an enabled mailbox, the original message in INBOX, the same recipient and an unchanged rule that still matches first. MailRelay rechecks the original message, dry-run settings, loop protection, cooldowns and sending limits. A confirmed unsent reply can replace its own cooldown reservation if the cooldown setting is unchanged. Each retry still consumes another sending slot. If the connection drops after confirmation, refresh and check the logs before taking further action.

## Analytics and logs

### Find the entries behind a count

1. In **Analytics**, choose the last 7, 30 or 90 days or set custom dates (up to 90 days inclusive). You can limit the view to one mailbox. **Daily activity** shows all outcomes or just replies, forwards, dry runs, skips or failures. Below the chart are the top five rules, senders, mailboxes, reasons for skips and reasons for failures.
2. Select a count, day or ranking to open **Logs** with the corresponding filters. Combine dates, outcome, mailbox, exact rule name and exact sender address, or search for text in addresses, subjects, rules and details. Click **Search** after editing text or dates. Each page shows up to 25 entries. Open a row to view or copy its details.
3. For example, select **Auto-reply cooldown** under **Reasons for skips**, enter a sender address and click **Search**. Check the details for the time left on the cooldown at each skipped reply.

**How counts work.** MailRelay groups entries by the calendar day they were logged in the service's `TIMEZONE`. A reply and a forward for one message count as two entries. Failures such as connection errors during a mailbox check also count. Today's reply and forward totals at the top include only successful live sends. Inbox dry runs generate logs. Simulations and template previews do not. Rankings use the rule name and email addresses recorded at the time. Rules with identical names count together. Renaming a rule preserves its old name in past entries.

### Export CSV

Apply your filters in **Logs**, then select **Export CSV**. The download includes **all pages** matching your filters at export time.

- **Private (recommended)** keeps the time, outcome and substitute IDs for mailboxes, senders and rules (such as `M1`, `S1` and `R1`). IDs are assigned separately in each export. Subjects and details are omitted.
- **Full** includes actual email addresses, rule names, subjects and original details, which may contain dry-run replies. The dashboard requires confirmation before download. Keep these files private.
- Files use UTF-8 with a BOM. To reduce the risk of spreadsheet formulas running, MailRelay prefixes a single quote when the first significant character is `=`, `+`, `-`, `@` or a full-width equivalent. Each export is limited to **50,000 entries and 32 MiB**. Exceeding either limit cancels the download. Export smaller date ranges separately.

### Log retention

**Automatic cleanup is off by default. Cleanup permanently deletes old entries across all mailboxes regardless of your filters.** Export anything you want to keep, then open **Logs → Log retention**.

1. Select **One-time cleanup** or **Set automatic cleanup**. Choose 7 to 3,650 calendar days, including today. Keeping seven days preserves today and the previous six days.
2. Select **Preview cleanup** to check the time zone, cutoff date and number of entries to delete. Previewing leaves the data untouched. Confirmation deletes the entries immediately and updates analytics. Corresponding failure records and retry options disappear too. Messages, duplicate tracking, cooldowns and sending limits stay unchanged.
3. A one-time cleanup preserves your existing automatic cleanup settings. Once enabled, automatic cleanup runs on the first mailbox check each subsequent day. Select **Turn off** in the same dialog to stop it.

## Backups and upgrades

### Export and restore an encrypted backup

**Backups contain mailbox credentials. Anyone with admin access can choose their own passphrase and export those credentials.** Use the Windows executable only on a trusted personal computer. For shared or remote access, deploy from source or Docker with a strong random `ADMIN_TOKEN`, an HTTPS reverse proxy and restricted access.

1. Open **Settings → Configuration backup → Export**. Enter and confirm a separate passphrase of 12–256 characters and click **Download backup**. Store the `.mrb` file and passphrase separately. A lost passphrase makes the backup unreadable.
2. The destination must have **no mailboxes, rules, personal templates or dashboard sender entries**. Built-in templates and the environment allowlist can remain. Open **Settings → Configuration backup → Restore**, select a trusted `.mrb` file, enter its original passphrase and click **Restore backup**. You can import backups from v1.1.0 through v1.3.0. Each file can hold up to 16 MiB and up to 5,000 records in each of the four categories.
3. Restoring replaces the default cooldown and encrypts credentials with the destination's key. Every mailbox starts disabled with **New mail only** on. All rules start in dry run. v1.4.0 backups preserve the option to include new messages already marked as read. Older backups leave it off. Review rules, the time zone, templates, sender lists, forwarding addresses and global mode, then enable mailboxes individually. Wait for each first sync before testing.

The `.mrb` file uses AES-256-GCM with a key derived from the backup passphrase. It includes mailbox settings and credentials, rules and schedules, personal templates, embedded images, dashboard sender lists and the default cooldown. It excludes mail, logs, retry records, log retention settings, deduplication and cooldown history, sync progress, the master key and environment variables including `SENDER_WHITELIST`. Stop the old instance before enabling mail on another machine to avoid duplicate processing.

### Check for updates

Under **Settings → Software updates**, click **Check for updates** to see the running version, latest release and release highlights. **View on GitHub** opens the project’s release page. If a newer release has a Windows build, a direct download link also appears. Downloads and installation are manual.

**Check daily for updates** is off by default. Switching it on takes effect immediately for this browser and site. While the dashboard is open and visible, it checks daily. The service requests public release information from GitHub without sending email, credentials or configuration. It caches successful checks for an hour and waits ten minutes after a failure. If GitHub rate limits the API, only the version and release page link may be available.

### Upgrade to v1.4.0

Read the [release notes](RELEASE_NOTES.md). **Live sending stays enabled across upgrades.** If you want to review settings first, switch to dry run before upgrading. Quit the old app or stop the service. Back up the entire data directory or volume and keep a separate copy of the key.

**Never run both versions at once or open an upgraded database with an older version.** Versions up to v1.1.0 ignore date and weekday restrictions and may send unintended messages. To roll back, quit the new version and restore the entire pre-upgrade data folder and key. This discards processing records created after that backup. Check unread mail in dry run before resuming live delivery.

| Deployment | How to update |
| --- | --- |
| Windows executable | Keep `%LOCALAPPDATA%\MailRelay\` intact. Replace the executable at the same path and launch it under the same Windows user. |
| Source | Keep `.env` and the data directory. Update the code and rerun the startup script. |
| Docker | Keep the original Compose project name and data volume. Update the code and run `docker compose up -d --build`. If your folder changed, use `docker compose -p ORIGINAL_PROJECT_NAME up -d --build` with the previous project name. |

Startup updates the database automatically. No `.mrb` import is needed. Upgrading from v1.3.0 preserves mailbox scope, sync progress, rules, sender lists, logs and retention settings. The option to include read messages is off by default. Older failure records cannot be retried. Reload the dashboard, verify the version under **Settings → Software updates**, and check each mailbox’s scope and each rule’s dry-run setting.

## Source and Docker

Download the [source](https://github.com/liuguowei4/MailRelay) and open the project root. Choose one method below. Run one instance and one Uvicorn worker per data directory. Both methods default to [http://127.0.0.1:8080](http://127.0.0.1:8080/).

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
| `TIMEZONE` | `Asia/Shanghai` | Rule schedules, simulations, analytics, log filters, exports and cleanup |
| `POLL_INTERVAL` / `MAIL_TIMEOUT` | 30 / 15 | Seconds between completed scans and timeout for mail connections and socket operations |
| `SCAN_WORKERS` | 3 | Concurrent mailbox checks, from 1 to 8. Set to 1 for sequential polling. The polling interval starts when the whole round finishes. |
| `BATCH_SIZE` / `MAX_MESSAGE_MB` | 30 / 20 | Messages fetched per account per scan and size limit per message in MiB |
| `COOLDOWN_HOURS` | 24 | Initial interval. Rule overrides take priority over dashboard defaults, then environment settings. |
| `MAX_PER_MINUTE` / `MAX_PER_HOUR` | 5 / 50 | Rolling limits shared by replies and forwards for each account |
| `SENDER_WHITELIST` | Empty | Comma-separated exact addresses exempt only from system and marketing filters |

### Local storage and keys

- MailRelay stores passwords and authorization codes as Fernet ciphertext in `mailrelay.sqlite3`. Rules, templates, sender lists, images, addresses, subjects and dry-run previews remain readable. MailRelay keeps logs indefinitely by default. Restrict access to the data directory and keep `.env`, keys, databases, real mail logs and CSV exports out of public repositories.
- Stop the service before copying the whole data directory. Back up the key separately and retain the original `MASTER_KEY` if set. Losing it prevents credential decryption. To generate your own key before first launch with dependencies installed, run `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
- Existing plain-text templates retain their original contents until edited and saved in the rich editor. Deleting an account removes its scoped rules, deduplication records and cooldowns. Historical logs retain the mailbox address.
- When using an HTTPS reverse proxy, preserve the original Host, forward the correct scheme and limit trusted proxy sources.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Login fails | Check IMAP and SMTP access, the app password, hosts, ports and encryption modes. OAuth-only accounts are unsupported. |
| Connection works but no reply arrives | Check **Logs** and both dry-run settings. Verify the schedule and time zone in **Simulate**. Check lists and cooldowns in **Protection**. Wait for **Awaiting first sync** to disappear. Send fresh, ordinary mail from another address and leave it unread. Previously processed or skipped mail is not replayed. |
| A conversation still has its old subject | Some mail clients group replies under the first subject. Open the individual reply to see its actual subject. |
| A forward is blocked | Check the sender, recipients and forwarding history. Aliases are not merged automatically, and upstream systems may rewrite headers. |
| Sending failed | Open **Logs → Failure center**. Confirmed unsent actions may be retried. Check provider records first when delivery is uncertain. |

Deduplication uses the account, IMAP `UIDVALIDITY` and `UID`. Connection failures are retried on subsequent scans. To reduce duplicate delivery, the worker records a message before processing and reserves capacity before sending. After a crash or an uncertain SMTP result, claimed mail is not automatically retried. Existing reservations and reply cooldowns remain in effect. A change in `UIDVALIDITY` starts a new sequence. Create a new account entry when replacing a mailbox.

## API and development

See [OpenAPI JSON](http://127.0.0.1:8080/api/openapi.json) on the running instance. Adjust the port as needed. When an admin token is configured, send `Authorization: Bearer <token>`.

| Endpoint | Purpose |
| --- | --- |
| `GET /api/overview` | `version`, available `features`, `desktop`, global `dry_run`, service date `today` and `timezone`, polling state, concurrency cap `scan_workers`, in-memory `health.active` and `health.recovered`, daily and hourly totals, presets and limits |
| `POST /api/updates/check` | No body. Returns `current`, `latest`, `available`, `windows`, `notes` and `checked_at` for the public stable release. Returns 503 when unavailable. |
| `PUT /api/settings/cooldown` | Set the default with `{"cooldown_minutes":30}`. Pass `null` as the field value to restore the environment default. |
| `POST /api/settings/backup/export` | Send JSON with only `passphrase`. Returns the encrypted `.mrb` file. |
| `POST /api/settings/backup/import` | Send `passphrase` and `backup` (full file text). Returns `accounts` and `rules` counts. If the backup contains personal templates or sender entries, it also returns both `templates` and `senders` counts. A nonempty destination returns 409. |
| `POST /api/worker/{pause,resume,scan}` | Pause, resume or queue a scan. A concurrent scan request returns 409. |
| `GET/POST /api/accounts`, `GET/PUT/PATCH/DELETE /api/accounts/{id}` | Manage accounts and toggle polling |
| `POST /api/accounts/test` | Probe both connections. Use `?account_id=1` and a blank password to reuse credentials for unchanged connection settings. |
| `GET/POST /api/rules`, `GET/PUT/PATCH/DELETE /api/rules/{id}` | Manage rules. Add `?summary=true` to omit bodies and images. Both rule and account PATCH accept `{"enabled":false}`. |
| `POST /api/rules/conflicts` | Send a complete rule draft. Add `?rule_id=1` to check an edit. To preview enabling a saved rule, provide the ID and omit the body. Returns `conflicts`, with `before` for an earlier existing rule and `full` for complete coverage. Nothing is saved. |
| `POST /api/rules/preview`, `POST /api/rules/simulate` | Preview a draft or simulate stored rules without sending. Use `?lang=en` on preview for an English sample. The default is `zh-CN`. |
| `GET/POST /api/templates`, `GET/PUT/DELETE /api/templates/{id}` | Manage personal templates with `name`, `reply_subject`, `reply_format` and `reply_template`. List with `?summary=true` to omit bodies and images. |
| `GET/POST /api/senders`, `DELETE /api/senders/{id}` | Read dashboard `entries` and the read-only `environment` list. Add a block with `{"kind":"block","pattern":"@example.org"}` or use `allow` for an exception. |
| `GET /api/cooldowns` | Filter by `account_id`, `rule_id` or `search`. Paginate with `limit` and `offset`. Returns `entries`, `total` and `cooldown_minutes`. Each entry includes `remaining_seconds`. |
| `POST /api/cooldowns/clear` | Pass only the original `account_id`, `sender` and `last_reply_at` from a listed row. Success returns 204. If the record changes, expect 409 and review the updated entry. |
| `GET /api/failures` | Query `entries` and `total` with `account_id`, `state` (`unsent`, `unknown`, `retried`, `other`), `limit` and `offset`. |
| `POST /api/failures/{log_id}/retry` | **Sends real mail.** After confirmation, send `{"confirm":true,"token":"…"}` using the selected row’s `retry_token`. Check `action` and `reason`. HTTP 200 can still indicate a `failed` delivery. Conflicts return 409. |
| `GET /api/reports` | Optional `account_id` and `days` (1–90, default 7), or a range with `date_start` and `date_end`. Returns `totals`, `daily` with zeros for empty days, and rankings for `rules`, `senders`, `accounts`, `skipped` and `failed`. |
| `GET /api/logs`, `GET /api/logs/page` | The first returns an array, the second returns `entries` and `total`. Both accept `limit` (1–200, defaults 50 and 25 respectively) and `offset` (default 0). |
| `GET /api/logs/export` | All matching entries. Defaults to `mode=private&lang=zh-CN`. Options include `mode=full` and `lang=en`. Exceeding either export limit returns 413. |
| `GET /api/logs/retention` | Returns `days` (`null` when automatic cleanup is off) and `revision`. |
| `POST /api/logs/retention/preview` | Send `{"mode":"once","days":30}`. Use `automatic` for recurring cleanup. Review `cutoff_date`, `timezone` and `count`, then keep the returned `token`. |
| `POST /api/logs/retention/apply` | Send the original `mode` and `days`, the preview `token` and `"confirm": true`. Returns `deleted`, `days` and `revision`. A 409 means you need a fresh preview. |
| `POST /api/logs/retention/disable` | Send the latest `revision` to disable automatic cleanup. A stale revision returns 409. |

Log queries and CSV exports share the filters `action`, `account_id`, `rule_name`, `sender`, `search`, `date_start`, `date_end`, `account_email` (historical address) and `reason_group` (the original `name` from a reason ranking). Valid actions are `replied`, `forwarded`, `dry_run`, `skipped` and `failed`. Dates use `YYYY-MM-DD` and include both endpoints.

New accounts default to `new_only=true` and `include_read=false`. `include_read=true` requires `new_only=true`. PUT preserves omitted fields unless you enable the historical unread backlog, which turns off processing read messages. Account responses include `baseline_ready` to indicate a starting point for new mail and `pending_unread` for unprocessed unread messages at the last check, including older mail. The count is `null` when unknown.

These Bash examples preview a draft without saving it and simulate the “Inquiry receipt” rule above.

~~~sh
curl -sS 'http://127.0.0.1:8080/api/rules/preview?lang=en' \
  -H 'Content-Type: application/json' \
  -d '{"reply_subject":"Received — {{subject}}","reply_format":"html","reply_template":"<b>Hello {{sender_name}}!</b>"}'

curl -sS http://127.0.0.1:8080/api/rules/simulate \
  -H 'Content-Type: application/json' \
  -d '{"sender_email":"alex@example.org","sender_name":"Alex","subject":"Product inquiry","headers":{}}'
~~~

Simulation returns `rule`, a message-wide `blocked` reason, per-action `outcomes` and the previews `reply_subject`, `reply`, `reply_html` and `forward`. Pass `account_id` to include that account's rules and history. Omit it to test global rules only. To test suppression, set `headers` to `{"Auto-Submitted":"auto-replied"}`.

For rules, `date_start` and `date_end` accept `YYYY-MM-DD`. An empty string removes that bound. `weekdays` is an array of unique integers from 1 (Monday) to 7 (Sunday). Use `[]` for every day. Omitting any of those three fields on PUT preserves its current value. Use `HH:mm` for both `time_start` and `time_end` or leave both empty for all day.

Add `"simulated_at":"2027-01-02T08:59"` to a simulation request to specify local time in the configured time zone, without seconds or an offset. During clock changes, missing times return 422 and repeated times use the first occurrence. The response's `sender_policy` reflects the dashboard lists (`block`, `allow` or an empty string). Read `blocked` and `outcomes` for the final decision.

Rules accept `cooldown_minutes` as an integer or `null` to inherit the default. `reply_subject` accepts one line up to 300 characters. `reply_format` accepts `text` or `html`. Use embedded data URLs such as `data:image/png;base64,...` in `reply_template`. HTML and text outside images are limited to 64 KiB.

### Project structure and tests

~~~text
desktop.py    Windows process and local service
desktop_ui.py Launcher, live mode review and alerts
windows_tray.py  System tray and sign-in startup
main.py       FastAPI, access controls and background task lifecycle
config/       Environment, provider presets and the Fernet key
storage/      SQLite schema, migrations and transactions
mailer/       Standard library IMAP / SMTP, MIME parsing and rich content
engine/       Parallel polling, alerts, loop prevention, rule matching, conflict checks, delivery and retry
api/          Accounts, rules, templates, sender lists, cooldowns, simulation, analytics, logs, failures, updates and settings
static/       Vanilla JavaScript, Tailwind CSS and Lucide icons
tests/        Offline unit and integration tests
~~~

Run these commands in the source environment. On Windows, replace `.venv/bin/python` with `.venv\Scripts\python.exe`. Tests use temporary SQLite databases, mail mocks and in-process ASGI requests. No mailbox credentials are needed.

~~~sh
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m unittest discover -v
.venv/bin/python -m unittest tests.test_worker tests.test_mailer -v
.venv/bin/python -m unittest tests.test_schedule tests.test_backups -v
.venv/bin/python -m unittest tests.test_activity tests.test_retention -v
.venv/bin/python -m unittest tests.test_conflicts tests.test_updates tests.test_health tests.test_failures -v
~~~

Optionally, run the offline dashboard tests using Node.js 24. No npm dependencies are needed.

~~~sh
node --test tests/*.test.cjs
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

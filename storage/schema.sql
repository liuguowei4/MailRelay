PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS accounts (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    email              TEXT NOT NULL COLLATE NOCASE UNIQUE,
    password_encrypted TEXT NOT NULL CHECK(length(password_encrypted) > 0),
    imap_host          TEXT NOT NULL,
    imap_port          INTEGER NOT NULL CHECK(imap_port BETWEEN 1 AND 65535),
    imap_security      TEXT NOT NULL CHECK(imap_security IN ('ssl', 'starttls')),
    smtp_host          TEXT NOT NULL,
    smtp_port          INTEGER NOT NULL CHECK(smtp_port BETWEEN 1 AND 65535),
    smtp_security      TEXT NOT NULL CHECK(smtp_security IN ('ssl', 'starttls')),
    enabled            INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0, 1)),
    -- API creation defaults to new mail only. Existing accounts retain their policy.
    new_only           INTEGER NOT NULL DEFAULT 0 CHECK(new_only IN (0, 1)),
    include_read       INTEGER NOT NULL DEFAULT 0 CHECK(include_read = 0 OR (include_read = 1 AND new_only = 1)),
    baseline_uidvalidity TEXT,
    baseline_uidnext   INTEGER CHECK(baseline_uidnext BETWEEN 1 AND 4294967296),
    pending_unread     INTEGER CHECK(pending_unread >= 0),
    scan_generation    INTEGER NOT NULL DEFAULT 0,
    status             TEXT NOT NULL DEFAULT 'unknown' CHECK(status IN ('unknown', 'ok', 'error')),
    detail             TEXT NOT NULL DEFAULT '',
    last_checked_at    REAL
);

CREATE TRIGGER IF NOT EXISTS reset_connection_status AFTER UPDATE ON accounts
WHEN OLD.email <> NEW.email OR OLD.password_encrypted <> NEW.password_encrypted
    OR OLD.imap_host <> NEW.imap_host OR OLD.imap_port <> NEW.imap_port
    OR OLD.imap_security <> NEW.imap_security OR OLD.smtp_host <> NEW.smtp_host
    OR OLD.smtp_port <> NEW.smtp_port OR OLD.smtp_security <> NEW.smtp_security
BEGIN
    UPDATE accounts SET status = 'unknown', detail = '', last_checked_at = NULL WHERE id = NEW.id;
END;

CREATE TABLE IF NOT EXISTS rules (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    name                TEXT NOT NULL,
    account_id          INTEGER REFERENCES accounts(id) ON DELETE CASCADE,
    priority            INTEGER NOT NULL DEFAULT 100,
    sender_contains     TEXT NOT NULL DEFAULT '',
    sender_regex        TEXT NOT NULL DEFAULT '',
    subject_contains    TEXT NOT NULL DEFAULT '',
    subject_regex       TEXT NOT NULL DEFAULT '',
    body_contains       TEXT NOT NULL DEFAULT '',
    date_start          TEXT NOT NULL DEFAULT '',
    date_end            TEXT NOT NULL DEFAULT '' CONSTRAINT valid_date_range
                            CHECK(date_end = '' OR date_start <= date_end),
    weekdays            INTEGER NOT NULL DEFAULT 0 CHECK(typeof(weekdays) = 'integer' AND weekdays BETWEEN 0 AND 127),
    time_start          TEXT NOT NULL DEFAULT '',
    time_end            TEXT NOT NULL DEFAULT '',
    reply_enabled       INTEGER NOT NULL DEFAULT 0 CHECK(reply_enabled IN (0, 1)),
    reply_template      TEXT NOT NULL DEFAULT '',
    reply_subject       TEXT NOT NULL DEFAULT '',
    reply_format        TEXT NOT NULL DEFAULT 'text' CHECK(reply_format IN ('text', 'html')),
    cooldown_minutes    INTEGER CHECK(cooldown_minutes IS NULL OR
                            (typeof(cooldown_minutes) = 'integer' AND cooldown_minutes BETWEEN 1 AND 525600)),
    forward_enabled     INTEGER NOT NULL DEFAULT 0 CHECK(forward_enabled IN (0, 1)),
    forward_to          TEXT NOT NULL DEFAULT '',
    include_body        INTEGER NOT NULL DEFAULT 1 CHECK(include_body IN (0, 1)),
    include_attachments INTEGER NOT NULL DEFAULT 0 CHECK(include_attachments IN (0, 1)),
    dry_run             INTEGER NOT NULL DEFAULT 1 CHECK(dry_run IN (0, 1)),
    enabled             INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0, 1))
);

-- A NULL rule inherits this value. A NULL setting inherits the environment.
CREATE TABLE IF NOT EXISTS settings (
    id               INTEGER PRIMARY KEY CHECK(id = 1),
    cooldown_minutes INTEGER CHECK(cooldown_minutes IS NULL OR
                         (typeof(cooldown_minutes) = 'integer' AND cooldown_minutes BETWEEN 1 AND 525600))
);

-- A rule owns its copy so editing a library item never changes live replies.
CREATE TABLE IF NOT EXISTS templates (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT NOT NULL COLLATE NOCASE UNIQUE,
    reply_subject  TEXT NOT NULL,
    reply_format   TEXT NOT NULL CHECK(reply_format IN ('text', 'html')),
    reply_template TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS senders (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    kind    TEXT NOT NULL CHECK(kind IN ('block', 'allow')),
    pattern TEXT NOT NULL COLLATE NOCASE UNIQUE
);

-- Preserve the display values when an account or a rule is renamed or removed.
CREATE TABLE IF NOT EXISTS message_logs (
    id            INTEGER PRIMARY KEY,
    created_at    REAL NOT NULL,
    account_id    INTEGER REFERENCES accounts(id) ON DELETE SET NULL,
    account_email TEXT NOT NULL,
    sender        TEXT NOT NULL,
    subject       TEXT NOT NULL,
    rule_name     TEXT NOT NULL,
    action        TEXT NOT NULL CHECK(action IN ('replied', 'forwarded', 'skipped', 'dry_run', 'failed')),
    reason        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS logs_by_date ON message_logs(created_at);
CREATE INDEX IF NOT EXISTS logs_by_account ON message_logs(account_id, created_at);
CREATE INDEX IF NOT EXISTS logs_by_action ON message_logs(action, created_at);

CREATE TABLE IF NOT EXISTS reply_cooldowns (
    account_id    INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    sender        TEXT NOT NULL,
    last_reply_at REAL NOT NULL,
    PRIMARY KEY (account_id, sender)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS cooldowns_by_time ON reply_cooldowns(last_reply_at DESC);

-- Reservations include uncertain deliveries, unlike the success counters in message_logs.
CREATE TABLE IF NOT EXISTS send_reservations (
    account_id  INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    reserved_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS reservations_by_account ON send_reservations(account_id, reserved_at);

CREATE TABLE IF NOT EXISTS processed_messages (
    account_id  INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    uidvalidity TEXT NOT NULL,
    uid         INTEGER NOT NULL,
    PRIMARY KEY (account_id, uidvalidity, uid)
) WITHOUT ROWID;

-- Local only. A NULL interval keeps all logs, including after an upgrade.
CREATE TABLE IF NOT EXISTS log_retention (
    id          INTEGER PRIMARY KEY CHECK(id = 1),
    days        INTEGER CHECK(days IS NULL OR (typeof(days) = 'integer' AND days BETWEEN 7 AND 3650)),
    revision    INTEGER NOT NULL DEFAULT 0,
    last_cutoff REAL
);
INSERT OR IGNORE INTO log_retention(id) VALUES (1);

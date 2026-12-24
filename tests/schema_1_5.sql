-- The database of version 1.5, for the test of the update.
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE COLLATE NOCASE,
  password_hash TEXT NOT NULL,
  is_admin INTEGER NOT NULL DEFAULT 0,
  is_active INTEGER NOT NULL DEFAULT 1,
  must_change INTEGER NOT NULL DEFAULT 1,
  session_version INTEGER NOT NULL DEFAULT 1,
  totp_secret TEXT,
  totp_pending TEXT,
  totp_last_step INTEGER NOT NULL DEFAULT 0,
  telegram_chat_id TEXT,
  telegram_code TEXT,
  created_at INTEGER NOT NULL,
  last_login INTEGER,
  lang TEXT NOT NULL DEFAULT '',
  browser_lang TEXT NOT NULL DEFAULT '',
  theme TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS recovery_codes (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  code_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS hosts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  mac TEXT NOT NULL,
  ip TEXT NOT NULL DEFAULT '',
  broadcast TEXT NOT NULL DEFAULT '',
  port INTEGER NOT NULL DEFAULT 9,
  check_method TEXT NOT NULL DEFAULT 'none',
  check_port INTEGER,
  notes TEXT NOT NULL DEFAULT '',
  UNIQUE (user_id, mac)
);
CREATE TABLE IF NOT EXISTS schedules (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  host_id INTEGER NOT NULL REFERENCES hosts(id) ON DELETE CASCADE,
  kind TEXT NOT NULL,
  days TEXT NOT NULL DEFAULT '',
  run_date TEXT NOT NULL DEFAULT '',
  run_time TEXT NOT NULL,
  enabled INTEGER NOT NULL DEFAULT 1,
  last_run TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS wake_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  host_id INTEGER REFERENCES hosts(id) ON DELETE SET NULL,
  host_name TEXT NOT NULL,
  mac TEXT NOT NULL,
  source TEXT NOT NULL,
  outcome TEXT NOT NULL,
  detail TEXT NOT NULL DEFAULT '',
  created_at INTEGER NOT NULL,
  finished_at INTEGER
);
CREATE INDEX IF NOT EXISTS wake_log_user ON wake_log (user_id, id DESC);
-- At most one wake in progress per host, whoever or whatever starts it.
CREATE UNIQUE INDEX IF NOT EXISTS wake_log_pending ON wake_log (host_id) WHERE outcome = 'pending';
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);

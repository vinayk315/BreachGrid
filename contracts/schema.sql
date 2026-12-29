-- SENTINEL-X v0.1 reference schema (SQLite 3.38+).
-- Migrations must produce this structure. tools/check_contracts.py proves the rules below hold.
-- Times are UTC ISO 8601 text. IDs are UUIDv7 text, so they sort by creation time.
-- The application must set both of these on every connection.
PRAGMA foreign_keys = ON;
PRAGMA recursive_triggers = ON;  -- without this, INSERT OR REPLACE would bypass the audit log triggers

-- twin -----------------------------------------------------------------------
-- Building, floor and room share one tree. Position and size are metres, relative to the parent.
CREATE TABLE spaces (
  id         TEXT PRIMARY KEY,
  parent_id  TEXT REFERENCES spaces(id) ON DELETE RESTRICT,
  kind       TEXT NOT NULL CHECK (kind IN ('building','floor','room')),
  name       TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 80),
  x REAL NOT NULL DEFAULT 0, y REAL NOT NULL DEFAULT 0, z REAL NOT NULL DEFAULT 0,
  width REAL NOT NULL CHECK (width > 0), depth REAL NOT NULL CHECK (depth > 0), height REAL NOT NULL CHECK (height > 0),
  CHECK ((kind = 'building') = (parent_id IS NULL)),
  UNIQUE (parent_id, name)
);

CREATE TABLE assets (
  id          TEXT PRIMARY KEY,
  room_id     TEXT REFERENCES spaces(id) ON DELETE SET NULL,  -- NULL means not placed yet
  hostname    TEXT NOT NULL COLLATE NOCASE UNIQUE,
  ip          TEXT UNIQUE,
  kind        TEXT NOT NULL CHECK (kind IN ('workstation','server','network','printer','camera','iot')),
  criticality INTEGER NOT NULL DEFAULT 2 CHECK (criticality BETWEEN 1 AND 4),
  owner       TEXT,
  x REAL NOT NULL DEFAULT 0, z REAL NOT NULL DEFAULT 0,
  version     INTEGER NOT NULL DEFAULT 1,
  updated_at  TEXT NOT NULL
);
CREATE INDEX assets_room ON assets(room_id);

CREATE TRIGGER spaces_tree_insert BEFORE INSERT ON spaces WHEN NEW.parent_id IS NOT NULL
BEGIN
  SELECT RAISE(ABORT, 'floor needs a building, room needs a floor')
  WHERE (SELECT kind FROM spaces WHERE id = NEW.parent_id)
        IS NOT CASE NEW.kind WHEN 'floor' THEN 'building' WHEN 'room' THEN 'floor' END;
END;
CREATE TRIGGER spaces_fixed_place BEFORE UPDATE OF parent_id, kind ON spaces
BEGIN SELECT RAISE(ABORT, 'a space cannot change kind or parent'); END;
CREATE TRIGGER assets_in_room_insert BEFORE INSERT ON assets WHEN NEW.room_id IS NOT NULL
BEGIN SELECT RAISE(ABORT, 'an asset must be in a room') WHERE (SELECT kind FROM spaces WHERE id = NEW.room_id) IS NOT 'room'; END;
CREATE TRIGGER assets_in_room_update BEFORE UPDATE OF room_id ON assets WHEN NEW.room_id IS NOT NULL
BEGIN SELECT RAISE(ABORT, 'an asset must be in a room') WHERE (SELECT kind FROM spaces WHERE id = NEW.room_id) IS NOT 'room'; END;

-- identity -------------------------------------------------------------------
CREATE TABLE users (
  id            TEXT PRIMARY KEY,
  email         TEXT NOT NULL COLLATE NOCASE UNIQUE,
  name          TEXT NOT NULL,
  role          TEXT NOT NULL CHECK (role IN ('viewer','analyst','admin')),
  password_hash TEXT NOT NULL CHECK (password_hash LIKE '$argon2id$%'),
  disabled_at   TEXT
);

-- Only a SHA-256 hash of the session token is stored, so a stolen database cannot sign anyone in.
CREATE TABLE sessions (
  token_hash   TEXT PRIMARY KEY CHECK (length(token_hash) = 64),
  user_id      TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at   TEXT NOT NULL,
  last_seen_at TEXT NOT NULL,
  expires_at   TEXT NOT NULL
);
CREATE INDEX sessions_user ON sessions(user_id);

-- alerts ---------------------------------------------------------------------
CREATE TABLE sources (
  id          TEXT PRIMARY KEY,
  name        TEXT NOT NULL UNIQUE,
  key_hash    TEXT NOT NULL UNIQUE CHECK (length(key_hash) = 64),
  disabled_at TEXT
);

CREATE TABLE alerts (
  id            TEXT PRIMARY KEY,
  source_id     TEXT NOT NULL REFERENCES sources(id) ON DELETE RESTRICT,
  asset_id      TEXT REFERENCES assets(id) ON DELETE SET NULL,  -- NULL means unplaced
  reported_host TEXT NOT NULL,           -- what the source said, kept even when unmatched
  rule          TEXT NOT NULL,
  title         TEXT NOT NULL CHECK (length(title) BETWEEN 1 AND 200),
  severity      TEXT NOT NULL CHECK (severity IN ('low','medium','high','critical')),
  technique     TEXT CHECK (technique IS NULL OR technique GLOB 'T[0-9][0-9][0-9][0-9]*'),
  evidence      TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(evidence) AND length(evidence) <= 16384),
  status        TEXT NOT NULL DEFAULT 'open'
                CHECK (status IN ('open','acknowledged','in_progress','resolved','false_positive')),
  assignee_id   TEXT REFERENCES users(id) ON DELETE SET NULL,
  count         INTEGER NOT NULL DEFAULT 1 CHECK (count >= 1),
  first_seen_at TEXT NOT NULL,
  last_seen_at  TEXT NOT NULL,
  closed_at     TEXT,
  version       INTEGER NOT NULL DEFAULT 1,
  CHECK ((status IN ('resolved','false_positive')) = (closed_at IS NOT NULL))
);
-- One active alert per source, rule and host (R4). Repeats raise its count.
CREATE UNIQUE INDEX alerts_one_active ON alerts(source_id, rule, lower(reported_host))
  WHERE status IN ('open','acknowledged','in_progress');
CREATE INDEX alerts_active_by_asset ON alerts(asset_id, severity) WHERE status IN ('open','acknowledged','in_progress');
CREATE INDEX alerts_recent ON alerts(last_seen_at DESC);

-- Remembers each delivery so that a retry is harmless (R3). Rows older than 7 days are removed.
CREATE TABLE deliveries (
  source_id   TEXT NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
  external_id TEXT NOT NULL CHECK (length(external_id) BETWEEN 1 AND 128),
  alert_id    TEXT NOT NULL REFERENCES alerts(id) ON DELETE CASCADE,
  received_at TEXT NOT NULL,
  PRIMARY KEY (source_id, external_id)
) WITHOUT ROWID;

-- incidents ------------------------------------------------------------------
-- A group of alerts handled as one case. An alert belongs to one incident at most.
CREATE TABLE incidents (
  id         TEXT PRIMARY KEY,
  title      TEXT NOT NULL CHECK (length(title) BETWEEN 1 AND 120),
  status     TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','closed')),
  owner_id   TEXT REFERENCES users(id) ON DELETE SET NULL,
  created_at TEXT NOT NULL,
  closed_at  TEXT,
  version    INTEGER NOT NULL DEFAULT 1,
  CHECK ((status = 'closed') = (closed_at IS NOT NULL))
);
CREATE TABLE incident_alerts (
  alert_id    TEXT PRIMARY KEY REFERENCES alerts(id) ON DELETE CASCADE,
  incident_id TEXT NOT NULL REFERENCES incidents(id) ON DELETE CASCADE
) WITHOUT ROWID;
CREATE INDEX incident_alerts_incident ON incident_alerts(incident_id);

-- audit ----------------------------------------------------------------------
-- Append only (R9). Each hash covers the entry and the hash before it, so edits are detectable.
CREATE TABLE audit_log (
  seq        INTEGER PRIMARY KEY AUTOINCREMENT,
  at         TEXT NOT NULL,
  actor      TEXT NOT NULL,              -- user id, source id or 'system'
  action     TEXT NOT NULL,
  subject    TEXT NOT NULL,
  detail     TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(detail)),
  prev_hash  TEXT NOT NULL CHECK (length(prev_hash) = 64),
  hash       TEXT NOT NULL UNIQUE CHECK (length(hash) = 64)
);
CREATE INDEX audit_subject ON audit_log(subject, seq);
CREATE TRIGGER audit_no_update BEFORE UPDATE ON audit_log BEGIN SELECT RAISE(ABORT, 'audit log is append only'); END;
CREATE TRIGGER audit_no_delete BEFORE DELETE ON audit_log BEGIN SELECT RAISE(ABORT, 'audit log is append only'); END;

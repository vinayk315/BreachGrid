-- SENTINEL-X reference schema for PostgreSQL 14+. The same rules as schema.sql, in PostgreSQL's own terms.
-- tests run against both databases, so the two files cannot drift apart unnoticed.

CREATE COLLATION ignore_case (provider = icu, locale = 'und-u-ks-level2', deterministic = false);

-- twin -----------------------------------------------------------------------
-- Building, floor and room share one tree. Position and size are metres, relative to the parent.
CREATE TABLE spaces (
  id         TEXT PRIMARY KEY,
  parent_id  TEXT REFERENCES spaces(id) ON DELETE RESTRICT,
  kind       TEXT NOT NULL CHECK (kind IN ('building','floor','room')),
  name       TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 80),
  x DOUBLE PRECISION NOT NULL DEFAULT 0, y DOUBLE PRECISION NOT NULL DEFAULT 0, z DOUBLE PRECISION NOT NULL DEFAULT 0,
  width DOUBLE PRECISION NOT NULL CHECK (width > 0), depth DOUBLE PRECISION NOT NULL CHECK (depth > 0), height DOUBLE PRECISION NOT NULL CHECK (height > 0),
  CHECK ((kind = 'building') = (parent_id IS NULL)),
  UNIQUE (parent_id, name)
);

CREATE TABLE assets (
  id          TEXT PRIMARY KEY,
  room_id     TEXT REFERENCES spaces(id) ON DELETE SET NULL,  -- NULL means not placed yet
  hostname    TEXT NOT NULL COLLATE ignore_case UNIQUE,
  ip          TEXT UNIQUE,
  kind        TEXT NOT NULL CHECK (kind IN ('workstation','server','network','printer','camera','iot')),
  criticality INTEGER NOT NULL DEFAULT 2 CHECK (criticality BETWEEN 1 AND 4),
  owner       TEXT,
  x DOUBLE PRECISION NOT NULL DEFAULT 0, z DOUBLE PRECISION NOT NULL DEFAULT 0,
  version     INTEGER NOT NULL DEFAULT 1,
  updated_at  TEXT NOT NULL
);
CREATE INDEX assets_room ON assets(room_id);

CREATE FUNCTION check_space() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'UPDATE' AND (NEW.parent_id IS DISTINCT FROM OLD.parent_id OR NEW.kind <> OLD.kind) THEN
    RAISE EXCEPTION 'a space cannot change kind or parent' USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.parent_id IS NOT NULL AND (SELECT kind FROM spaces WHERE id = NEW.parent_id)
     IS DISTINCT FROM (CASE NEW.kind WHEN 'floor' THEN 'building' WHEN 'room' THEN 'floor' END) THEN
    RAISE EXCEPTION 'floor needs a building, room needs a floor' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER spaces_tree BEFORE INSERT OR UPDATE ON spaces FOR EACH ROW EXECUTE FUNCTION check_space();
CREATE FUNCTION check_asset_room() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.room_id IS NOT NULL AND (SELECT kind FROM spaces WHERE id = NEW.room_id) IS DISTINCT FROM 'room' THEN
    RAISE EXCEPTION 'an asset must be in a room' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER assets_in_room BEFORE INSERT OR UPDATE OF room_id ON assets FOR EACH ROW EXECUTE FUNCTION check_asset_room();

-- identity -------------------------------------------------------------------
CREATE TABLE users (
  id            TEXT PRIMARY KEY,
  email         TEXT NOT NULL COLLATE ignore_case UNIQUE,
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
  technique     TEXT CHECK (technique IS NULL OR technique ~ '^T[0-9]{4}'),
  evidence      TEXT NOT NULL DEFAULT '{}' CHECK (evidence::json IS NOT NULL AND length(evidence) <= 16384),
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
);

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
);
CREATE INDEX incident_alerts_incident ON incident_alerts(incident_id);

-- audit ----------------------------------------------------------------------
-- Append only (R9). Each hash covers the entry and the hash before it, so edits are detectable.
CREATE TABLE audit_log (
  seq        BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
  at         TEXT NOT NULL,
  actor      TEXT NOT NULL,              -- user id, source id or 'system'
  action     TEXT NOT NULL,
  subject    TEXT NOT NULL,
  detail     TEXT NOT NULL DEFAULT '{}' CHECK (detail::json IS NOT NULL),
  prev_hash  TEXT NOT NULL CHECK (length(prev_hash) = 64),
  hash       TEXT NOT NULL UNIQUE CHECK (length(hash) = 64)
);
CREATE INDEX audit_subject ON audit_log(subject, seq);
CREATE FUNCTION refuse_audit_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'audit log is append only' USING ERRCODE = 'check_violation'; END $$;
CREATE TRIGGER audit_no_change BEFORE UPDATE OR DELETE ON audit_log FOR EACH ROW EXECUTE FUNCTION refuse_audit_change();
CREATE TRIGGER audit_no_truncate BEFORE TRUNCATE ON audit_log FOR EACH STATEMENT EXECUTE FUNCTION refuse_audit_change();

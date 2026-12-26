CREATE TABLE IF NOT EXISTS dm_status (
  id INTEGER PRIMARY KEY,
  state TEXT NOT NULL,
  quiet_seconds INTEGER NOT NULL DEFAULT 0,
  client_time TEXT,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO dm_status (id, state, quiet_seconds, client_time)
VALUES (1, 'unavailable', 0, NULL)
ON CONFLICT (id) DO NOTHING;

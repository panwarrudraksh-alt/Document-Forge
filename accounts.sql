-- Only the server-side database role needs access. Keep this schema out of the Data API.
REVOKE ALL ON SCHEMA docforge FROM PUBLIC;

CREATE TABLE IF NOT EXISTS docforge.accounts (
    subject text PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now(),
    last_seen timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS docforge.drafts (
    owner_id text NOT NULL REFERENCES docforge.accounts(subject) ON DELETE CASCADE,
    id uuid NOT NULL,
    title varchar(100) NOT NULL,
    payload bytea NOT NULL,
    saved_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (owner_id, id)
);

-- Random session identifiers make reruns and retries idempotent. No account identifiers here.
CREATE TABLE IF NOT EXISTS docforge.visits (
    session_id uuid PRIMARY KEY,
    signed_in boolean NOT NULL,
    started_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS visits_started_at ON docforge.visits (started_at);
REVOKE ALL ON docforge.accounts, docforge.drafts, docforge.visits FROM PUBLIC;

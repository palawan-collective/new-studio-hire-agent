CREATE SCHEMA IF NOT EXISTS studio;
CREATE TABLE IF NOT EXISTS studio.accounts (
    id uuid PRIMARY KEY,
    email text NOT NULL UNIQUE CHECK (email = lower(email)),
    password text NOT NULL,
    role text NOT NULL DEFAULT 'customer' CHECK (role IN ('customer', 'admin')),
    preferences jsonb NOT NULL DEFAULT '{}',
    disabled boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS studio.sessions (
    token text PRIMARY KEY,
    account_id uuid NOT NULL REFERENCES studio.accounts ON DELETE CASCADE,
    expires_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS studio_sessions_expiration ON studio.sessions (expires_at);
CREATE TABLE IF NOT EXISTS studio.password_resets (
    token text PRIMARY KEY,
    account_id uuid NOT NULL REFERENCES studio.accounts ON DELETE CASCADE,
    expires_at timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS studio.rate_limits (
    bucket text PRIMARY KEY,
    attempts integer NOT NULL CHECK (attempts > 0),
    expires_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS studio_rate_expiration ON studio.rate_limits (expires_at);
CREATE TABLE IF NOT EXISTS studio.site (
    id boolean PRIMARY KEY DEFAULT true CHECK (id),
    payload jsonb NOT NULL,
    revision integer NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS studio.items (
    id uuid PRIMARY KEY,
    kind text NOT NULL CHECK (kind IN ('projects','agents','automations','integrations','models','teams','guide','skills')),
    owner_id uuid REFERENCES studio.accounts ON DELETE CASCADE,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_items_lookup ON studio.items (kind, owner_id, created_at DESC, id);
CREATE TABLE IF NOT EXISTS studio.team_members (
    team_id uuid NOT NULL REFERENCES studio.items ON DELETE CASCADE,
    account_id uuid NOT NULL REFERENCES studio.accounts ON DELETE CASCADE,
    role text NOT NULL DEFAULT 'member' CHECK (role IN ('manager', 'member')),
    PRIMARY KEY (team_id, account_id)
);
CREATE TABLE IF NOT EXISTS studio.team_invites (
    id uuid PRIMARY KEY,
    team_id uuid NOT NULL REFERENCES studio.items ON DELETE CASCADE,
    email text NOT NULL,
    role text NOT NULL CHECK (role IN ('manager', 'member')),
    expires_at timestamptz NOT NULL,
    UNIQUE (team_id, email)
);
CREATE TABLE IF NOT EXISTS studio.media (
    id uuid PRIMARY KEY,
    owner_id uuid NOT NULL REFERENCES studio.accounts ON DELETE CASCADE,
    library boolean NOT NULL,
    object_key text NOT NULL UNIQUE,
    filename text NOT NULL,
    mime text NOT NULL,
    size integer NOT NULL CHECK (size > 0),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_media_lookup ON studio.media (library, owner_id, created_at DESC, id);
CREATE TABLE IF NOT EXISTS studio.orders (
    id uuid PRIMARY KEY,
    account_id uuid NOT NULL REFERENCES studio.accounts ON DELETE RESTRICT,
    product text NOT NULL,
    currency char(3) NOT NULL CHECK (currency IN ('PHP','USD','EUR')),
    amount numeric(12,2) NOT NULL CHECK (amount = 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (account_id, product)
);
CREATE TABLE IF NOT EXISTS studio.audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    actor_id uuid REFERENCES studio.accounts ON DELETE SET NULL,
    action text NOT NULL,
    target text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

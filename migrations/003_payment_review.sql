CREATE TABLE IF NOT EXISTS studio.payment_reviews (
    id uuid PRIMARY KEY,
    account_id uuid NOT NULL REFERENCES studio.accounts ON DELETE RESTRICT,
    proof_id uuid REFERENCES studio.media ON DELETE RESTRICT,
    reference text NOT NULL UNIQUE CHECK (length(reference) BETWEEN 4 AND 80),
    currency char(3) NOT NULL DEFAULT 'PHP' CHECK (currency = 'PHP'),
    amount numeric(12,2) NOT NULL CHECK (amount > 0),
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected')),
    reviewer_id uuid REFERENCES studio.accounts ON DELETE RESTRICT,
    reviewed_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((status = 'pending') = (reviewer_id IS NULL AND reviewed_at IS NULL))
);
CREATE INDEX IF NOT EXISTS studio_payments_owner ON studio.payment_reviews(account_id, created_at DESC);

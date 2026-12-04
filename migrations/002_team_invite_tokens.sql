ALTER TABLE studio.team_invites ADD COLUMN IF NOT EXISTS token_hash text;
CREATE UNIQUE INDEX IF NOT EXISTS studio_team_invite_tokens ON studio.team_invites(token_hash);

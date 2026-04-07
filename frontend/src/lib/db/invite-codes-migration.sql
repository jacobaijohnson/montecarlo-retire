-- Invite codes table for the "invite" registration gate.
-- Admin generates codes; users redeem them during registration.

CREATE TABLE IF NOT EXISTS invite_codes (
  id            SERIAL PRIMARY KEY,
  code          VARCHAR(64) UNIQUE NOT NULL,
  created_by    VARCHAR(255) NOT NULL,        -- admin email who created it
  created_at    TIMESTAMP DEFAULT NOW(),
  expires_at    TIMESTAMP,                     -- NULL = never expires
  used          BOOLEAN DEFAULT FALSE,
  used_by       VARCHAR(255),                  -- email of user who redeemed it
  used_at       TIMESTAMP,
  label         VARCHAR(255)                   -- optional friendly label
);

CREATE INDEX IF NOT EXISTS idx_invite_codes_code ON invite_codes(code);
CREATE INDEX IF NOT EXISTS idx_invite_codes_used ON invite_codes(used);

ALTER TABLE app_users ADD COLUMN IF NOT EXISTS portal_username TEXT;
CREATE TABLE IF NOT EXISTS telegram_payment_codes (
 code TEXT PRIMARY KEY,
 app_user_id UUID NOT NULL REFERENCES app_users(id) ON DELETE CASCADE,
 status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','rejected')),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS telegram_payment_codes_one_pending
 ON telegram_payment_codes(app_user_id) WHERE status='pending';

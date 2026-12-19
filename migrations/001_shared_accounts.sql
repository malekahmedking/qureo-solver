-- Shared PostgreSQL foundation for the Qureo learning portal and Telegram bot.
-- Apply this migration once to the SAME database used by both services.
-- Never store Qureo passwords or raw Telegram linking tokens here.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS app_users (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  display_name TEXT,
  whatsapp_e164 TEXT UNIQUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS telegram_accounts (
  telegram_user_id BIGINT PRIMARY KEY,
  app_user_id UUID NOT NULL UNIQUE REFERENCES app_users(id) ON DELETE CASCADE,
  telegram_username TEXT,
  linked_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Store only SHA-256 hashes of one-time link tokens.
CREATE TABLE IF NOT EXISTS account_link_tokens (
  token_hash CHAR(64) PRIMARY KEY,
  app_user_id UUID NOT NULL REFERENCES app_users(id) ON DELETE CASCADE,
  expires_at TIMESTAMPTZ NOT NULL,
  consumed_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS account_link_tokens_expiry_idx
  ON account_link_tokens (expires_at) WHERE consumed_at IS NULL;

CREATE TABLE IF NOT EXISTS subscriptions (
  app_user_id UUID PRIMARY KEY REFERENCES app_users(id) ON DELETE CASCADE,
  status TEXT NOT NULL DEFAULT 'free'
    CHECK (status IN ('free', 'pending_review', 'active', 'rejected', 'expired')),
  activated_at TIMESTAMPTZ,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS learning_usage (
  id BIGSERIAL PRIMARY KEY,
  app_user_id UUID NOT NULL REFERENCES app_users(id) ON DELETE CASCADE,
  chapter_number SMALLINT NOT NULL CHECK (chapter_number BETWEEN 1 AND 42),
  activity_type TEXT NOT NULL DEFAULT 'practice'
    CHECK (activity_type IN ('practice', 'explanation', 'review')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS learning_usage_user_idx
  ON learning_usage (app_user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS payment_submissions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  app_user_id UUID NOT NULL REFERENCES app_users(id) ON DELETE CASCADE,
  proof_storage_key TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending', 'approved', 'rejected')),
  reviewed_by BIGINT,
  reviewed_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS payment_submissions_pending_idx
  ON payment_submissions (created_at) WHERE status = 'pending';

-- Atomic one-time account linking. The application must additionally verify
-- the token hash and expiry in a transaction before inserting telegram_accounts.
-- Keep payment proof files in private object storage, not a public URL.

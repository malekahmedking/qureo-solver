# Shared account and subscription database

This repository now includes the first database migration for a shared PostgreSQL backend.

## Why this exists
The website and Telegram bot must use the **same PostgreSQL database**. Separate local SQLite files do not share account links, subscription state, or usage counts.

## Tables
- `app_users`: one canonical account per learner.
- `telegram_accounts`: links one Telegram account to one portal account.
- `account_link_tokens`: one-time, expiring account-link tokens; only token hashes are stored.
- `subscriptions`: one shared subscription state per learner.
- `learning_usage`: shared learning/practice activity history.
- `payment_submissions`: private payment-proof storage references and admin review state.

## Security requirements
1. Apply `migrations/001_shared_accounts.sql` to a managed PostgreSQL database.
2. Configure both the web service and bot with the same `DATABASE_URL`, stored only as a hosting secret.
3. Never commit database URLs, bot tokens, passwords, or payment-provider credentials.
4. Generate high-entropy one-time Telegram link tokens, store only their SHA-256 hash, and expire them quickly (for example, after 10 minutes).
5. Consume each token exactly once inside a database transaction; reject expired or previously consumed tokens.
6. Keep payment proof objects private; store only their private storage key in this database.
7. Do not store students' external Qureo passwords. The learning features should explain and guide rather than submit school assessments on a student's behalf.

## Not deployed yet
This migration is a schema foundation only. It does not provision a database, configure NimbusApps, or change the running website/bot. Those steps require the hosting provider's PostgreSQL connection details to be added as private environment secrets.

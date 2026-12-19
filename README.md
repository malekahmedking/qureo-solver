# Qureo Learning Portal + Telegram Bot

This repository contains the Telegram bot and the first pieces of the shared-account migration.

## Current status

- Telegram bot: button-based home menu for opening the portal, viewing account status, subscription information, and educational-help boundaries.
- Admin: existing manual payment-proof review and subscription grant/revoke commands.
- Database: the current bot still uses local SQLite. The PostgreSQL migration in `migrations/001_shared_accounts.sql` is a schema foundation; it is **not yet wired into the bot or website**.
- Website: the live NimbusApps site is not part of this repository, so its frontend cannot be safely changed from this codebase yet.
- Learning scope: explanations, practice, and review only; no automated submission or completion of school assessments on a student's behalf.

## Bot configuration

Set these as private environment variables in the bot host (do not commit real values):

- `BOT_TOKEN`: Telegram bot token.
- `ADMIN_ID`: numeric Telegram ID of the administrator.
- `SITE_URL`: portal URL (defaults to the current NimbusApps address).
- `FREE_CHAPTERS`: initial free allowance (defaults to 4).
- `VODAFONE_NUMBER` and `PRICE_TEXT`: payment instructions. Defaults are `01033828612` and `30 جنيه`; override them only in private host settings when needed.

Install dependencies with `pip install -r requirements.txt`, then run `python bot.py`.

## Shared database rollout (not deployed)

1. Provision one managed PostgreSQL database.
2. Apply `migrations/001_shared_accounts.sql` once.
3. Implement and deploy the authenticated web API.
4. Migrate both the website and bot to the same `DATABASE_URL`.
5. Test account linking, atomic usage limits, and admin payment review before enabling paid access.

Do not put database credentials, bot tokens, external account passwords, or payment secrets in source control. Do not collect or store students' external Qureo passwords.

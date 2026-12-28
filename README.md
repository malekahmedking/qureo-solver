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


## Dynamic curriculum commands (administrator only)

The bot now stores curriculum in its local SQLite database. Add each school year, its subjects, and the chapter titles separately; the number of chapters is not fixed.

- `/addyear grade1 | الصف الأول الثانوي`
- `/addsubject grade1 | الرياضيات`
- `/addchapter grade1 | الرياضيات | 1 | الجبر`

Use the same year code when adding its subjects and chapters. Students open **المناهج والفصول**, choose their school year, subject, and chapter. The bot counts each distinct chapter only once per student. The first `FREE_CHAPTERS` distinct chapters are available without payment; after that, the bot displays the 30 EGP Vodafone Cash instructions and accepts a payment-proof image for administrator review.

This curriculum navigation is a working catalog and access counter, not an AI tutor or an integration that submits school assessments. Chapter explanations and practice content still need a separately implemented educational service.


## AI-assisted question learning engine

The `feature/ai-question-engine` branch adds a shared PostgreSQL question bank and connects both the portal tutor and Telegram text questions to the same engine.

Flow:
1. Search verified answers for the selected chapter (exact normalized Arabic match first, then conservative PostgreSQL trigram similarity).
2. If no verified match exists, ask Gemini for a teaching explanation.
3. Send the draft through a separate Gemini review prompt.
4. Save it as reusable only when both model checks pass the configured confidence threshold; otherwise return it for the current learning session without adding it to the verified bank.
5. Future matching questions in that chapter are served from PostgreSQL without another AI call.

This automated review is a quality filter, not a guarantee of correctness. Keep the threshold conservative and review student feedback. Do not use this tutor to complete graded assessments on a student's behalf.

### Required hosting configuration

Both the web portal and Telegram bot must use the **same** managed PostgreSQL `DATABASE_URL`. Add these private environment variables to both services:

- `DATABASE_URL`: same PostgreSQL connection string on both services.
- `GEMINI_API_KEY`: private Gemini API key.
- `GEMINI_MODEL`: model identifier enabled for the Gemini API project (defaults to `gemini-2.5-flash`).
- Optional `QUESTION_MATCH_THRESHOLD`: defaults to `0.88`.
- Optional `ANSWER_VERIFY_THRESHOLD`: defaults to `0.92`.

The portal and bot startup migration lists now include `005_question_bank.sql`. The bot needs PostgreSQL configured; its local SQLite fallback does not contain the shared question-bank schema. Never commit API keys or database credentials.


### Import the existing 711-record question bank

The previous Qureo HTML export contains the legacy `QUREO_DB` array (711 records across chapters 1–42). The content is not committed to this public repository. Keep the original HTML export private and run the importer against a private copy after the matching year, subject, and chapter catalog have been created in PostgreSQL:

```bash
python scripts/import_legacy_qbank.py /private/path/qureo_assistant_v4_gemini_ui.html --year-code grade1 --subject "JavaScript"
```

The importer maps the record chapter number to the selected subject's chapter numbers, preserves lesson/question metadata, imports non-empty answers as legacy verified entries, and reports missing answers, missing chapters, and duplicates. The old export has five records with no answer text, so those are skipped for manual completion.

# Qureo Learning Portal + Telegram Bot

This repository contains the Qureo learning portal and Telegram bot.

## Current status on this branch

- Telegram bot: fixed-button menu, curriculum navigation, manual payment review, and text-question tutor after a chapter is selected.
- Portal: Telegram sign-in, chapter access, payment proof review, and the same tutor endpoint.
- Database: both services use the shared PostgreSQL adapter when `DATABASE_URL` is set. Local SQLite remains only as a development fallback and does not provide the shared tutor bank.
- AI tutor: search the verified chapter question bank first; use Gemini for new questions and a second review pass before saving reusable answers.
- Learning scope: explanations, practice, and review only; the tutor does not log into external Qureo accounts or complete graded assessments for students.

## Bot configuration

Set these as private environment variables in the bot host (do not commit real values):

- `BOT_TOKEN`: Telegram bot token.
- `ADMIN_ID`: numeric Telegram ID of the administrator.
- `SITE_URL`: public portal URL (defaults to the current Blitz address).
- `FREE_CHAPTERS`: initial free allowance (defaults to 4).
- `VODAFONE_NUMBER` and `PRICE_TEXT`: payment instructions. Defaults are `01033828612` and `30 جنيه`; override them only in private host settings when needed.

Install dependencies with `pip install -r requirements.txt`, then run `python bot.py`.

## Shared database rollout (not deployed)

1. Provision one managed PostgreSQL database.
2. Set the same `DATABASE_URL` on both portal and bot services.
3. Set `SESSION_SECRET` and `BOT_TOKEN` on the portal; set `BOT_TOKEN` and `ADMIN_ID` on the bot.
4. Set `GEMINI_API_KEY` and `GEMINI_MODEL` on both services.
5. Both service startup paths apply the repository migrations. Test account linking, chapter access, tutor responses, and payment review before enabling paid access.

Do not put database credentials, bot tokens, external account passwords, or payment secrets in source control. Do not collect or store students' external Qureo passwords.


## Dynamic curriculum commands (administrator only)

The bot now stores curriculum in its local SQLite database. Add each school year, its subjects, and the chapter titles separately; the number of chapters is not fixed.

- `/addyear grade1 | الصف الأول الثانوي`
- `/addsubject grade1 | الرياضيات`
- `/addchapter grade1 | الرياضيات | 1 | الجبر`

Use the same year code when adding its subjects and chapters. Students open **المناهج والفصول**, choose their school year, subject, and chapter. The bot counts each distinct chapter only once per student. The first `FREE_CHAPTERS` distinct chapters are available without payment; after that, the bot displays the 30 EGP Vodafone Cash instructions and accepts a payment-proof image for administrator review.

This curriculum catalog is dynamic; each year can have its own subjects and chapter count. The AI tutor is implemented on this feature branch and is limited to explanations and practice, not assessment submission.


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

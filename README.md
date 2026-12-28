# Qureo Learning Portal + Telegram Bot

This repository contains the Qureo learning portal and Telegram bot.

## Architecture

- **Portal:** FastAPI web service with Telegram login, chapter access, payment proof review, and the learning tutor.
- **Bot:** Telegram background worker with fixed-button navigation, curriculum management, payment review, and text-question tutoring.
- **Database:** one shared PostgreSQL database for portal and bot. Both must use the same private `DATABASE_URL`.
- **Question bank:** chapter-scoped verified answers. Gemini drafts new educational explanations and a separate review pass decides whether an answer can be saved for reuse.

The tutor is for explanations, practice, and review. It does not sign into external Qureo accounts or complete graded assessments on a student's behalf.

## Deploy on Blitz

See [DEPLOYMENT.md](DEPLOYMENT.md) for the full step-by-step instructions.

Use two services from this repository:

- Web service start command: `uvicorn portal.app:app --host 0.0.0.0 --port ${PORT:-8080}`
- Background worker start command: `python bot.py`

Both services need the same PostgreSQL `DATABASE_URL`. The startup code applies migrations 001–005 automatically. The web service exposes `/health` for its health check.

## Environment variables

### Portal service

Required:
- `DATABASE_URL`
- `BOT_TOKEN`
- `BOT_USERNAME`
- `ADMIN_ID`
- `SESSION_SECRET`
- `GEMINI_API_KEY`
- `GEMINI_MODEL`

Recommended:
- `COOKIE_SECURE=1`
- `FREE_CHAPTERS=4`
- `VODAFONE_NUMBER`
- `PRICE_TEXT`
- `PRIVATE_UPLOAD_DIR` on a persistent private disk

### Bot service

Required:
- `DATABASE_URL` (same database as the portal)
- `BOT_TOKEN`
- `ADMIN_ID`
- `GEMINI_API_KEY`
- `GEMINI_MODEL`
- `SITE_URL` (the deployed public portal URL)

Optional:
- `FREE_CHAPTERS=4`
- `VODAFONE_NUMBER`
- `PRICE_TEXT`

Never commit database URLs, bot tokens, Gemini keys, session secrets, or student payment information to GitHub.

## Curriculum management

Use the admin-only bot commands to add curriculum:

- `/addyear grade1 | الصف الأول الثانوي`
- `/addsubject grade1 | الرياضيات`
- `/addchapter grade1 | الرياضيات | 1 | الجبر`

Each school year can have its own subjects and chapter count. The first `FREE_CHAPTERS` distinct chapters are free; reopening the same chapter does not consume another free chapter.

## AI question workflow

1. Search verified answers for the selected chapter (exact normalized Arabic match first, then PostgreSQL trigram similarity).
2. If no verified answer exists, ask Gemini to prepare a teaching explanation.
3. Ask Gemini again in a separate review pass.
4. Save the answer for reuse only if the draft and review pass the configured checks.
5. Future matching questions in that chapter can be served from PostgreSQL without another Gemini call.

This automated review is a quality filter, not a guarantee of correctness. Review feedback and incorrect answers.

Optional tuning:
- `QUESTION_MATCH_THRESHOLD=0.88`
- `ANSWER_VERIFY_THRESHOLD=0.92`

## Importing the legacy question bank

The legacy HTML export is private and must not be committed to this public repository. The importer is:

```bash
python scripts/import_legacy_qbank.py /private/path/to/legacy_export.html --year-code grade1 --subject "اسم المادة"
```

First create the matching year, subject, and chapters in PostgreSQL. The importer reports imported records, missing answers, missing chapters, and duplicates. Verify the mapping before importing into a live student-facing database.

## Payment proof storage

The portal writes uploaded proof files to `PRIVATE_UPLOAD_DIR`. In production this must be a persistent private disk attached to the portal service. Do not use an ephemeral application filesystem or expose the folder publicly.

## Local development

Install dependencies with `pip install -r requirements.txt`. Set the required environment variables in a local, untracked `.env` file. Start the portal with Uvicorn and the bot with `python bot.py`. Do not put real secrets in sample files or commits.

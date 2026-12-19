-- Dynamic curriculum: each school year can have its own subjects and chapter count.
-- Apply after 001_shared_accounts.sql. There is no fixed 42-chapter ceiling.

CREATE TABLE IF NOT EXISTS curriculum_years (
  id BIGSERIAL PRIMARY KEY,
  code TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  sort_order INTEGER NOT NULL DEFAULT 0,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS curriculum_subjects (
  id BIGSERIAL PRIMARY KEY,
  curriculum_year_id BIGINT NOT NULL REFERENCES curriculum_years(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  sort_order INTEGER NOT NULL DEFAULT 0,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  UNIQUE (curriculum_year_id, name)
);

CREATE TABLE IF NOT EXISTS curriculum_chapters (
  id BIGSERIAL PRIMARY KEY,
  subject_id BIGINT NOT NULL REFERENCES curriculum_subjects(id) ON DELETE CASCADE,
  chapter_number INTEGER NOT NULL CHECK (chapter_number > 0),
  title TEXT NOT NULL,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  sort_order INTEGER NOT NULL DEFAULT 0,
  UNIQUE (subject_id, chapter_number)
);

CREATE TABLE IF NOT EXISTS user_curriculum_enrollments (
  app_user_id UUID PRIMARY KEY REFERENCES app_users(id) ON DELETE CASCADE,
  curriculum_year_id BIGINT NOT NULL REFERENCES curriculum_years(id),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE learning_usage
  ADD COLUMN IF NOT EXISTS chapter_id BIGINT REFERENCES curriculum_chapters(id);

ALTER TABLE learning_usage ALTER COLUMN chapter_number DROP NOT NULL;
ALTER TABLE learning_usage DROP CONSTRAINT IF EXISTS learning_usage_chapter_number_check;

CREATE INDEX IF NOT EXISTS curriculum_subjects_year_idx ON curriculum_subjects (curriculum_year_id, sort_order);
CREATE INDEX IF NOT EXISTS curriculum_chapters_subject_idx ON curriculum_chapters (subject_id, sort_order);
CREATE INDEX IF NOT EXISTS learning_usage_chapter_idx ON learning_usage (chapter_id, app_user_id);

-- Existing usage rows remain readable; new rows should reference chapter_id.

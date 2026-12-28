-- Verified, reusable learning answers scoped to the exact curriculum chapter.
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE IF NOT EXISTS question_bank (
  id BIGSERIAL PRIMARY KEY,
  chapter_id BIGINT NOT NULL REFERENCES curriculum_chapters(id) ON DELETE CASCADE,
  question_text TEXT NOT NULL,
  normalized_question TEXT NOT NULL,
  answer_text TEXT NOT NULL,
  explanation TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending', 'verified', 'rejected')),
  verification_score NUMERIC(4,3),
  source TEXT NOT NULL DEFAULT 'ai'
    CHECK (source IN ('ai', 'admin', 'import')),
  model_name TEXT,
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  hit_count BIGINT NOT NULL DEFAULT 0,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (chapter_id, normalized_question)
);
CREATE INDEX IF NOT EXISTS question_bank_verified_chapter_idx
  ON question_bank (chapter_id, status);
CREATE INDEX IF NOT EXISTS question_bank_question_trgm_idx
  ON question_bank USING GIN (normalized_question gin_trgm_ops);

ALTER TABLE question_bank ADD COLUMN IF NOT EXISTS metadata JSONB NOT NULL DEFAULT '{}'::jsonb;

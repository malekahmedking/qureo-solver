CREATE TABLE IF NOT EXISTS chapter_access (
 app_user_id UUID NOT NULL REFERENCES app_users(id) ON DELETE CASCADE,
 chapter_id BIGINT NOT NULL REFERENCES curriculum_chapters(id) ON DELETE CASCADE,
 opened_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 PRIMARY KEY(app_user_id,chapter_id)
);
CREATE INDEX IF NOT EXISTS chapter_access_user_idx ON chapter_access(app_user_id);

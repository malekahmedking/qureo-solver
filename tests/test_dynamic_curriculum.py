import os
import tempfile
import unittest


class DynamicCurriculumTests(unittest.TestCase):
    def test_grade_specific_catalog_and_four_unique_free_chapters(self):
        with tempfile.TemporaryDirectory() as folder:
            os.environ["DB_PATH"] = os.path.join(folder, "test.sqlite3")
            import db

            db.DB_PATH = os.environ["DB_PATH"]
            db.init()

            year_id = db.add_year("grade-test", "سنة تجريبية")
            subject_id = db.add_subject(year_id, "رياضيات")
            chapter_ids = [
                db.add_chapter(subject_id, number, f"فصل {number}")
                for number in range(1, 6)
            ]

            user = db.get_or_create_user(123456789)
            self.assertEqual(len(db.list_years()), 1)
            self.assertEqual(len(db.list_subjects(year_id)), 1)
            self.assertEqual(len(db.list_chapters(subject_id)), 5)

            for chapter_id in chapter_ids[:4]:
                allowed, count = db.open_chapter_for_user(user["id"], chapter_id, 4)
                self.assertTrue(allowed)
            self.assertEqual(db.chapter_access_count(user["id"]), 4)

            allowed, count = db.open_chapter_for_user(user["id"], chapter_ids[4], 4)
            self.assertFalse(allowed)
            self.assertEqual(count, 4)

            # Reopening an already-used free chapter must not consume another slot.
            allowed, count = db.open_chapter_for_user(user["id"], chapter_ids[0], 4)
            self.assertTrue(allowed)
            self.assertEqual(count, 4)

            db.set_paid(user["id"], True)
            allowed, count = db.open_chapter_for_user(user["id"], chapter_ids[4], 4)
            self.assertTrue(allowed)
            self.assertEqual(count, 5)


if __name__ == "__main__":
    unittest.main()

import unittest
from learning_engine import normalize_question

class LearningEngineNormalizationTests(unittest.TestCase):
    def test_arabic_alef_and_diacritics(self):
        self.assertEqual(normalize_question("إِنَّ الْإِجَابَةَ؟"), "ان الاجابة")
    def test_punctuation_and_spacing(self):
        self.assertEqual(normalize_question("ما   هو،   التمثيل؟"), "ما هو التمثيل")

if __name__ == "__main__":
    unittest.main()

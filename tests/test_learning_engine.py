import unittest
from learning_engine import normalize_question
from scripts.import_legacy_qbank import extract_legacy_bank, flatten_parts

class LearningEngineNormalizationTests(unittest.TestCase):
    def test_arabic_alef_and_diacritics(self):
        self.assertEqual(normalize_question("إِنَّ الْإِجَابَةَ؟"), "ان الاجابة")

    def test_punctuation_and_spacing(self):
        self.assertEqual(normalize_question("ما   هو،   التمثيل؟"), "ما هو التمثيل")

class LegacyBankImportTests(unittest.TestCase):
    def test_extract_balanced_json_even_with_brackets_in_code_strings(self):
        html = 'const QUREO_DB = [{"c":1,"q":[{"c":"let x = [1,2];"}],"a":["answer"]}];'
        records = extract_legacy_bank(html)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["c"], 1)

    def test_flatten_mixed_text_and_code_parts(self):
        self.assertEqual(flatten_parts(["اكتب الكود", {"c":"console.log(1);"}]),
                         "اكتب الكود\nconsole.log(1);")

if __name__ == "__main__":
    unittest.main()

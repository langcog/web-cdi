from django.test import SimpleTestCase

from cdi_forms.views.utils import language_map


class LanguageMapTest(SimpleTestCase):
    def test_languages_name(self):
        self.assertEqual(language_map("English"), "en")
        self.assertEqual(language_map("French Quebec"), "fr-ca")

    def test_serbian_dialects_share_one_interface_language(self):
        # neither dialect is a LANGUAGES name; both come from LANGUAGE_DICT
        self.assertEqual(language_map("Serbian Ekavian"), "sr-latn")
        self.assertEqual(language_map("Serbian Ijekavian"), "sr-latn")

    def test_unknown_language(self):
        with self.assertRaises(AssertionError):
            language_map("Klingon")

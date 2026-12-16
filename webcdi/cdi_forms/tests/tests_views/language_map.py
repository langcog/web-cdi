from django.contrib.staticfiles import finders
from django.test import SimpleTestCase
from django.utils import translation
from django.utils.translation import gettext

from cdi_forms.views.utils import language_map


class LanguageMapTest(SimpleTestCase):
    def test_languages_name(self):
        self.assertEqual(language_map("English"), "en")
        self.assertEqual(language_map("French Quebec"), "fr-ca")

    def test_serbian_dialects_get_their_own_interface_language(self):
        # neither dialect is a LANGUAGES name; both come from LANGUAGE_DICT
        self.assertEqual(language_map("Serbian Ekavian"), "sr-latn")
        self.assertEqual(language_map("Serbian Ijekavian"), "sr-latn-ijekavsk")

    def test_unknown_language(self):
        with self.assertRaises(AssertionError):
            language_map("Klingon")


class SerbianInterfaceTest(SimpleTestCase):
    def test_each_dialect_has_its_own_catalog(self):
        with translation.override("sr-latn"):
            self.assertEqual(gettext("Grandparent(s)"), "Baka i/ili deka")
        with translation.override("sr-latn-ijekavsk"):
            self.assertEqual(gettext("Grandparent(s)"), "Baka i/ili djed")

    def test_ijekavian_django_messages_are_latin(self):
        # without the locale alias in settings these fell back to Django's
        # Cyrillic "sr" catalog ("Ово поље се мора попунити.")
        with translation.override("sr-latn-ijekavsk"):
            self.assertEqual(
                gettext("This field is required."), "Ovo polje se mora popuniti."
            )

    def test_instruction_images_exist(self):
        # cdi_form.html builds 'images/<language code>_<name>.png'
        for language in ("Serbian Ekavian", "Serbian Ijekavian"):
            code = language_map(language)
            for name in ("understands-yes-get", "says-yes-ball_WS"):
                path = f"images/{code}_{name}.png"
                self.assertTrue(finders.find(path), path)

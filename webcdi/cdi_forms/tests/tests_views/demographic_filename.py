import os
from types import SimpleNamespace

from django.test import SimpleTestCase

from cdi_forms.utils import get_demographic_filename


class NoDemographicsFilenameTest(SimpleTestCase):
    """Opt-out studies use <language>_no_demographics.json, spaces as underscores."""

    def opted_out(self, language):
        return SimpleNamespace(
            demographic_opt_out=True, instrument=SimpleNamespace(language=language)
        )

    def test_one_word_language(self):
        path = get_demographic_filename(self.opted_out("English"))
        self.assertTrue(path.endswith("/English_no_demographics.json"))
        self.assertTrue(os.path.isfile(path))

    def test_serbian_dialects(self):
        for language in ("Serbian Ekavian", "Serbian Ijekavian"):
            with self.subTest(language=language):
                path = get_demographic_filename(self.opted_out(language))
                self.assertTrue(
                    path.endswith(f"/{language.replace(' ', '_')}_no_demographics.json")
                )
                self.assertTrue(os.path.isfile(path))

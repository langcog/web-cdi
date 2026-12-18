from django.core.management import call_command
from django.test import TestCase, override_settings

from cdi_forms.models import Instrument_Forms
from researcher_UI.models import Instrument, InstrumentFamily, InstrumentScore

# Families marked "test_site_only" in instrument_families.json are loaded on the
# test site (staging) and in development, but not on production, until they are
# ready for researchers (instruments under review, e.g. Turkish and Serbian).
HIDDEN = ["Turkish Long", "Serbian Long"]


class TestSiteOnlyInstrumentsTest(TestCase):
    def setUp(self):
        # earlier migrations may already have loaded them into the test database
        Instrument.objects.filter(family__name__in=HIDDEN).delete()
        InstrumentFamily.objects.filter(name__in=HIDDEN).delete()

    @override_settings(INCLUDE_TEST_SITE_ONLY_INSTRUMENTS=False)
    def test_production_skips_test_site_only_families(self):
        call_command("01_populate_instrument_family")
        call_command("02_populate_instrument")
        call_command("03_populate_scoring")
        call_command("06_populate_items", language="Turkish", form="WG")
        call_command("06_populate_items", language="Serbian Ekavian", form="WS")

        self.assertFalse(InstrumentFamily.objects.filter(name__in=HIDDEN).exists())
        hidden = ["Turkish_WG", "Turkish_WS", "Serbian_Ekavian_WG", "Serbian_Ekavian_WS",
                  "Serbian_Ijekavian_WG", "Serbian_Ijekavian_WS"]
        self.assertFalse(Instrument.objects.filter(name__in=hidden).exists())
        self.assertFalse(InstrumentScore.objects.filter(instrument__name__in=hidden).exists())
        self.assertFalse(Instrument_Forms.objects.filter(instrument__name__in=hidden).exists())
        # everything else still loads
        self.assertTrue(Instrument.objects.filter(name="English_WS").exists())

    @override_settings(INCLUDE_TEST_SITE_ONLY_INSTRUMENTS=True)
    def test_test_site_loads_them(self):
        call_command("01_populate_instrument_family")
        call_command("02_populate_instrument")

        self.assertEqual(InstrumentFamily.objects.filter(name__in=HIDDEN).count(), 2)
        self.assertEqual(Instrument.objects.filter(family__name__in=HIDDEN).count(), 6)

    def test_only_families_under_review_are_hidden(self):
        from webcdi.instrument_data import test_site_only_families

        self.assertEqual(sorted(test_site_only_families()), sorted(HIDDEN))

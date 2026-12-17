from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, tag
from django.utils import timezone, translation

from cdi_forms.models import Instrument_Forms
from cdi_forms.scores import update_summary_scores
from researcher_UI.models import (Administration, Instrument, Study,
                                  SummaryData, administration_data)


@tag("scoring")
class SerbianComplexityTest(TestCase):
    """Serbian WS complexity items record the level chosen; "Complexity" counts
    the items answered beyond the first (simplest) answer (decision 2026-12-17).

    Each item's printed answers run from simplest (1) to most complex, then
    "doesn't say these yet"; items 13-14 are "can't / can" (no; yes).
    """

    @classmethod
    def setUpTestData(cls):
        # Choices.choice_set is translated (modeltranslation): lookups use the
        # active language's column, and earlier tests can leave one active
        with translation.override("en"):
            for dialect in ("Serbian Ekavian", "Serbian Ijekavian"):
                for command in ("01_populate_instrument_family", "02_populate_instrument",
                                "03_populate_scoring", "05_populate_choices",
                                "06_populate_items"):
                    args = [] if command in ("01_populate_instrument_family",
                                             "05_populate_choices") else ["-l", dialect, "-f", "WS"]
                    call_command(command, *args)
        cls.user = User.objects.create_user(username="serbian", password="x-test-only")

    def items(self, name):
        return {
            f.item: f for f in Instrument_Forms.objects.filter(
                instrument__name=name, item_type="complexity").select_related("choices")
        }

    def test_each_item_records_its_levels(self):
        for name in ("Serbian_Ekavian_WS", "Serbian_Ijekavian_WS"):
            with self.subTest(name=name), translation.override("en"):
                choices = {k: f.choices.choice_set for k, f in self.items(name).items()}
                self.assertEqual(len(choices), 14)
                self.assertEqual(choices["complexity_01"], "1; 2; 3; not yet")
                self.assertEqual(choices["complexity_05"], "1; 2; not yet")
                self.assertEqual(choices["complexity_11"], "1; 2; 3; 4; not yet")
                self.assertEqual(choices["complexity_13"], "no; yes")
                self.assertEqual(choices["complexity_14"], "no; yes")

    def test_complexity_counts_answers_beyond_the_first(self):
        name = "Serbian_Ekavian_WS"
        study = Study.objects.create(researcher=self.user, name="sr",
                                     instrument=Instrument.objects.get(name=name))
        admin = Administration.objects.create(
            study=study, subject_id=1, repeat_num=1, url_hash="sr".ljust(64, "x"),
            completed=True, due_date=timezone.now())
        items = self.items(name)
        answers = {
            "complexity_01": "1",        # simplest: not counted
            "complexity_02": "2",        # counted
            "complexity_11": "4",        # most complex: counted
            "complexity_05": "not yet",  # not counted
            "complexity_13": "yes",      # counted
            "complexity_14": "no",       # not counted
        }
        administration_data.objects.bulk_create(
            administration_data(administration=admin, item_ID=items[k].itemID, value=v)
            for k, v in answers.items())
        update_summary_scores(admin)
        self.assertEqual(
            SummaryData.objects.get(administration=admin, title="Complexity").value, "3")

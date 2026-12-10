import os
from io import StringIO
from unittest import mock

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from cdi_forms.cat_forms.models import CatResponse
from researcher_UI.models import Administration, Instrument, Study


class SeedSyntheticDataTest(TestCase):
    """The public test site's data (#810): made up, scored, never mixed into real data."""

    fixtures = [
        "researcher_UI/fixtures/researcher_UI_test_fixtures.json",
        "cdi_forms/fixtures/cdi_forms_test_fixtures.json",
    ]

    def seed(self, **env):
        with mock.patch.dict(os.environ, env):
            call_command("seed_synthetic_data", completed=2, not_started=1, stdout=StringIO())

    def test_refuses_a_database_that_has_groups(self):
        self.assertTrue(Study.objects.exists())
        with self.assertRaises(CommandError):
            self.seed()
        self.assertFalse(User.objects.filter(username="demo-researcher").exists())

    def test_fills_an_empty_database(self):
        Study.objects.all().delete()
        self.seed(SYNTHETIC_RESEARCHER_PASSWORD="test-only-pw")

        self.assertEqual(Study.objects.count(), Instrument.objects.count())
        researcher = User.objects.get(username="demo-researcher")
        self.assertTrue(researcher.check_password("test-only-pw"))
        self.assertFalse(User.objects.get(username="staging-admin").has_usable_password())
        self.assertTrue(User.objects.get(username="staging-admin").is_superuser)

        ws = Study.objects.get(instrument__language="English", instrument__form="WS")
        self.assertEqual(ws.administration_set.filter(completed=True).count(), 2)
        self.assertEqual(ws.administration_set.filter(completed=False).count(), 1)
        done = ws.administration_set.filter(completed=True)
        self.assertTrue(all(a.scored for a in done))
        self.assertTrue(all(a.administration_data_set.exists() for a in done))

        cat = Administration.objects.filter(study__instrument__form="CAT", completed=True)
        self.assertTrue(cat.exists())
        self.assertEqual(CatResponse.objects.filter(administration__in=cat).count(), cat.count())
        self.assertTrue(all(a.scored for a in cat))

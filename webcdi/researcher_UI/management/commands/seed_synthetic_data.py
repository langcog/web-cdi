"""Fill an empty database with made-up researchers, groups and responses.

For the public test site (staging): every value is random, so nothing in it
came from a real participant. Refuses to run if any group already exists, so
it can't mix synthetic rows into real data.

Passwords come from the environment, never the command line:
SYNTHETIC_ADMIN_PASSWORD (superuser "staging-admin") and
SYNTHETIC_RESEARCHER_PASSWORD ("demo-researcher"). A missing one leaves that
account without a usable password.
"""

import datetime
import os
import random

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from brookes.models import BrookesCode
from cdi_forms.cat_forms.models import CatResponse
from cdi_forms.models import BackgroundInfo, Instrument_Forms
from researcher_UI.models import (Administration, Instrument, InstrumentFamily,
                                  Researcher, Study, administration_data)
from researcher_UI.models.study_model import default_minimum_time
from researcher_UI.utils.random_url_generator import random_url_generator

ADMIN_USERNAME = "staging-admin"
RESEARCHER_USERNAME = "demo-researcher"
INCOMES = ["<25000", "25000-50000", "50000-75000", "75000-100000", "100000-125000"]


def make_user(username, password_env, **fields):
    user = User.objects.create_user(username, email=f"{username}@example.com", **fields)
    password = os.environ.get(password_env)
    if password:
        user.set_password(password)
    else:
        user.set_unusable_password()
    user.save()
    return user


def make_researcher():
    user = make_user(RESEARCHER_USERNAME, "SYNTHETIC_RESEARCHER_PASSWORD",
                     first_name="Demo", last_name="Researcher")
    researcher, _ = Researcher.objects.get_or_create(user=user)
    researcher.institution = "Synthetic Data University"
    researcher.position = "Test account"
    researcher.save()
    researcher.allowed_instrument_families.set(InstrumentFamily.objects.all())
    researcher.allowed_instruments.set(Instrument.objects.all())
    for family in InstrumentFamily.objects.filter(chargeable=True):
        BrookesCode.objects.create(
            researcher=user, instrument_family=family, applied=timezone.now()
        )
    return user


def add_administrations(study, completed, not_started):
    """`completed` scored-ready administrations plus `not_started` open links."""
    instrument = study.instrument
    items = list(Instrument_Forms.objects.filter(instrument=instrument).select_related("choices"))
    now = timezone.now()
    for subject_id in range(1, completed + not_started + 1):
        done = subject_id <= completed
        admin = Administration.objects.create(
            study=study, subject_id=subject_id, repeat_num=1,
            url_hash=random_url_generator(),
            due_date=now + datetime.timedelta(days=study.test_period),
            completed=done, completedBackgroundInfo=done, completedSurvey=done,
            completed_date=now if done else None,
        )
        if not done:
            continue
        BackgroundInfo.objects.create(
            administration=admin,
            age=random.randint(instrument.min_age, instrument.max_age),
            sex=random.choices(["M", "F", "O"], weights=[49, 49, 2])[0],
            birth_order=random.randint(1, 4),
            multi_birth_boolean=0, birth_weight_lb=round(random.uniform(5.5, 9.5), 1),
            born_on_due_date=0,
            mother_education=random.randint(10, 20), father_education=random.randint(10, 20),
            mother_yob=random.randint(1980, 1998), father_yob=random.randint(1978, 1998),
            annual_income=random.choice(INCOMES), caregiver_info=2,
            other_languages_boolean=0, ear_infections_boolean=0, hearing_loss_boolean=0,
            vision_problems_boolean=0, illnesses_boolean=0, services_boolean=0,
            worried_boolean=0, learning_disability_boolean=0,
        )
        if instrument.form in settings.CAT_FORMS:
            asked = random.sample(items, min(25, len(items)))
            CatResponse.objects.create(
                administration=admin,
                administered_words=[i.definition for i in asked],
                administered_items=[i.pk for i in asked],
                administered_responses=[random.random() < 0.5 for _ in asked],
                est_theta=max(-3.0, min(3.0, random.gauss(0, 1))),
            )
            continue
        # each child gets their own chance of "yes", so scores spread out
        p = random.uniform(0.1, 0.9)
        answers = []
        for item in items:
            choices = [c.strip() for c in (item.choices.choice_set if item.choices else "").split(";") if c.strip()]
            if choices and random.random() < p:
                answers.append(administration_data(
                    administration=admin, item_ID=item.itemID, value=random.choice(choices)
                ))
        administration_data.objects.bulk_create(answers)


class Command(BaseCommand):
    help = "Fill an empty database with synthetic researchers, groups and responses."

    def add_arguments(self, parser):
        parser.add_argument("--completed", type=int, default=10,
                            help="completed administrations per group (default 10)")
        parser.add_argument("--not-started", type=int, default=3,
                            help="unused links per group (default 3)")

    def handle(self, *args, **options):
        if Study.objects.exists():
            raise CommandError("This database already has groups; synthetic data only goes into an empty one.")
        if not Instrument.objects.exists():
            raise CommandError("No instruments: run load_instruments first.")
        with transaction.atomic():
            make_user(ADMIN_USERNAME, "SYNTHETIC_ADMIN_PASSWORD",
                      is_staff=True, is_superuser=True)
            researcher = make_researcher()
            for instrument in Instrument.objects.order_by("language", "form"):
                study = Study.objects.create(
                    researcher=researcher,
                    name=f"Demo {instrument.language} {instrument.form}"[:51],
                    instrument=instrument,
                    min_age=instrument.min_age, max_age=instrument.max_age,
                    timing=default_minimum_time(instrument.form),
                )
                add_administrations(study, options["completed"], options["not_started"])
        call_command("update_summary_data", stdout=self.stdout)
        self.stdout.write(
            f"SYNTHETIC: {Study.objects.count()} groups, "
            f"{Administration.objects.filter(completed=True).count()} completed administrations, "
            f"{Administration.objects.filter(completed=True, scored=True).count()} scored"
        )

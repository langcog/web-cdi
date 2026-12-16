"""Serbian (Latin, Ijekavian) choice labels: the modeltranslation column for
"sr-latn-ijekavsk", filled from cdi_form_csv/choice_options.csv (same pattern
as 0097 for the Ekavian "sr-latn")."""

import os

import pandas as pd
from django.conf import settings
from django.db import migrations, models


def update_choices(apps, schema_editor):
    Choices = apps.get_model("cdi_forms", "Choices")
    path = os.path.realpath(settings.BASE_DIR + "/cdi_form_csv/choice_options.csv")
    data = pd.read_csv(path, sep=",").fillna("")
    fields = {f.name for f in Choices._meta.get_fields()}
    for _, row in data.iterrows():
        values = {k: v for k, v in dict(row).items() if k in fields and k != "choice_set"}
        Choices.objects.update_or_create(choice_set=row["choice_set"], defaults=values)


class Migration(migrations.Migration):

    dependencies = [
        ("cdi_forms", "0097_choices_choice_set_sr_latn"),
    ]

    operations = [
        migrations.AddField(
            model_name="choices",
            name="choice_set_sr_latn_ijekavsk",
            field=models.CharField(max_length=101, null=True),
        ),
        migrations.RunPython(update_choices, migrations.RunPython.noop),
    ]

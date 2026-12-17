"""The instrument registries (static/json/instrument_families.json and
instruments.json), as the loading commands see them.

A family marked "test_site_only": true is loaded on the test site (staging)
and in development, but not on production, so instruments under review
(sent to native-speaker reviewers on staging) can't be picked by researchers
on webcdi.org. Removing the flag publishes them: it changes the instrument
data, so the next production deploy loads them.
"""

import json
import os

from django.conf import settings


def _load(name):
    path = os.path.join(settings.BASE_DIR, "static", "json", name)
    with open(path, encoding="utf8") as f:
        return json.load(f)


def test_site_only_families():
    return [f["name"] for f in _load("instrument_families.json") if f.get("test_site_only")]


def _hidden_families():
    return set() if settings.INCLUDE_TEST_SITE_ONLY_INSTRUMENTS else set(test_site_only_families())


def instrument_families():
    hidden = _hidden_families()
    return [f for f in _load("instrument_families.json") if f["name"] not in hidden]


def instruments():
    hidden = _hidden_families()
    return [i for i in _load("instruments.json") if i.get("family") not in hidden]

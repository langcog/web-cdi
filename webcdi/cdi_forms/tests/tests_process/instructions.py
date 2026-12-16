import datetime
import json
from unittest import mock

from django.contrib.auth.models import User
from django.test import LiveServerTestCase, tag
from django.urls import reverse
from django.utils import timezone
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.support.ui import WebDriverWait

from cdi_forms.models import BackgroundInfo
from researcher_UI.models import Administration, Instrument, Study
from researcher_UI.tests.utils import LiveServerFixturesMixin


@tag("selenium")
class InstructionsCollapseTest(LiveServerFixturesMixin, LiveServerTestCase):
    """Item-page instructions open the first time they are shown, stay closed on
    later pages that repeat them, and open again when the text changes. A
    parent's own Hide/Show choice for that text is kept."""

    host = "web"
    fixtures = [
        "researcher_UI/fixtures/researcher_UI_test_fixtures.json",
        "cdi_forms/fixtures/cdi_forms_test_fixtures.json",
    ]
    # English WS: sections 1-22 are the word list (one set of instructions);
    # 25-26 are word forms (another)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        options = Options()
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        cls.selenium = webdriver.Remote("http://selenium:4444", options=options)
        cls.selenium.implicitly_wait(1)

    @classmethod
    def tearDownClass(cls):
        # the container's browser runs one session at a time
        cls.selenium.quit()
        super().tearDownClass()

    def setUp(self):
        user = User.objects.create_user(username="researcher", password="pw")
        self.study = Study.objects.create(
            researcher=user,
            name="Instructions",
            instrument=Instrument.objects.get(name="English_WS"),
            timing=0,
        )

    def new_administration(self, subject_id):
        administration = Administration.objects.create(
            study=self.study,
            subject_id=subject_id,
            repeat_num=1,
            url_hash=f"{subject_id:064d}",
            completed=False,
            completedBackgroundInfo=True,
            due_date=timezone.now() + datetime.timedelta(days=14),
        )
        BackgroundInfo.objects.create(administration=administration, age=24)
        return administration

    def open_section(self, administration, section):
        url = reverse(
            "update_administration_section",
            kwargs={"hash_id": administration.url_hash, "section": section},
        )
        self.selenium.get(f"{self.live_server_url}{url}")
        # the page script has run once the toggle says which way it is
        WebDriverWait(self.selenium, 10).until(
            lambda d: d.find_element(By.ID, "section_instructions_title").get_attribute(
                "aria-expanded"
            )
            in ("true", "false")
            and d.execute_script("return document.readyState") == "complete"
        )

    def instructions_open(self, selector="[id^=sectionInstructions]"):
        box = self.selenium.find_element(By.CSS_SELECTOR, selector)
        return "show" in box.get_attribute("class").split()

    def click_toggle(self):
        was_open = self.instructions_open()
        self.selenium.execute_script(
            "document.getElementById('section_instructions_title').click()"
        )
        WebDriverWait(self.selenium, 10).until(
            lambda d: self.instructions_open() != was_open
            and d.find_element(By.ID, "section_instructions_title").get_attribute(
                "aria-expanded"
            )
            == ("false" if was_open else "true")
        )

    def assertOpen(self, administration, section, expected):
        self.open_section(administration, section)
        self.assertEqual(
            self.instructions_open(), expected, f"section {section} instructions open"
        )

    def test_instructions_collapse_once_seen(self):
        first = self.new_administration(1)
        self.assertOpen(first, 1, True)  # first time shown
        self.assertOpen(first, 2, False)  # same text again
        self.click_toggle()  # the parent opens them
        self.assertOpen(first, 3, True)  # their choice is kept
        self.click_toggle()  # and closes them again
        self.assertOpen(first, 4, False)
        self.assertOpen(first, 25, True)  # new text
        self.assertOpen(first, 26, False)
        self.assertOpen(first, 1, False)  # back to the word list: still seen

        # another administration in the same browser starts afresh
        second = self.new_administration(2)
        self.assertOpen(second, 2, True)

    def test_group_instructions_collapse_on_their_own(self):
        # a group (heading + instructions shared by sections 3-4) has its own box
        real_loads = json.loads
        group = {"id": "grammar", "title": "GRAMMAR WORDS", "text": "About grammar."}

        def loads_with_group(text, *args, **kwargs):
            data = real_loads(text, *args, **kwargs)
            if isinstance(data, dict) and "parts" in data:
                for section in data["parts"][0]["types"][0]["sections"][2:4]:
                    section["group"] = group
            return data

        administration = self.new_administration(3)
        group_box = "#groupInstructionsgrammar"
        with mock.patch("cdi_forms.views.administration_views.json.loads", loads_with_group):
            self.assertOpen(administration, 1, True)
            self.open_section(administration, 3)
            self.assertFalse(self.instructions_open())  # the section's, seen on 1
            self.assertTrue(self.instructions_open(group_box))  # the group's, first time
            self.open_section(administration, 4)
            self.assertFalse(self.instructions_open())
            self.assertFalse(self.instructions_open(group_box))

from django.test import SimpleTestCase

from cdi_forms.templatetags.bleach_markdown import bleach_markdown


class BleachMarkdownTest(SimpleTestCase):
    """Item definitions shown as checkbox labels (and in the PDFs) go through
    bleach_markdown. Line breaks, small print and underlines in item text
    (Serbian: the situation under an example verb; section B's underlined
    words) must survive; anything else unsafe is still stripped."""

    def test_keeps_line_breaks_small_and_underline(self):
        html = bleach_markdown("pasti (Pade!)<br /><small>Dijete je primijetilo.</small> i <u>kaže</u>")
        self.assertIn("<br>", html)
        self.assertIn("<small>Dijete je primijetilo.</small>", html)
        self.assertIn("<u>kaže</u>", html)

    def test_still_strips_scripts_and_attributes(self):
        html = bleach_markdown('<small onclick="x()">a</small><script>steal()</script>')
        self.assertNotIn("onclick", html)
        self.assertNotIn("<script", html)

from django.test import SimpleTestCase

from cdi_forms.views.administration_views import AdministrationUpdateView
from cdi_forms.views.utils import cdi_items


def item(definition, choices="simple; complex; neither"):
    return {
        "itemID": "item_1",
        "item": "complexity_01",
        "enabler": None,
        "enable_response": None,
        "definition": definition,
        "choices__choice_set": choices,
        "choices__choice_set_tr": choices,
    }


class ComplexityLabelTest(SimpleTestCase):
    """A complexity item with a bold question shows only the question as its
    label; its options become the answer buttons and are not repeated."""

    def build(self, obj):
        # the form pages and the summary/PDF views each build items
        view = AdministrationUpdateView.cdi_items(None, [dict(obj)], "radiobutton", {}, "complexity")
        other = cdi_items([dict(obj)], "radiobutton", {}, "complexity")
        return view[0], other[0]

    def test_bold_question_is_the_whole_label(self):
        obj = item("<b>Annesini ararken hangisini söyler?</b><br />Anne\\Anne nerde?\\Hiçbirini demiyor")
        for built in self.build(obj):
            self.assertEqual(built["text"], "<b>Annesini ararken hangisini söyler?</b>")
            self.assertEqual(
                [c[0] for c in built["choices"]], ["Anne", "Anne nerde?", "Hiçbirini demiyor"]
            )
            self.assertEqual([c[1] for c in built["choices"]], ["simple", "complex", "neither"])

    def test_without_a_question_the_label_is_unchanged(self):
        # English-style items: the definition is just the options
        obj = item("Two shoe \\ Two shoes", choices="simple; complex")
        for built in self.build(obj):
            self.assertEqual(built["text"], "Two shoe \\ Two shoes")
            self.assertEqual([c[1] for c in built["choices"]], ["simple", "complex"])

import json
import logging
import math
import os
import re
from typing import Any, Dict, List

import requests
from django.conf import settings
from django.http import HttpRequest, HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone, translation
from django.views.generic import DetailView, UpdateView
from ipware.ip import get_client_ip

from cdi_forms.models import Instrument_Forms
from cdi_forms.utils import unicode_csv_reader
from cdi_forms.views.utils import (PROJECT_ROOT, answered_parts,
                                   get_administration_instance, has_backpage,
                                   language_map, model_map, prefilled_cdi_data)
from researcher_UI.models import (Administration, PaymentCode,
                                  administration_data, ip_address)

logger = logging.getLogger("debug")


class AdministrationByHashMixin:
    """Fetches the Administration by URL hash once per request (dispatch, the
    generic views and get_context_data all ask for it)."""

    def get_object(self, queryset=None):
        if not getattr(self, "object", None):
            self.object = get_object_or_404(
                Administration.objects.select_related(
                    "study__instrument", "study__demographic", "backgroundinfo"
                ).filter(is_active=True, study__active=True),
                url_hash=self.kwargs["hash_id"],
            )
        return self.object


class AdministrationSummaryView(AdministrationByHashMixin, DetailView):
    model = Administration
    template_name = "cdi_forms/administration_summary.html"

    def get_context_data(self, **kwargs: Any) -> Dict[str, Any]:
        ctx = super().get_context_data(**kwargs)

        # Get redirect button
        if self.object.study.redirect_boolean:
            redirect_url = self.object.study.redirect_url.replace(
                "{{source_id}}", str(self.object.backgroundinfo.source_id)
            ).replace("{{event_id}}", str(self.object.backgroundinfo.event_id))
            if self.object.study.direct_redirect_boolean:
                ctx["redirect_url"] = redirect_url
            else:
                data = self.object.study.json_redirect
                for item in data:
                    data[item] = (
                        data[item]
                        .replace(
                            "{{source_id}}", str(self.object.backgroundinfo.source_id)
                        )
                        .replace(
                            "{{event_id}}", str(self.object.backgroundinfo.event_id)
                        )
                    )
                r = requests.post(redirect_url, data=data)
                ctx["redirect_url"] = str(r.content, "UTF-8")

        # calc gift data
        ctx["gift_code"] = None
        ctx["gift_amount"] = None
        if self.object.study.allow_payment and self.object.bypass is None:
            amazon_urls = settings.AMAZON_GIFT_CARD_URLS
            url_obj = amazon_urls.get(self.object.study.instrument.language)
            if url_obj is None:
                url_obj = amazon_urls.get("English")
            if PaymentCode.objects.filter(hash_id=self.object.url_hash).exists():
                gift_card = PaymentCode.objects.get(hash_id=self.object.url_hash)

                ctx["gift_card"] = gift_card
                ctx["gift_code"] = gift_card.gift_code
                ctx["gift_amount"] = "${:,.2f}".format(gift_card.gift_amount)
                ctx["payment_type"] = gift_card.payment_type

                if gift_card.payment_type == "Amazon":
                    ctx["payment_type_url"] = "www.amazon.com"
                    ctx["redeem_url"] = url_obj["redeem_url"]
                    ctx["legal_url"] = url_obj["legal_url"]
                if gift_card.payment_type == "Tango":
                    ctx["payment_type_url"] = "www.rewardlink.io/r/1/"
                    ctx["redeem_url"] = None
                    ctx["legal_url"] = None

            else:
                ctx["gift_card"] = "ran out"
                ctx["gift_code"] = "ran out"
                ctx["gift_amount"] = "ran out"
                ctx["redeem_url"] = None
                ctx["legal_url"] = None

        prefilled_data = prefilled_cdi_data(self.object)
        if self.object.study.show_my_answers_boolen:
            ctx["answers"] = answered_parts(prefilled_data["parts"])

        # calculate graph data
        ctx["cdi_items"] = prefilled_data["cdi_items"]
        cdi_items = json.loads(ctx["cdi_items"])
        categories = {}

        categories_data = list(
            unicode_csv_reader(
                open(
                    os.path.realpath(
                        settings.BASE_DIR + "/static/data_csv/word_categories.csv"
                    ),
                    encoding="utf8",
                )
            )
        )

        col_names = categories_data[0]
        nrows = len(categories_data)
        get_row = lambda row: categories_data[row]
        categories = {}
        for row in range(1, nrows):
            row_values = get_row(row)
            if len(row_values) > 1:
                if row_values[col_names.index(self.object.study.instrument.name)]:
                    mapped_name = row_values[
                        col_names.index(self.object.study.instrument.name)
                    ]
                else:
                    mapped_name = row_values[col_names.index("id")]
                categories[row_values[col_names.index("id")]] = {
                    "produces": 0,
                    "understands": 0,
                    "count": 0,
                    "mappedName": mapped_name,
                }
        for row in cdi_items:
            if row["item_type"] == "word":
                categories[row["category"]]["count"] += 1

        prefilled_data_list = administration_data.objects.filter(
            administration=self.object
        ).values("item_ID", "value")
        word_categories = dict(
            Instrument_Forms.objects.filter(
                instrument=self.object.study.instrument, item_type="word"
            ).values_list("itemID", "category")
        )
        for item in prefilled_data_list:
            category = word_categories.get(item["item_ID"])
            if category is not None:
                if item["value"] == "produces":
                    categories[category]["produces"] += 1
                    categories[category]["understands"] += 1
                if item["value"] == "understands":
                    categories[category]["understands"] += 1

        ctx["graph_data"] = categories
        ctx["language_code"] = settings.LANGUAGE_DICT[
            self.object.study.instrument.language
        ]

        return ctx

    def get_template_names(self) -> List[str]:
        if not self.object.completed:
            return ["cdi_forms/expired.html"]
        else:
            return ["cdi_forms/administration_summary.html"]

    def dispatch(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        self.get_object()
        language = language_map(self.get_object().study.instrument.language)
        translation.activate(language)
        request.LANGUAGE_CODE = translation.get_language()
        return super().dispatch(request, *args, **kwargs)

    def get(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        # a CAT has no item list to summarize; its own completion page takes this role
        if self.object.study.instrument.form in settings.CAT_FORMS:
            return redirect(
                "cat_forms:administer_cat_form", hash_id=self.object.url_hash
            )

        if not self.object.completed:
            return render(
                request, "cdi_forms/administration_expired.html", {}
            )  # Render contact form template

        completed = int(
            request.get_signed_cookie("completed_num", "0")
        )  # If there is a cookie for a previously completed test, get it

        response = super().get(request, *args, **kwargs)
        if self.object.study.allow_payment:
            response.set_signed_cookie("completed_num", completed)
        return response


class AdministrationDetailView(DetailView):
    model = Administration
    queryset = Administration.objects.filter(is_active=True, study__active=True)
    template_name = "cdi_forms/pdf_administration.html"
    slug_field = "url_hash"
    slug_url_kwarg = "hash_id"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        prefilled_data = prefilled_cdi_data(self.object)
        for field in prefilled_data:
            context[field] = prefilled_data[field]
        context["language_code"] = settings.LANGUAGE_DICT[
            context["object"].study.instrument.language
        ]
        return context

    def dispatch(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        language = language_map(self.get_object().study.instrument.language)
        translation.activate(language)
        request.LANGUAGE_CODE = translation.get_language()
        return super().dispatch(request, *args, **kwargs)


class AdministrationUpdateView(AdministrationByHashMixin, UpdateView):
    model = Administration
    template_name = "cdi_forms/administration_form.html"
    fields = ["id"]

    def get_context_data(self, **kwargs: Any) -> Dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx["data"] = self.get_section()
        if "contents" in ctx["data"]:
            ctx["contents"] = ctx["data"]["contents"]
        elapsed = (timezone.now() - self.object.created_date).total_seconds()
        ctx["timer"] = elapsed / 60.0 > self.object.study.timing
        # before the group's minimum time, the last page shows a disabled
        # Submit and says how long to wait, rather than no button at all (#808)
        wait = max(0, int(self.object.study.timing * 60 - elapsed) + 1)
        ctx["seconds_until_submit"] = wait
        ctx["minutes_until_submit"] = max(1, math.ceil(wait / 60))
        ctx["language_code"] = language_map(self.get_object().study.instrument.language)
        return ctx

    def get_instrument(self):
        self.instrument = model_map(self.object.study.instrument.name)

    def dispatch(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        self.get_object()
        self.get_instrument()
        if "btn-previous" in request.POST or "previous" in self.kwargs:
            self.goto_previous_page = True
        else:
            self.goto_previous_page = False
        language = language_map(self.get_object().study.instrument.language)
        translation.activate(language)
        request.LANGUAGE_CODE = translation.get_language()
        return super().dispatch(request, *args, **kwargs)

    def get(self, request: HttpRequest, *args: str, **kwargs: Any) -> HttpResponse:
        if self.object.completed:
            return redirect(
                reverse("administration_summary_view", args=(self.object.url_hash,))
            )
        return super().get(request, *args, **kwargs)

    def post(self, request: HttpRequest, *args: str, **kwargs: Any) -> HttpResponse:
        # an expired form is closed too, as in administer_cdi_form (#758);
        # the summary page shows expired administrations the "expired" notice
        if self.object.completed or self.object.due_date <= timezone.now():
            return redirect(
                reverse("administration_summary_view", args=(self.object.url_hash,))
            )
        if "btn-save" in request.POST:
            response = self.request.get_full_path()
        if "btn-previous" in request.POST:
            response = reverse(
                "update_administration_section_previous",
                args=(self.object.url_hash, request.POST["previous"], "previous"),
            )
        if "btn-next" in request.POST:
            response = reverse(
                "update_administration_section",
                args=(self.object.url_hash, request.POST["next"]),
            )
        if "btn-back" in request.POST:
            response = reverse("background-info", args=(self.object.url_hash,))
        if "btn-submit" in request.POST:
            # Some studies may require successfully passing a ReCaptcha test for submission. If so, get for a passing response before marking form as complete.
            result = {"success": None}
            recaptcha_response = request.POST.get("g-recaptcha-response", None)
            if recaptcha_response:
                dt = {
                    "secret": settings.RECAPTCHA_PRIVATE_KEY,
                    "response": recaptcha_response,
                }
                r = requests.post(
                    "https://www.google.com/recaptcha/api/siteverify", data=dt
                )
                result = r.json()

            # If study allows for subject payment and has yet to hit its cap on subjects, try to provide the test-taker with a gift card code.
            if self.object.study.allow_payment and self.object.bypass is None:
                if (
                    self.object.study.confirm_completion and result["success"]
                ) or not self.object.study.confirm_completion:
                    if not PaymentCode.objects.filter(
                        hash_id=self.object.url_hash
                    ).exists():
                        if (
                            self.object.study.name == "Wordful Study (Official)"
                        ):  # for wordful study: if its second admin, give 25 bucks else 5
                            if self.object.repeat_num == 2:
                                # if this subject already has claimed $25: give them $5 this time
                                if PaymentCode.objects.filter(
                                    hash_id=self.object.url_hash,
                                    gift_amount=25.0,
                                ).exists():
                                    gift_amount_search = 5.0
                                else:
                                    gift_amount_search = 25.0
                            else:
                                gift_amount_search = 5.0
                            given_code = PaymentCode.objects.filter(
                                hash_id__isnull=True,
                                study=self.object.study,
                                gift_amount=gift_amount_search,
                            ).first()
                        else:
                            given_code = PaymentCode.objects.filter(
                                hash_id__isnull=True,
                                study=self.object.study,
                            ).first()

                        if given_code:
                            given_code.hash_id = self.object.url_hash
                            given_code.assignment_date = timezone.now()
                            given_code.save()

            # If the study is run by langcoglab and the study allows for subject payments, store the IP address for security purposes
            # if self.object.study.researcher.username == "langcoglab" and self.object.study.allow_payment:
            if self.object.study.allow_payment:
                user_ip = get_client_ip(request)

                if user_ip and user_ip != "None":
                    ip_address.objects.create(
                        study=self.object.study, ip_address=user_ip
                    )
            try:
                filename = os.path.realpath(
                    PROJECT_ROOT + self.object.study.demographic.path
                )
            except:
                filename = "None"
            if has_backpage(filename):
                self.object.completedSurvey = True
            if has_backpage(filename) and self.object.study.backpage_boolean:
                self.object.save()
                response = reverse(
                    "backpage-background-info", args=(self.object.url_hash,)
                )
            else:
                self.object.completed = True
                self.object.completed_date = timezone.now()
                # the completion notice, if the study has one, is sent by
                # researcher_UI.signals on this transition to completed
                self.object.save()
                response = reverse(
                    "administration_summary_view", args=(self.object.url_hash,)
                )

        # Parse responses and save them in one statement (empty checkboxes or radiobuttons are not saved)
        responses = {}
        for item in self.instrument.filter(itemID__in=list(request.POST)).select_related(
            "choices"
        ):
            value = request.POST[item.itemID]
            if item.choices:
                choices = map(str.strip, item.choices.choice_set_en.split(";"))
                if value in choices:
                    responses[item.itemID] = value
            elif value:
                responses[item.itemID] = value
        administration_data.objects.bulk_create(
            [
                administration_data(
                    administration=self.object, item_ID=item_id, value=value
                )
                for item_id, value in responses.items()
            ],
            update_conflicts=True,
            unique_fields=["administration", "item_ID"],
            update_fields=["value"],
        )
        # page_number is where the parent resumes: the section they are being
        # sent to (Save and "Go back to Background Info" keep the current one)
        resume_section = int(self.kwargs.get("section", 0))
        if "btn-next" in request.POST:
            resume_section = int(request.POST["next"])
        elif "btn-previous" in request.POST:
            resume_section = int(request.POST["previous"])
        Administration.objects.filter(url_hash=self.object.url_hash).update(
            last_modified=timezone.now(),
            page_number=resume_section,
        )

        return redirect(response)

    def get_field_values(self):
        field_values = [
            "itemID",
            "item",
            "item_type",
            "category",
            "definition",
            "choices__choice_set",
            "enabler",
            "enable_response",
        ]
        field_values += [
            "choices__choice_set_"
            + settings.LANGUAGE_DICT[self.object.study.instrument.language]
        ]
        return field_values

    def cdi_items(self, object_group, item_type, prefilled_data, item_id):
        remove_list = []
        for obj in object_group:
            if obj["enabler"]:
                if obj["enabler"] in prefilled_data:
                    if not prefilled_data[obj["enabler"]] in obj["enable_response"]:
                        remove_list.append(obj)
                        continue
                else:
                    remove_list.append(obj)
                    continue
            if "textbox" in obj["item"]:
                obj["text"] = obj["definition"]
                if obj["itemID"] in prefilled_data:
                    obj["prefilled_value"] = prefilled_data[obj["itemID"]]
            elif item_type == "checkbox":
                obj["prefilled_value"] = obj["itemID"] in prefilled_data
                obj["definition"] = (
                    obj["definition"][0] + obj["definition"][1:]
                    if obj["definition"][0].isalpha()
                    else obj["definition"][0]
                    + obj["definition"][1]
                    + obj["definition"][2:]
                )
                obj["choices"] = obj["choices__choice_set"]

            elif item_type in ["radiobutton", "modified_checkbox"]:
                raw_split_choices = [
                    i.strip() for i in obj["choices__choice_set"].split(";")
                ]

                # split_choices_translated = map(str.strip, [value for key, value in obj.items() if 'choice_set_' in key][0].split(';'))
                split_choices_translated = [
                    value for key, value in obj.items() if "choice_set_" in key
                ][0].split(";")
                prefilled_values = [
                    (
                        False
                        if obj["itemID"] not in prefilled_data
                        else x == prefilled_data[obj["itemID"]]
                    )
                    for x in raw_split_choices
                ]

                obj["text"] = (
                    obj["definition"][0] + obj["definition"][1:]
                    if obj["definition"][0].isalpha()
                    else obj["definition"][0]
                    + obj["definition"][1]
                    + obj["definition"][2:]
                )

                if (
                    obj["definition"] is not None
                    and obj["definition"].find("\\") >= 0
                    and item_id in ["complexity", "pronoun_usage"]
                ):
                    instruction = re.search("<b>(.+?)</b>", obj["definition"])
                    if instruction:
                        # the options are shown as the answer buttons, so the label is
                        # only the question (Dutch WS, Turkish WS complexity items)
                        obj["text"] = "<b>" + instruction.group(1) + "</b>"
                        obj_choices = obj["definition"].split(
                            instruction.group(1) + "</b><br />"
                        )[1]
                        # the answers are the choices; show only the question
                        obj["text"] = "<b>" + instruction.group(1) + "</b>"
                    else:
                        obj_choices = obj["definition"]
                    # split_definition = map(str.strip, obj_choices.split('\\'))
                    split_definition = obj_choices.split("\\")
                    obj["choices"] = list(
                        zip(split_definition, raw_split_choices, prefilled_values)
                    )
                else:
                    obj["choices"] = list(
                        zip(
                            split_choices_translated,
                            raw_split_choices,
                            prefilled_values,
                        )
                    )
                    if obj["definition"] is not None:
                        obj["text"] = (
                            obj["definition"][0] + obj["definition"][1:]
                            if obj["definition"][0].isalpha()
                            else obj["definition"][0]
                            + obj["definition"][1]
                            + obj["definition"][2:]
                        )

            elif item_type == "textbox":
                if obj["itemID"] in prefilled_data:
                    obj["prefilled_value"] = prefilled_data[obj["itemID"]]

        # now clear out those removed:
        for obj in remove_list:
            object_group.remove(obj)
        return object_group

    def return_data(self, section, item_type, prefilled_data, target="category"):
        raw_objects = []

        if target == "category":
            group_objects = self.instrument.filter(
                category__exact=section["id"]
            ).values(*self.get_field_values())

            section["section"] = {
                "title": None if "title" not in section else section["title"],
                "text": "" if "text" not in section else section["text"],
                "footnote": "" if "footnote" not in section else section["footnote"],
                # a heading and instructions shared by several sections (meta "group")
                "group": section.get("group"),
            }

        elif target == "item_type":
            group_objects = self.instrument.filter(
                item_type__exact=item_type["id"]
            ).values(*self.get_field_values())

        if "type" not in section:
            section["type"] = item_type["type"]
        if "type" not in item_type:
            item_type["type"] = section["type"]

        x = self.cdi_items(
            list(group_objects),
            section["type"],
            prefilled_data,
            item_type["id"],
        )
        section["objects"] = x

        if self.object.study.show_feedback:
            raw_objects.extend(x)
        if any(["*" in x["definition"] for x in section["objects"]]):
            section["starred"] = "*Or the word used in your family"

        section["type"] = {
            "title": "" if "title" not in item_type else item_type["title"],
            "subtitle": "" if "sub_title" not in item_type else item_type["sub_title"],
            "type": "" if "type" not in item_type else item_type["type"],
            "instructions": "" if "text" not in item_type else item_type["text"],
            "id": item_type["id"],
        }
        return section

    def max_page(self, contents=[]):
        page = 0
        for part in contents:
            for item in part["types"]:
                if "page" in item:
                    if item["page"] > page:
                        page = item["page"]
                if "sections" in item:
                    for section in item["sections"]:
                        if section["page"] > page:
                            page = section["page"]
        return page

    def get_section(self, target_section=None):
        # only the requested section is clamped; the empty-section skipping
        # below recurses with explicit targets and must be able to run off the end
        requested = not target_section
        if not target_section and "section" in self.kwargs:
            target_section = self.kwargs["section"]
        elif not target_section:
            target_section = max(self.object.page_number, 1)

        prefilled_data_list = administration_data.objects.filter(
            administration=self.object
        ).values("item_ID", "value")

        if (
            not prefilled_data_list
            and self.object.repeat_num > 1
            and self.object.study.prefilled_data >= 2
        ):
            old_admins = Administration.objects.filter(
                study=self.object.study,
                subject_id=self.object.subject_id,
                completed=True,
                is_active=True,
            )
            word_items = self.instrument.filter(item_type="word").values_list(
                "itemID", flat=True
            )
            if old_admins:
                old_admin = old_admins.latest("last_modified")
                old_admin_data = administration_data.objects.filter(
                    administration=old_admin, item_ID__in=word_items
                ).values("item_ID", "value")
                new_data_objs = []
                for admin_data_obj in old_admin_data:
                    new_data_objs.append(
                        administration_data(
                            administration=self.object,
                            item_ID=admin_data_obj["item_ID"],
                            value=admin_data_obj["value"],
                        )
                    )
                administration_data.objects.bulk_create(new_data_objs)
                prefilled_data_list = administration_data.objects.filter(
                    administration=self.object
                ).values("item_ID", "value")

        prefilled_data = {
            x["item_ID"]: x["value"] for x in prefilled_data_list
        }  # Store prefilled data in a dictionary with item_ID as the key and response as the value.

        with open(
            PROJECT_ROOT
            + "/form_data/"
            + self.object.study.instrument.name
            + "_meta.json",
            "r",
            encoding="utf-8",
        ) as content_file:  # Open associated json file with section ordering and nesting
            # Read json file and store additional variables regarding the instrument, study, and the administration
            data = json.loads(content_file.read())
        # a section past the end (old bookmark, edited URL) shows the last one
        if requested:
            target_section = min(target_section, self.max_page(data["parts"]))

        return_data = {}
        for part in data["parts"]:
            for item_type in part["types"]:
                if "page" in item_type:
                    if target_section == item_type["page"]:
                        return_data = self.return_data(
                            item_type, item_type, prefilled_data, target="item_type"
                        )
                        if len(
                            return_data["objects"]
                        ) < 1 and target_section < self.max_page(data["parts"]):
                            new_target = (
                                target_section + 1
                                if not self.goto_previous_page
                                else target_section - 1
                            )
                            return self.get_section(target_section=new_target)
                        return_data["part"] = part["title"]
                        return_data["contents"] = data["parts"]
                        return_data["menu"] = target_section
                        return return_data
                elif "sections" in item_type:
                    for section in item_type["sections"]:
                        if target_section == section["page"]:
                            return_data = self.return_data(
                                section, item_type, prefilled_data
                            )
                            if len(return_data["objects"]) < 1 and target_section:
                                new_target = (
                                    target_section + 1
                                    if not self.goto_previous_page
                                    else target_section - 1
                                )
                                return self.get_section(target_section=new_target)
                            return_data["part"] = part["title"]
                            return_data["contents"] = data["parts"]
                            return_data["menu"] = target_section
                            return return_data

        return return_data


def update_administration_data_item(request):
    if not request.POST:
        return HttpResponse(status=405)

    hash_id = request.POST.get("hash_id")
    administration_instance = get_administration_instance(hash_id)

    required = ["check", "item"]
    if request.POST.get("check") == "true":
        required.append("value")
    missing = [key for key in required if key not in request.POST]
    if missing:
        return HttpResponseBadRequest(f"Missing parameters: {', '.join(missing)}")

    # same states in which the form pages refuse edits (#739)
    if (
        administration_instance.completed
        or administration_instance.due_date <= timezone.now()
    ):
        return HttpResponse("This form is closed.", status=409)

    value = ""
    if request.POST["check"] == "true":
        value = request.POST["value"]

    if len(value) > 0:
        administration_data.objects.update_or_create(
            administration=administration_instance,
            item_ID=request.POST["item"],
            defaults={"value": value},
        )
    elif administration_data.objects.filter(
        administration=administration_instance, item_ID=request.POST["item"]
    ).exists():
        administration_data.objects.get(
            administration=administration_instance, item_ID=request.POST["item"]
        ).delete()
    Administration.objects.filter(url_hash=hash_id).update(last_modified=timezone.now())
    return HttpResponse(json.dumps([{}]), content_type="application/json")

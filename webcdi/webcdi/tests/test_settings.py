import logging
from unittest import mock

from django.conf import settings
from django.test import SimpleTestCase, TestCase, override_settings, tag
from django.utils.log import AdminEmailHandler, configure_logging

from webcdi.settings import (JSON_LOGGING, _csrf_trusted_origins,
                             _parse_env_admins, _parse_env_list)
from webcdi.utils import is_true


@tag("settings")
class JsonLoggingTest(SimpleTestCase):
    """Containers log JSON to stdout and never email request errors."""

    def tearDown(self):
        configure_logging(settings.LOGGING_CONFIG, settings.LOGGING)

    @override_settings(DEBUG=False, ADMINS=[("Admin", "admin@example.com")])
    def test_request_errors_are_logged_not_emailed(self):
        configure_logging(settings.LOGGING_CONFIG, JSON_LOGGING)
        # capture at the root, so the record passes every logger on the way
        with mock.patch.object(AdminEmailHandler, "emit") as emit, self.assertLogs(
            level="ERROR"
        ):
            logging.getLogger("django.request").error("Internal Server Error: /x/")
        emit.assert_not_called()


@tag("settings")
class DisallowedHostLoggingTest(SimpleTestCase):
    """Requests for an unknown host (scanners hitting the load balancer's IP)
    get a 400 but must not log at ERROR: each one fired the "errors logged"
    alert (2026-12-07)."""

    def tearDown(self):
        configure_logging(settings.LOGGING_CONFIG, settings.LOGGING)

    def test_unknown_host_is_refused_without_an_error_log(self):
        configure_logging(settings.LOGGING_CONFIG, JSON_LOGGING)
        logger = logging.getLogger("django.security.DisallowedHost")
        self.assertFalse(logger.isEnabledFor(logging.ERROR))
        with override_settings(ALLOWED_HOSTS=["webcdi.org"]):
            self.assertEqual(
                self.client.get("/", HTTP_HOST="136.110.158.67").status_code, 400
            )

    def test_other_security_errors_still_log(self):
        configure_logging(settings.LOGGING_CONFIG, JSON_LOGGING)
        self.assertTrue(
            logging.getLogger("django.security.csrf").isEnabledFor(logging.WARNING)
        )


@tag("settings")
class EnvParsingTest(SimpleTestCase):
    """The settings env-var parsers and DEBUG coercion are load-bearing for
    deploy; the refactor that introduced them was verified by a manual dump
    diff, so lock the behavior in here."""

    def test_parse_env_list_unquoted_shorthand(self):
        self.assertEqual(
            _parse_env_list("[localhost,127.0.0.1,web]"),
            ["localhost", "127.0.0.1", "web"],
        )

    def test_parse_env_list_quoted_literal(self):
        self.assertEqual(_parse_env_list('["localhost", "web"]'), ["localhost", "web"])

    def test_parse_env_admins_unquoted_shorthand(self):
        # shorthand strips whitespace, including inside names
        self.assertEqual(
            _parse_env_admins("[(Local Admin,a@b.com)]"),
            [("LocalAdmin", "a@b.com")],
        )

    def test_parse_env_admins_quoted_literal(self):
        self.assertEqual(
            _parse_env_admins('[("Local Admin", "a@b.com")]'),
            [("Local Admin", "a@b.com")],
        )

    def test_csrf_trusted_origins(self):
        self.assertEqual(_csrf_trusted_origins(False, None), [])
        self.assertEqual(
            _csrf_trusted_origins(False, "webcdi.org"), ["https://webcdi.org."]
        )
        self.assertEqual(
            _csrf_trusted_origins("[https://a.org]", "webcdi.org"),
            ["https://a.org", "https://webcdi.org."],
        )

    def test_is_true_truthy_strings(self):
        self.assertTrue(is_true("true"))
        self.assertTrue(is_true("True"))
        self.assertTrue(is_true(True))
        self.assertTrue(is_true(1))

    def test_is_true_falsey_strings(self):
        # the bug this fixed: bool("False") is True, so DEBUG=False used to
        # enable debug; is_true("False") must be False
        self.assertFalse(is_true("False"))
        self.assertFalse(is_true("false"))
        self.assertFalse(is_true(""))
        self.assertFalse(is_true(False))
        self.assertFalse(is_true(0))


class SpanishIncomeLabelsTest(SimpleTestCase):
    """#802: the Spanish label for the lowest income band was "Menos que "
    with no amount."""

    def test_income_band_labels_have_amounts(self):
        from django.utils import translation

        for language in ["es", "es-ar"]:
            with self.subTest(language=language), translation.override(language):
                self.assertEqual(translation.gettext("Under $25,000"), "Menos de $25,000")
                self.assertEqual(translation.gettext("Over $200,000"), "Más de $200,000")


@override_settings(TEST_SITE=True)
class TestSiteBannerTest(TestCase):
    """Staging as a public test site (#810): banner on every page, not indexed."""

    def test_banner_and_noindex(self):
        response = self.client.get("/accounts/login/")
        self.assertContains(response, 'id="test-site-banner"', count=1)
        self.assertEqual(response["X-Robots-Tag"], "noindex, nofollow")
        self.assertEqual(int(response["Content-Length"]), len(response.content))

    @override_settings(TEST_SITE=False)
    def test_off_by_default(self):
        response = self.client.get("/accounts/login/")
        self.assertNotContains(response, "test-site-banner")
        self.assertNotIn("X-Robots-Tag", response)

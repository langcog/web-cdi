from django.conf import settings
from django.core.exceptions import MiddlewareNotUsed
from django.http import HttpResponsePermanentRedirect
from django.urls import resolve
from django.utils import translation
from django.utils.deprecation import MiddlewareMixin

class AdminLocaleMiddleware(MiddlewareMixin):
    def process_request(self, request):
        if (
            request.path.startswith("/wcadmin")
            or request.path.startswith("/interface")
            or request.path.startswith("/signup")
        ):
            translation.activate("en")
            request.LANGUAGE_CODE = translation.get_language()


class PrimaryHostRedirectMiddleware:
    """
    Middleware that redirects all requests to PRIMARY_HOST if present.
    """

    def __init__(self, get_response):
        """
        Checks if this plugin has been configured, otherwise have django remove it from the execution queue.
        """
        self.get_response = get_response
        self.primary_host = getattr(settings, "PRIMARY_HOST", None)

        if not self.primary_host:
            raise MiddlewareNotUsed

    def __call__(self, request):
        """
        Checks if the current request matches our primary host settings
        """
        try:
            if "health" in (resolve(request.path_info).url_name or ""):
                return self.get_response(request)
        except Exception:
            pass

        request_schema = "https" if request.is_secure() else "http"
        target_schema = "https" if settings.SECURE_SSL_REDIRECT else request_schema

        # Don't redirect if we are running an internal request e.g. an elb health-check
        if request.get_host() == settings.HOST_IP:
            return self.get_response(request)

        # Check if we can return early and do nothing because the current host matches the PRIMARY_HOST.
        if (request_schema, request.get_host()) == (target_schema, self.primary_host):
            return self.get_response(request)

        # Build our new url with the correct PRIMARY_HOST
        url = "%s://%s%s" % (target_schema, self.primary_host, request.get_full_path())

        return HttpResponsePermanentRedirect(url)


TEST_SITE_BANNER = (
    '<div id="test-site-banner" role="note" style="background:#b00020;color:#fff;'
    'text-align:center;padding:6px 12px;font:600 15px/1.4 sans-serif;">'
    "TEST SITE: all data here is made up and may be wiped at any time. "
    "Do not enter real participant information."
    "</div>"
)


class TestSiteMiddleware:
    """On the test site (settings.TEST_SITE), put a banner at the top of every
    page and ask search engines not to index it."""

    def __init__(self, get_response):
        if not getattr(settings, "TEST_SITE", False):
            raise MiddlewareNotUsed
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response["X-Robots-Tag"] = "noindex, nofollow"
        if (
            not response.streaming
            and response.get("Content-Type", "").startswith("text/html")
            and b"<body" in response.content
        ):
            head, _, rest = response.content.partition(b"<body")
            tag_end = rest.find(b">") + 1
            response.content = (
                head + b"<body" + rest[:tag_end] + TEST_SITE_BANNER.encode() + rest[tag_end:]
            )
        return response

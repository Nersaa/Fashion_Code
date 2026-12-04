from django.conf import settings
from django.utils import translation

from .i18n import LANGUAGE_CODES


class AdminLanguageMiddleware:
    """The admin is always in English, whatever language the visitor picked on the site."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path_info.startswith("/admin/"):
            translation.activate(settings.ADMIN_LANGUAGE_CODE)
            request.LANGUAGE_CODE = settings.ADMIN_LANGUAGE_CODE
        return self.get_response(request)


class ApiLanguageMiddleware:
    """The frontend tells the API which language the page is in: the X-Language header
    (or ?lang=). Texts, labels and error messages in the answer come in that language."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path_info.startswith("/api/"):
            code = request.headers.get("X-Language") or request.GET.get("lang")
            if code in LANGUAGE_CODES:
                translation.activate(code)
                request.LANGUAGE_CODE = code
        return self.get_response(request)

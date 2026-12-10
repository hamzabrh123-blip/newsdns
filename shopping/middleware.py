from django.http import HttpResponsePermanentRedirect
from django.shortcuts import redirect

JUNK_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "fbclid", "gclid", "msclkid", "ref", "source"
}


class HttpToHttpsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.is_secure():
            host = request.get_host()
            url = f"https://{host}{request.get_full_path()}"
            return HttpResponsePermanentRedirect(url)
        return self.get_response(request)


class CleanQueryParamsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == "GET" and request.GET:
            cleaned = request.GET.copy()
            changed = False
            for key in list(cleaned.keys()):
                if key.lower() in JUNK_PARAMS or key.lower().startswith("utm_"):
                    del cleaned[key]
                    changed = True
            if changed:
                qs = cleaned.urlencode()
                target = f"{request.path}?{qs}" if qs else request.path
                return redirect(target, permanent=True)
        return self.get_response(request)

from django.urls import path, include
from django.http import HttpResponse
from . import views
from .redirects import seo_urlpatterns


# =========================================================
# SEO & UTILITY FUNCTIONS
# =========================================================

def robots_txt(request):
    content = (
        "User-agent: *\n"
        "Allow: /\n"
        "Allow: /shopping/category/\n"
        "Allow: /shopping/product/\n"
        "Disallow: /search/\n"
        "Disallow: /load-more/\n"
        "Disallow: /api/\n"
        "Disallow: /admin/\n"
        "Disallow: /control-panel/\n"
        "Disallow: /cart/\n"
        "Disallow: /checkout/\n\n"
        "Sitemap: https://allshoppinghub.in/sitemap.xml\n"
        "Sitemap: https://allshoppinghub.in/video-sitemap.xml\n"
    )
    return HttpResponse(content, content_type="text/plain; charset=utf-8")


def ads_txt(request):
    content = (
        "google.com, "
        "pub-3171847065256414, "
        "DIRECT, "
        "f08c47fec0942fa0"
    )
    return HttpResponse(content, content_type="text/plain; charset=utf-8")


def bing_site_auth(request):
    content = """<?xml version="1.0"?>
<users>
    <user>F9E053E76BF260C42C803CEFC20E9791</user>
</users>"""
    return HttpResponse(content, content_type="application/xml")


# =========================================================
# URL PATTERNS
# =========================================================

urlpatterns = [
    # 1. Home Page
    path("", views.shop_home, name="shop_home"),

    # 2. Search & Pagination
    path("search/", views.product_search, name="product_search"),
    path("load-more/", views.load_more_products, name="load_more_products"),

    # 3. Shopping Categories & Products
    path("shopping/category/<slug:slug>/", views.category_detail, name="category_detail"),
    path("shopping/product/<slug:slug>/", views.product_detail, name="product_detail"),

    # 4. Policy & Information Pages
    path("about_us/", views.about_us, name="about_us"),
    path("privacy-policy/", views.privacy_policy, name="privacy_policy"),
    path("refund-policy/", views.refund_policy, name="refund_policy"),
    path("shipping-policy/", views.shipping_policy, name="shipping_policy"),
    path("terms/", views.terms_of_service, name="terms"),
    path("contact/", views.contact_us, name="contact"),

    # 5. Sitemaps & Verification Files
    path("sitemap.xml", views.sitemap_shop_xml, name="sitemap_shop_xml"),
    path("video-sitemap.xml", views.video_sitemap_xml, name="video_sitemap"),
    path("robots.txt", robots_txt, name="robots_txt"),
    path("ads.txt", ads_txt, name="ads_txt"),
    path("BingSiteAuth.xml", bing_site_auth, name="bing_site_auth"),

    # 6. Click Tracking Endpoint
    path("api/track-shop-click/", views.track_shop_now_click, name="track_shop_click"),

    # 7. Legacy Category & Product Redirects / 410 Fallback
    path("", include(seo_urlpatterns)),
]

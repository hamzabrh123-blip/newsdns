# shopping/redirects.py

from django.urls import re_path
from django.shortcuts import redirect
from django.http import HttpResponseGone

from .models import Product, Category


def _find_product_by_slug(slug):
    if not slug:
        return None
    return Product.objects.filter(slug__iexact=slug).first()


def _find_category_by_slug(slug):
    if not slug:
        return None
    return Category.objects.filter(slug__iexact=slug).first()


# =========================================================
# 1. PRODUCT URL REDIRECT
# /product/<slug>/ -> /shopping/product/<slug>/
# =========================================================

def product_redirect(request, path):
    slug = (path or "").strip("/")
    product = _find_product_by_slug(slug)

    if product:
        return redirect(f"/shopping/product/{product.slug}/", permanent=True)

    return HttpResponseGone("410 Gone")


# =========================================================
# 2. CATEGORY URL REDIRECT
# /category/<slug>/ -> /shopping/category/<slug>/
# =========================================================

def category_redirect(request, path):
    slug = (path or "").strip("/")
    category = _find_category_by_slug(slug)

    if category:
        return redirect(f"/shopping/category/{category.slug}/", permanent=True)

    return HttpResponseGone("410 Gone")


# =========================================================
# CATEGORY & PRODUCT REDIRECT PATTERNS
# =========================================================

seo_urlpatterns = [
    re_path(
        r"^product/(?P<path>[^/]+)/?$",
        product_redirect,
    ),
    re_path(
        r"^category/(?P<path>[^/]+)/?$",
        category_redirect,
    ),
]

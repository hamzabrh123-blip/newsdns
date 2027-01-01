from django.shortcuts import render, get_object_or_404, redirect
from django.http import HttpResponse, JsonResponse
from django.template.loader import render_to_string
from django.core.paginator import Paginator
from django.views.decorators.cache import cache_page
from django.views.decorators.csrf import csrf_exempt
from urllib.parse import urlparse, parse_qs, urlsplit
from xml.sax.saxutils import escape
from datetime import timedelta
from django.utils import timezone


from django.db.models import (
    Q,
    IntegerField,
    Value,
    Max,
    Min
)

from django.db.models.functions import (
    Cast,
    Replace
)

import re
import random
import json
import urllib.request

from .models import (
    Product,
    ProductVariant,
    ShopNowClick,
    Category,
    HomeSlider,
    DropdownMenu,
    HomeSection,
    HomePageSEO
)

from .schema import (
    build_org_schema,
    build_category_schema,
    build_product_schema,
    to_json_ld,
)

# shop_home mein:
context["org_schema_json"] = to_json_ld(build_org_schema(context.get("home_seo")))

# category_detail mein:
context["category_schema_json"] = to_json_ld(
    build_category_schema(request, category, products_page)
)

# product_detail mein:
context["product_schema_json"] = to_json_ld(
    build_product_schema(request, product, variants)
)



def gone_view(request, *args, **kwargs):
    return HttpResponse("Page Gone", status=410)


# ==========================================
# HELPER: NAV DATA
# ==========================================

def get_base_context():

    home_seo = HomePageSEO.objects.first()

    return {

        'nav_menus': DropdownMenu.objects.filter(
            is_active=True
        ).prefetch_related(
            'categories'
        ).order_by(
            'order'
        ),

        'adsense_client': 'ca-pub-3171847065256414',

        'home_seo': home_seo,

    }


# ==========================================
# 1. HOME PAGE
# ==========================================
def shop_home(request):
    context = get_base_context()

    sliders = HomeSlider.objects.filter(is_active=True).order_by('?')
    
    home_sections = HomeSection.objects.filter(is_active=True).select_related('category').order_by('order')

    grouped_sections = []
    seen_headings = []

    for section in home_sections:
        h_name = section.heading_name.strip() if section.heading_name else "Featured Collection"
        
        if h_name not in seen_headings:
            seen_headings.append(h_name)
            items = [s for s in home_sections if (s.heading_name.strip() if s.heading_name else "Featured Collection") == h_name]
            grouped_sections.append({
                'heading_name': h_name,
                'items': items
            })

    products_list = Product.objects.filter(is_available=True).prefetch_related('variants').order_by('-created_at')

    paginator = Paginator(products_list, 24)
    page_number = request.GET.get('page')
    products = paginator.get_page(page_number)

    context.update({
        'sliders': sliders,
        'grouped_sections': grouped_sections,
        'products': products,
        'is_homepage': True,
    })

    return render(
        request,
        'shopping/shop_home.html',
        context
    )


# ==========================================
# CATEGORY DETAIL (Strict Out-of-Stock & Active Filters)
# ==========================================

def category_detail(request, slug):
    context = get_base_context()

    category = get_object_or_404(
        Category,
        slug=slug
    )

    products_list = Product.objects.filter(
        category=category,
        is_available=True
    ).prefetch_related(
        'variants'
    ).order_by(
        '-id'
    )

    display_grid = []
    
    product_variants_pairs = []
    for prod in products_list:
        # STRICT: Sirf wahi variants lo jo active aur in-stock dono hon
        variants = list(prod.variants.filter(is_active=True, is_out_of_stock=False))
        if variants:
            product_variants_pairs.append((prod, variants))

    max_variants = max([len(v) for p, v in product_variants_pairs], default=0)
    
    for i in range(max_variants):
        for prod, variants in product_variants_pairs:
            if i < len(variants):
                variant = variants[i]
                
                disc_pct = None
                
                v_selling = None
                if variant:
                    try:
                        if variant.selling_price not in [None, '', 'None', 'null']:
                            v_selling = float(str(variant.selling_price).split('~')[0].strip())
                    except (ValueError, TypeError):
                        v_selling = None

                if v_selling is not None and v_selling > 0:
                    final_selling = v_selling
                else:
                    try:
                        final_selling = float(str(prod.selling_price).split('~')[0].strip()) if prod.selling_price not in [None, '', 'None', 'null'] else 0.0
                    except (ValueError, TypeError):
                        final_selling = 0.0

                v_mrp = None
                if variant:
                    try:
                        raw_vmrp = getattr(variant, 'mrp', None) or getattr(variant, 'mrp_price', None)
                        if raw_vmrp not in [None, '', 'None', 'null']:
                            v_mrp = float(str(raw_vmrp).split('~')[0].strip())
                    except (ValueError, TypeError):
                        v_mrp = None

                if v_mrp is not None and v_mrp > 0:
                    final_mrp = v_mrp
                else:
                    try:
                        raw_pmrp = getattr(prod, 'mrp', None) or getattr(prod, 'mrp_price', None)
                        final_mrp = float(str(raw_pmrp).split('~')[0].strip()) if raw_pmrp not in [None, '', 'None', 'null'] else 0.0
                    except (ValueError, TypeError):
                        final_mrp = 0.0

                selling_val = int(round(final_selling)) if final_selling > 0 else 0
                mrp_val = int(round(final_mrp)) if final_mrp > 0 else 0

                if mrp_val > 0 and selling_val > 0 and mrp_val > selling_val:
                    disc_pct = round(((mrp_val - selling_val) / mrp_val) * 100)
                else:
                    disc_pct = None

                display_grid.append({
                    'product': prod,
                    'variant': variant,
                    'selling_price': selling_val if selling_val > 0 else None,
                    'mrp_price': mrp_val if (mrp_val > selling_val) else None,
                    'calculated_discount': disc_pct
                })

    paginator = Paginator(
        display_grid,
        100 
    )

    page_number = request.GET.get('page')
    products_page = paginator.get_page(page_number)

    context.update({
        'category': category,
        'products': products_page,
    })

    return render(
        request,
        'shopping/category_detail.html',
        context
    )


# ==========================================
# PRODUCT DETAIL (Strict Active & In-Stock Variants Only)
# ==========================================

def product_detail(request, slug):
    
    context = get_base_context()

    product = get_object_or_404(
        Product.objects.prefetch_related(
            'variants'
        ),
        slug=slug
    )

    variants = list(product.variants.filter(is_active=True, is_out_of_stock=False))

    selected_variant_id = request.GET.get('v')
    selected_variant = None

    if variants and selected_variant_id:
        matched_variant = next((v for v in variants if str(v.id) == str(selected_variant_id)), None)
        if matched_variant:
            variants.remove(matched_variant)
            variants.insert(0, matched_variant)
            selected_variant = matched_variant

    if not selected_variant and variants:
        selected_variant = variants[0]

    v_selling = None
    v_mrp = None

    if selected_variant:
        try:
            if selected_variant.selling_price not in [None, '', 'None', 'null']:
                v_selling = float(str(selected_variant.selling_price).split('~')[0].strip())
        except (ValueError, TypeError):
            v_selling = None

        try:
            raw_vmrp = getattr(selected_variant, 'mrp', None) or getattr(selected_variant, 'mrp_price', None)
            if raw_vmrp not in [None, '', 'None', 'null']:
                v_mrp = float(str(raw_vmrp).split('~')[0].strip())
        except (ValueError, TypeError):
            v_mrp = None

    if v_selling is not None and v_selling > 0:
        final_selling = v_selling
    else:
        try:
            final_selling = float(str(product.selling_price).split('~')[0].strip()) if product.selling_price not in [None, '', 'None', 'null'] else 0.0
        except (ValueError, TypeError):
            final_selling = 0.0

    if v_mrp is not None and v_mrp > 0:
        final_mrp = v_mrp
    else:
        try:
            raw_pmrp = getattr(product, 'mrp', None) or getattr(product, 'mrp_price', None)
            final_mrp = float(str(raw_pmrp).split('~')[0].strip()) if raw_pmrp not in [None, '', 'None', 'null'] else 0.0
        except (ValueError, TypeError):
            final_mrp = 0.0

    selling_val = int(round(final_selling)) if final_selling > 0 else 0
    mrp_val = int(round(final_mrp)) if final_mrp > 0 else 0

    disc_pct = None
    if mrp_val > 0 and selling_val > 0 and mrp_val > selling_val:
        disc_pct = round(((mrp_val - selling_val) / mrp_val) * 100)

    canonical_url = request.build_absolute_uri(request.path)

    context['product'] = product
    context['variants'] = variants
    context['selected_variant'] = selected_variant
    context['canonical_url'] = canonical_url
    
    context['display_selling_price'] = selling_val if selling_val > 0 else None
    context['display_mrp_price'] = mrp_val if (mrp_val > selling_val) else None
    context['calculated_discount'] = disc_pct

    context['related_products'] = Product.objects.filter(
        category=product.category,
        variants__is_active=True,
        variants__is_out_of_stock=False
    ).exclude(
        id=product.id
    ).distinct().order_by('?')[:12]

    return render(
        request,
        'shopping/product_detail.html',
        context
    )


# ==========================================
# LOAD MORE PRODUCTS
# ==========================================

def load_more_products(request):

    page = int(
        request.GET.get('page', 1)
    )

    cat_slug = request.GET.get(
        'cat_slug'
    )

    products = Product.objects.filter(
        variants__is_active=True,
        variants__is_out_of_stock=False
    ).distinct().prefetch_related(
        'variants'
    ).order_by('?')

    if cat_slug:
        products = products.filter(
            category__slug=cat_slug
        )

    paginator = Paginator(
        products,
        8
    )

    page_obj = paginator.get_page(
        page
    )

    products_html = render_to_string(
        'shopping/product_list_partial.html',
        {
            'products': page_obj
        }
    )

    return JsonResponse({

        'html': products_html,
        'has_next': page_obj.has_next(),

    })


# ==========================================
# PRODUCT SEARCH
# ==========================================

def product_search(request):

    query = request.GET.get(
        'q',
        ''
    ).strip()

    max_price = request.GET.get(
        'max_price',
        ''
    ).strip()

    store = request.GET.get(
        'store',
        ''
    ).strip()

    products = Product.objects.filter(
        is_available=True,
        variants__is_active=True,
        variants__is_out_of_stock=False
    ).distinct().prefetch_related(
        'variants'
    )

    if query:
        search_query = query.lower().replace('.com', '').strip()

        products = products.filter(
            Q(title__icontains=query) |
            Q(store_name__icontains=query) |
            Q(store_name__iregex=rf'^{search_query}(\.com)?$')
        )

    if store:
        store = store.lower().replace(
            '.com',
            ''
        ).strip()

        products = products.filter(store_name__iregex=rf'^{store}(\.com)?$')

    filter_price = None

    if max_price and max_price.isdigit():

        target_price = int(max_price)

        exact_exists = products.filter(variants__is_active=True, variants__is_out_of_stock=False, variants__selling_price=target_price).exists()

        if exact_exists:
            filter_price = float(target_price)
            products = products.filter(variants__is_active=True, variants__is_out_of_stock=False, variants__selling_price=target_price).distinct()
        else:
            lower_prices = products.filter(
                variants__is_active=True,
                variants__is_out_of_stock=False,
                variants__selling_price__lt=target_price
            ).values_list('variants__selling_price', flat=True).distinct()

            valid_lower_prices = []
            for p in lower_prices:
                try:
                    if p is not None:
                        p_str = str(p).split('~')[0].strip()
                        val = float(p_str)
                        if val > 0 and val < target_price:
                            valid_lower_prices.append(val)
                except (ValueError, TypeError):
                    continue

            if valid_lower_prices:
                valid_lower_prices.sort(reverse=True)
                filter_price = valid_lower_prices[0]
                products = products.filter(variants__is_active=True, variants__is_out_of_stock=False, variants__selling_price=filter_price).distinct()
            else:
                products = products.none()

    products_list = products.distinct().order_by(
        '-id'
    )

    display_grid = []
    
    product_variants_pairs = []
    for prod in products_list:
        variants = list(prod.variants.filter(is_active=True, is_out_of_stock=False))
        filtered_variants = []
        
        for v in variants:
            try:
                v_sp = float(str(v.selling_price).split('~')[0].strip()) if v.selling_price not in [None, '', 'None', 'null'] else float(str(prod.selling_price).split('~')[0].strip() if prod.selling_price else 0)
            except (ValueError, TypeError):
                v_sp = float(str(prod.selling_price).split('~')[0].strip() if prod.selling_price else 0)
            
            if filter_price is not None:
                if v_sp == filter_price:
                    filtered_variants.append(v)
            else:
                filtered_variants.append(v)
                
        if max_price and max_price.isdigit() and not filtered_variants:
            continue

        if filtered_variants:
            product_variants_pairs.append((prod, filtered_variants))

    max_variants = max([len(v) for p, v in product_variants_pairs], default=0)
    
    for i in range(max_variants):
        for prod, variants in product_variants_pairs:
            if i < len(variants):
                variant = variants[i]
                
                disc_pct = None
                selling_price = None
                mrp = prod.mrp_price
                
                try:
                    v_selling = float(str(variant.selling_price).split('~')[0].strip()) if variant and variant.selling_price not in [None, '', 'None', 'null'] else 0.0
                except (ValueError, TypeError):
                    v_selling = 0.0

                if variant:
                    selling_price = variant.selling_price if (v_selling > 0) else prod.selling_price
                else:
                    selling_price = prod.selling_price
                
                try:
                    mrp_val = float(str(mrp).split('~')[0].strip()) if mrp not in [None, '', 'None', 'null'] else 0.0
                except (ValueError, TypeError):
                    mrp_val = 0.0

                try:
                    selling_val = float(str(selling_price).split('~')[0].strip()) if selling_price not in [None, '', 'None', 'null'] else 0.0
                except (ValueError, TypeError):
                    selling_val = 0.0

                if mrp_val > 0 and selling_val > 0 and mrp_val > selling_val:
                    disc_pct = round(((mrp_val - selling_val) / mrp_val) * 100)
                else:
                    disc_pct = None

                display_grid.append({
                    'product': prod,
                    'variant': variant,
                    'selling_price': selling_price,
                    'calculated_discount': disc_pct
                })

    paginator = Paginator(display_grid, 40)
    page_number = request.GET.get('page')
    products_page = paginator.get_page(page_number)

    nav_menus = DropdownMenu.objects.prefetch_related(
        'categories'
    ).all()

    sliders = HomeSlider.objects.all()

    return render(
        request,
        'shopping/search_results.html',
        {
            'products': products_page,
            'query': query,
            'max_price': max_price,
            'store': store,
            'is_search': True,
            'nav_menus': nav_menus,
            'sliders': sliders,
        }
    )


# ==========================================
# STATIC PAGES
# ==========================================

def about_us(request): return render(request, 'shopping/about_us.html', get_base_context())

def privacy_policy(request): return render(request, 'shopping/privacy_policy.html', get_base_context())

def refund_policy(request): return render(request, 'shopping/refund_policy.html', get_base_context())

def shipping_policy(request): return render(request, 'shopping/shipping_policy.html', get_base_context())

def terms_of_service(request): return render(request, 'shopping/terms.html', get_base_context())

def contact_us(request): return render(request, 'shopping/contact.html', get_base_context())


# ==========================================
# SITEMAP (sitemap.xml & video-sitemap.xml)
# ==========================================
def sitemap_shop_xml(request):

    products = (
        Product.objects.filter(
            is_available=True,
            variants__is_active=True,
            variants__is_out_of_stock=False,
        )
        .distinct()
        .order_by("-created_at")
    )

    categories = (
        Category.objects.filter(
            products__is_available=True,
            products__variants__is_active=True,
            products__variants__is_out_of_stock=False,
        )
        .distinct()
        .order_by("name")
    )

    site_url = "https://allshoppinghub.in"

    xml = '<?xml version="1.0" encoding="UTF-8"?>\n'
    xml += '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'

    xml += f"""
    <url>
        <loc>{site_url}/</loc>
        <changefreq>daily</changefreq>
        <priority>1.0</priority>
    </url>
    """

    for c in categories:
        xml += f"""
        <url>
            <loc>{site_url}/shopping/category/{c.slug}/</loc>
            <changefreq>weekly</changefreq>
            <priority>0.9</priority>
        </url>
        """

    for p in products:
        lastmod_str = (
            p.created_at.strftime("%Y-%m-%d")
            if getattr(p, "created_at", None)
            else timezone.now().strftime("%Y-%m-%d")
        )
        xml += f"""
        <url>
            <loc>{site_url}/shopping/product/{p.slug}/</loc>
            <lastmod>{lastmod_str}</lastmod>
            <changefreq>weekly</changefreq>
            <priority>0.8</priority>
        </url>
        """

    xml += "</urlset>"

    return HttpResponse(
        xml,
        content_type="application/xml; charset=utf-8"
    )

def video_sitemap_xml(request):
    site_url = "https://allshoppinghub.in"

    products = (
        Product.objects.filter(
            is_available=True,
            variants__is_active=True,
            variants__is_out_of_stock=False,
            variants__video_url__isnull=False,
        )
        .exclude(variants__video_url="")
        .prefetch_related("variants")
        .distinct()
        .order_by("-created_at")
    )

    xml = """<?xml version="1.0" encoding="UTF-8"?>
<urlset
    xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"
    xmlns:video="http://www.google.com/schemas/sitemap-video/1.1">
"""

    for product in products:
        product_url = f"{site_url}/shopping/product/{product.slug}/"

        active_variants = [
            v for v in product.variants.all()
            if v.is_active and not v.is_out_of_stock
        ]

        for variant in active_variants:
            video_url = (getattr(variant, "video_url", "") or "").strip()
            thumbnail = (
                (getattr(variant, "image_url", "") or "").strip()
                or (getattr(product, "image_url", "") or "").strip()
            )

            if not video_url or not thumbnail:
                continue

            parsed = urlsplit(video_url)
            thumb_parsed = urlsplit(thumbnail)

            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                continue
            if thumb_parsed.scheme not in ("http", "https") or not thumb_parsed.netloc:
                continue

            title = escape(f"{product.title} - Product Video")
            description = escape(
                (product.meta_description or product.title or "Product video").strip()
            )

            xml += f"""
  <url>
    <loc>{escape(product_url)}</loc>
    <video:video>
      <video:thumbnail_loc>{escape(thumbnail)}</video:thumbnail_loc>
      <video:title>{title}</video:title>
      <video:description>{description}</video:description>
      <video:content_loc>{escape(video_url)}</video:content_loc>
    </video:video>
  </url>
"""

    xml += "\n</urlset>"

    return HttpResponse(
        xml,
        content_type="application/xml; charset=utf-8"
    )
# ==========================================
# SHOP NOW CLICK TRACKING API (INDIA ONLY)
# ==========================================

def _get_client_ip(request):
    cf_ip = request.META.get("HTTP_CF_CONNECTING_IP")
    if cf_ip:
        return cf_ip.strip()
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "").strip()


def _lookup_geo_ip(ip_address):
    if not ip_address or ip_address in ("127.0.0.1", "::1", "localhost"):
        return "IN", "Unknown", "Unknown"
    try:
        req = urllib.request.Request(
            f"https://ipwho.is/{ip_address}",
            headers={"User-Agent": "UttarworldTracker/1.0"}
        )
        with urllib.request.urlopen(req, timeout=3) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            if payload.get("success"):
                country_code = (payload.get("country_code") or "").upper()
                city = payload.get("city") or "Unknown"
                state = payload.get("region") or "Unknown"
                return country_code, city, state
    except Exception:
        pass
    return "", "Unknown", "Unknown"


@csrf_exempt
def track_shop_now_click(request):
    if request.method != "POST":
        return JsonResponse({"status": "invalid method"}, status=405)

    try:
        data = json.loads(request.body.decode("utf-8") or "{}")
    except Exception:
        data = {}

    product_id = data.get("product_id")
    variant_id = data.get("variant_id")
    raw_source = data.get("store_name", "").strip()

    product = None
    variant = None

    if product_id:
        try:
            product = Product.objects.filter(pk=product_id).first()
            if product and not store_name:
                store_name = (product.store_name or "").strip()
        except Exception:
            pass

    if variant_id and product:
        try:
            variant = ProductVariant.objects.filter(pk=variant_id, product=product).first()
            if variant and getattr(variant, 'store_name', None):
                store_name = variant.store_name or store_name.strip()
        except Exception:
            pass

    ip_address = _get_client_ip(request)
    cf_country = (request.META.get("HTTP_CF_IPCOUNTRY") or "").upper()
    country_code, city, state = _lookup_geo_ip(ip_address)
    effective_country = cf_country or country_code or "IN"

    user_agent = request.META.get('HTTP_USER_AGENT', '').lower()
    referrer = request.META.get('HTTP_REFERER', '').lower()
    
  # Detect exact traffic source
    if "google" in referrer or "google.com" in referrer:
        traffic_source = "Google Search"
    elif "facebook" in referrer or "fb.me" in referrer:
        traffic_source = "Facebook"
    elif "instagram" in referrer:
        traffic_source = "Instagram"
    elif "whatsapp" in referrer:
        traffic_source = "WhatsApp"
    elif "pinterest" in referrer:
        traffic_source = "Pinterest"
    elif any(bot in user_agent for bot in ['bot', 'crawl', 'spider', 'googlebot', 'bingbot']):
        traffic_source = "Bot"
    else:
        traffic_source = "Direct/Organic"

    try:
        # Create Click in Admin DB
        ShopNowClick.objects.create(
            product=product,
            variant=variant,
            store_name=store_name or "Unknown Store",
            traffic_source=traffic_source,
            city=city or "Unknown",
            country=effective_country,
            clicked_at=timezone.now()
        )

        # Cleanup old logs (keep last 30 days)
        one_month_ago = timezone.now() - timedelta(days=30)
        ShopNowClick.objects.filter(clicked_at__lt=one_month_ago).delete()

        return JsonResponse({"status": "success", "recorded": True})
    except Exception as e:
        return JsonResponse({"status": "error", "message": str(e)}, status=500)


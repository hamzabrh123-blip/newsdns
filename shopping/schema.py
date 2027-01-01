# shopping/schema.py
import json
import re
from decimal import Decimal, InvalidOperation
from django.utils.html import strip_tags

SITE_URL = "https://allshoppinghub.in"
SITE_NAME = "All Shopping Hub"
DEFAULT_PRICE_VALID_UNTIL = "2027-12-31"


def _clean_text(value, fallback="", max_len=None):
    text = strip_tags(str(value or "")).strip()
    text = re.sub(r"\s+", " ", text)
    if not text:
        text = fallback
    if max_len and len(text) > max_len:
        return text[: max_len - 3].rstrip() + "..."
    return text


def _clean_price(value):
    if value is None or value == "":
        return None
    cleaned = re.sub(r"[^\d.]", "", str(value))
    if not cleaned:
        return None
    try:
        amount = Decimal(cleaned)
    except InvalidOperation:
        return None
    if amount <= 0:
        return None
    return f"{amount:.2f}"


def _normalize_currency(currency_value):
    raw = str(currency_value or "").strip().upper()
    if raw in ("₹", "INR", "RS", "RS."):
        return "INR"
    if raw in ("$", "USD"):
        return "USD"
    if raw in ("€", "EUR"):
        return "EUR"
    return raw or "INR"


def _shipping_details(currency="INR"):
    return {
        "@type": "OfferShippingDetails",
        "shippingRate": {
            "@type": "MonetaryAmount",
            "value": "0.00",
            "currency": currency,
        },
        "shippingDestination": {
            "@type": "DefinedRegion",
            "addressCountry": "IN",
        },
        "deliveryTime": {
            "@type": "ShippingDeliveryTime",
            "handlingTime": {
                "@type": "QuantitativeValue",
                "minValue": 1,
                "maxValue": 3,
                "unitCode": "DAY",
            },
            "transitTime": {
                "@type": "QuantitativeValue",
                "minValue": 3,
                "maxValue": 7,
                "unitCode": "DAY",
            },
        },
    }


def _return_policy():
    return {
        "@type": "MerchantReturnPolicy",
        "applicableCountry": "IN",
        "returnPolicyCategory": "https://schema.org/MerchantReturnFiniteReturnWindow",
        "merchantReturnDays": 7,
        "returnMethod": "https://schema.org/ReturnByMail",
        "returnFees": "https://schema.org/FreeReturn",
    }


def _brand_node(product):
    brand_name = _clean_text(
        getattr(product, "brand", None) or getattr(product, "store_name", None),
        fallback=SITE_NAME,
        max_len=100,
    )
    return {
        "@type": "Brand",
        "name": brand_name,
    }


def build_org_schema(home_seo=None):
    org = {
        "@type": "Organization",
        "@id": f"{SITE_URL}/#organization",
        "name": SITE_NAME,
        "url": f"{SITE_URL}/",
        "logo": {
            "@type": "ImageObject",
            "url": f"{SITE_URL}/static/images/allshoppinghub-shopping-icon.png",
        },
        "email": "hamzabrh@gmail.com",
        "sameAs": ["https://www.facebook.com/allshoppinghub"],
    }
    website = {
        "@type": "WebSite",
        "@id": f"{SITE_URL}/#website",
        "url": f"{SITE_URL}/",
        "name": SITE_NAME,
        "publisher": {"@id": f"{SITE_URL}/#organization"},
    }
    if home_seo and getattr(home_seo, "meta_description", None):
        desc = _clean_text(home_seo.meta_description, max_len=300)
        org["description"] = desc
        website["description"] = desc
    return {
        "@context": "https://schema.org",
        "@graph": [org, website],
    }


def build_product_schema(request, product, variants):
    main_url = f"{SITE_URL}{request.path}"
    title = _clean_text(getattr(product, "title", None), fallback="Product", max_len=150)
    description = _clean_text(
        getattr(product, "meta_description", None) or getattr(product, "description", None),
        fallback=f"Shop {title} online at {SITE_NAME}.",
        max_len=300,
    )
    brand = _brand_node(product)
    currency = _normalize_currency(getattr(product, "currency", None))
    product_img = _clean_text(getattr(product, "image_url", None))

    has_variant = []
    for variant in variants:
        variant_code = _clean_text(getattr(variant, "variant_code", None), max_len=60)
        suffix = variant_code or f"Variant {variant.id}"
        variant_name = _clean_text(f"{title} - {suffix}", max_len=150)
        variant_url = f"{main_url}?v={variant.id}"
        image_url = _clean_text(getattr(variant, "image_url", None)) or product_img

        price = (
            _clean_price(getattr(variant, "selling_price", None))
            or _clean_price(getattr(product, "selling_price", None))
            or _clean_price(getattr(product, "mrp_price", None))
        )

        in_stock = bool(
            getattr(product, "is_available", True)
            and not getattr(variant, "is_out_of_stock", False)
        )

        node = {
            "@type": "Product",
            "@id": f"{variant_url}#product",
            "name": variant_name,
            "description": description,
            "brand": brand,
            "sku": _clean_text(variant_code or variant.id, max_len=80),
            "url": variant_url,
        }
        if image_url:
            node["image"] = image_url

        if price:
            node["offers"] = {
                "@type": "Offer",
                "url": variant_url,
                "price": price,
                "priceCurrency": currency,
                "priceValidUntil": DEFAULT_PRICE_VALID_UNTIL,
                "availability": (
                    "https://schema.org/InStock"
                    if in_stock
                    else "https://schema.org/OutOfStock"
                ),
                "itemCondition": "https://schema.org/NewCondition",
                "hasMerchantReturnPolicy": _return_policy(),
                "shippingDetails": _shipping_details(currency),
            }
        has_variant.append(node)

    group = {
        "@type": "ProductGroup",
        "@id": f"{main_url}#product-group",
        "name": title,
        "url": main_url,
        "productGroupID": str(product.id),
        "description": description,
        "brand": brand,
        "hasVariant": has_variant,
    }

    avg_rating = getattr(product, "average_rating", None)
    review_count = getattr(product, "review_count", None)
    if avg_rating and review_count:
        group["aggregateRating"] = {
            "@type": "AggregateRating",
            "ratingValue": str(avg_rating),
            "reviewCount": str(review_count),
        }
        group["review"] = {
            "@type": "Review",
            "reviewRating": {
                "@type": "Rating",
                "ratingValue": str(avg_rating),
                "bestRating": "5",
            },
            "author": {
                "@type": "Organization",
                "name": f"{SITE_NAME} Verified Buyers",
            },
        }

    graph = [
        {
            "@type": "Organization",
            "@id": f"{SITE_URL}/#organization",
            "name": SITE_NAME,
            "url": f"{SITE_URL}/",
        },
        {
            "@type": "WebSite",
            "@id": f"{SITE_URL}/#website",
            "url": f"{SITE_URL}/",
            "name": SITE_NAME,
            "publisher": {"@id": f"{SITE_URL}/#organization"},
        },
        group,
    ]

    video_url = getattr(product, "video_url", None)
    upload_date = getattr(product, "video_upload_date", None)
    if video_url and upload_date:
        first_variant = variants[0] if variants else None
        thumb = (
            _clean_text(getattr(product, "video_thumbnail_url", None))
            or _clean_text(getattr(first_variant, "image_url", None))
            or product_img
            or f"{SITE_URL}/static/default-thumb.jpg"
        )
        video_node = {
            "@type": "VideoObject",
            "@id": f"{main_url}#product-video",
            "name": _clean_text(f"{title} - Product Video", max_len=150),
            "description": description,
            "about": {"@id": f"{main_url}#product-group"},
            "thumbnailUrl": thumb,
            "uploadDate": upload_date.isoformat() if hasattr(upload_date, "isoformat") else str(upload_date),
            "publisher": {"@id": f"{SITE_URL}/#organization"},
        }
        if getattr(product, "video_content_url", None):
            video_node["contentUrl"] = product.video_content_url
        if getattr(product, "video_embed_url", None):
            video_node["embedUrl"] = product.video_embed_url
        graph.append(video_node)

    return {
        "@context": "https://schema.org",
        "@graph": graph,
    }


def build_category_schema(request, category, products_page):
    page_url = f"{SITE_URL}{request.path}"
    cat_name = _clean_text(getattr(category, "name", None), fallback="Collection", max_len=150)
    cat_desc = _clean_text(
        getattr(category, "meta_description", None) or getattr(category, "description", None),
        fallback=f"Shop {cat_name} online at {SITE_NAME}.",
        max_len=300,
    )

    items = []
    for idx, entry in enumerate(list(products_page)[:20], start=1):
        prod = entry.get("product") if isinstance(entry, dict) else entry
        var = entry.get("variant") if isinstance(entry, dict) else None
        if not prod or not getattr(prod, "title", None):
            continue

        item_name = _clean_text(prod.title, max_len=150)
        item_url = f"{SITE_URL}/shopping/product/{prod.slug}/"
        currency = _normalize_currency(getattr(prod, "currency", None))
        price = (
            _clean_price(entry.get("selling_price") if isinstance(entry, dict) else None)
            or _clean_price(getattr(var, "selling_price", None))
            or _clean_price(getattr(prod, "selling_price", None))
        )
        image_url = _clean_text(getattr(var, "image_url", None)) or _clean_text(
            getattr(prod, "image_url", None)
        )
        in_stock = bool(
            getattr(prod, "is_available", True)
            and not getattr(var, "is_out_of_stock", False)
        )

        item_obj = {
            "@type": "Product",
            "name": item_name,
            "description": _clean_text(
                getattr(prod, "meta_description", None),
                fallback=f"Shop {item_name} at {SITE_NAME}.",
                max_len=200,
            ),
            "brand": _brand_node(prod),
            "url": item_url,
        }
        if image_url:
            item_obj["image"] = image_url

        if price:
            item_obj["offers"] = {
                "@type": "Offer",
                "url": item_url,
                "price": price,
                "priceCurrency": currency,
                "priceValidUntil": DEFAULT_PRICE_VALID_UNTIL,
                "availability": (
                    "https://schema.org/InStock"
                    if in_stock
                    else "https://schema.org/OutOfStock"
                ),
                "hasMerchantReturnPolicy": _return_policy(),
                "shippingDetails": _shipping_details(currency),
            }

        items.append({
            "@type": "ListItem",
            "position": idx,
            "item": item_obj,
        })

    schema = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": cat_name,
        "description": cat_desc,
        "url": page_url,
        "mainEntity": {
            "@type": "ItemList",
            "itemListElement": items,
        },
    }
    if getattr(category, "image_url", None):
        schema["image"] = category.image_url
    return schema


def to_json_ld(schema_dict):
    return json.dumps(schema_dict, ensure_ascii=False)

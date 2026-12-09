import re
import json
import requests
from bs4 import BeautifulSoup
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from shopping.models import ProductVariant

class Command(BaseCommand):
    help = 'Advanced background stock and price checker with JSON-LD and precise multi-store parsing'

    def add_arguments(self, parser):
        parser.add_argument(
            'category_slug',
            type=str,
            nargs='?',
            help='Slug of a specific category to scan (e.g. body-care)'
        )

    def handle(self, *args, **kwargs):
        cat_slug = kwargs.get('category_slug')

        variants_qs = ProductVariant.objects.select_related('product', 'product__category')

        if cat_slug:
            variants_qs = variants_qs.filter(product__category__slug__iexact=cat_slug)
            self.stdout.write(self.style.NOTICE(f"--- Scanning Category: '{cat_slug}' ---"))
        else:
            self.stdout.write(self.style.WARNING("--- Scanning ALL Categories ---"))

        variants = variants_qs.all()
        total_count = variants.count()

        if total_count == 0:
            self.stdout.write(self.style.ERROR(f"No variants found for category slug: '{cat_slug}'"))
            return

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,hi;q=0.8",
        }

        self.stdout.write(self.style.SUCCESS(f"Scan Started: Total variants to check: {total_count}"))

        for variant in variants:
            close_old_connections()

            url = variant.earn_karo_url
            if not url:
                continue

            store = variant.product.store_name.lower() if variant.product and variant.product.store_name else ""
            if not store:
                store = url.lower()

            try:
                response = requests.get(url, headers=headers, timeout=15)
                
                if response.status_code != 200:
                    self.stdout.write(self.style.ERROR(f"[SKIP/HTTP {response.status_code}] {variant.product.title}"))
                    continue

                soup = BeautifulSoup(response.text, 'html.parser')
                page_text = soup.get_text().lower()

                if len(page_text) < 300 or "access denied" in page_text or "cloudflare" in page_text:
                    self.stdout.write(self.style.ERROR(f"[BLOCKED] {variant.product.title} - Skipping"))
                    continue

                out_of_stock = False
                
                # --- OUT OF STOCK CHECK ---
                oos_keywords = [
                    "sold out", "out of stock", "currently unavailable", 
                    "currently sold out", "this product is currently sold out",
                    "notify me", "product not available", "unavailable"
                ]
                
                if any(kw in page_text for kw in oos_keywords):
                    out_of_stock = True

                if 'flipkart' in store or 'shopsy' in store or 'flipkart.com' in url or 'shopsy.in' in url:
                    if "sold out" in page_text or "notify me" in page_text or "currently out of stock" in page_text:
                        out_of_stock = True

                if 'myntra' in store or 'myntra.com' in url:
                    if "sold out" in page_text or "currently out of stock" in page_text or not soup.select('div.pdp-price-info'):
                        out_of_stock = True

                updated = False
                change_logs = []

                if out_of_stock:
                    if not variant.is_out_of_stock:
                        variant.is_out_of_stock = True
                        updated = True
                    if variant.is_active:
                        variant.is_active = False
                        if hasattr(variant, 'image') and variant.image:
                            variant.image = None
                        change_logs.append("Deactivated (Out of Stock)")
                        updated = True
                else:
                    new_price = None

                    # --- 1. SMART JSON-LD EXTRACTION (Bypasses UI blocks for Flipkart/Amazon/Myntra) ---
                    try:
                        json_ld_tags = soup.find_all('script', type='application/ld+json')
                        for tag in json_ld_tags:
                            data = json.loads(tag.string or '')
                            if isinstance(data, list):
                                items = data
                            else:
                                items = [data]
                            
                            for item in items:
                                if isinstance(item, dict):
                                    # Product schema check
                                    offers = item.get('offers')
                                    if offers:
                                        if isinstance(offers, list):
                                            price_val = offers[0].get('price') or offers[0].get('lowPrice')
                                        else:
                                            price_val = offers.get('price') or offers.get('lowPrice')
                                        
                                        if price_val:
                                            clean_p = re.sub(r'[^\d.]', '', str(price_val)).split('.')[0]
                                            if clean_p and len(clean_p) <= 6:
                                                new_price = clean_p
                                                break
                            if new_price:
                                break
                    except Exception:
                        pass

                    # --- 2. STORE-WISE CSS SELECTORS FALLBACK ---
                    if not new_price:
                        price_selectors = [
                            'div.Nx9fbj',                 # Flipkart Current Price
                            'div._30jeq3',                # Flipkart Legacy Price class
                            'span.pdp-price strong',      # Myntra Price
                            'span.a-price-whole',         # Amazon Price
                            'div[class*="selling-price"]',
                            'span[class*="price"]'
                        ]
                        
                        for selector in price_selectors:
                            element = soup.select_one(selector)
                            if element:
                                raw_price_text = element.get_text()
                                clean_nums = re.sub(r'[^\d]', '', raw_price_text)
                                if clean_nums and len(clean_nums) <= 6:  
                                    new_price = clean_nums
                                    break

                    # --- 3. REGEX TEXT FALLBACK ---
                    if not new_price:
                        matches = re.findall(r'(?:₹|rs\.?)\s*(\d{2,5})', page_text)
                        if matches:
                            new_price = matches[0]

                    if new_price:
                        if variant.is_out_of_stock:
                            variant.is_out_of_stock = False
                            change_logs.append("Marked In-Stock")
                            updated = True
                        if not variant.is_active:
                            variant.is_active = True
                            change_logs.append("Activated")
                            updated = True

                        if str(variant.selling_price) != str(new_price):
                            old_price = variant.selling_price
                            variant.selling_price = new_price
                            change_logs.append(f"Price Updated: ₹{old_price} -> ₹{new_price}")
                            updated = True
                    else:
                        self.stdout.write(self.style.NOTICE(f"[PRICE NOT FOUND] {variant.product.title} - Keeping old price"))

                if updated:
                    variant.save()
                    log_str = " | ".join(change_logs)
                    self.stdout.write(self.style.WARNING(f"[SYNC] {variant.product.title} -> {log_str}"))

            except Exception as e:
                product_title = variant.product.title if variant.product else "Unknown Product"
                self.stdout.write(self.style.ERROR(f"[ERROR] {product_title} -> {str(e)}"))

        self.stdout.write(self.style.SUCCESS("Scan cycle finished successfully!"))
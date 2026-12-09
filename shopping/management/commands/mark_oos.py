from django.core.management.base import BaseCommand
from shopping.models import ProductVariant

class Command(BaseCommand):
    help = 'Manual cleanup tool supporting both category slugs and product titles'

    def add_arguments(self, parser):
        parser.add_argument('query', type=str, help='Category slug or Product keyword')

    def handle(self, *args, **kwargs):
        query = kwargs['query'].strip()
        
        # 1. Pehle Category Slug se match karne ki koshish karo
        variants = ProductVariant.objects.filter(product__category__slug__iexact=query)
        match_type = "Category Slug"

        # 2. Agar category se nahi mila, toh Product Title mein search karo
        if not variants.exists():
            variants = ProductVariant.objects.filter(product__title__icontains=query)
            match_type = "Product Title Keyword"

        count = variants.count()
        if count == 0:
            self.stdout.write(self.style.ERROR(f"No variants found matching: '{query}'"))
            return

        self.stdout.write(self.style.SUCCESS(f"Found {count} variant(s) using {match_type}. Deactivating..."))

        updated_count = 0
        for variant in variants:
            variant.is_active = False
            variant.is_out_of_stock = True
            if hasattr(variant, 'image') and variant.image:
                variant.image = None
            variant.save()
            updated_count += 1
            self.stdout.write(self.style.WARNING(f"   [DEACTIVATED] {variant.product.title}"))

        self.stdout.write(self.style.SUCCESS(f"Successfully deactivated {updated_count} variant(s)!"))
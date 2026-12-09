import os
import sys
from django.apps import AppConfig

class ShoppingConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'shopping'

    def ready(self):
        # Background scheduler ko hamesha ke liye uda diya hai taaki koi kachra run na ho
        pass
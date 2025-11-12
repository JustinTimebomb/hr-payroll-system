from django.apps import AppConfig
import os
import sys

class UiConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'ui'

    def ready(self):
        # Import and register template tags
        from . import templatetags

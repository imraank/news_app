"""Django application configuration for the newsroom app."""

from django.apps import AppConfig


class NewsroomConfig(AppConfig):
    """Application configuration for the newsroom app."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'newsroom'

    def ready(self):
        """Import signal handlers when Django starts the app."""

        import newsroom.signals  # noqa: F401

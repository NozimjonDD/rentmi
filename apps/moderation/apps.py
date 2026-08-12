from django.apps import AppConfig


class ModerationConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.moderation"
    verbose_name = "Moderation"

    def ready(self):
        # Import side-effect: registers signal handlers.
        from apps.moderation import signals  # noqa: F401

from django.apps import AppConfig


class ServiceConfig(AppConfig):
    name = "septicdue.service"
    label = "service"
    verbose_name = "Provider reports"

    def ready(self):
        from septicdue.service import signals  # noqa: F401

from django.apps import AppConfig


class RuntimeConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "wg_runtime.runtime"
    verbose_name = "WG Runtime"

    def ready(self):
        from .integrations.context import init_runtime_integration_context

        init_runtime_integration_context()
        from wg_contracts.django_sites import register_checks

        register_checks()
        # Register model signals.
        from . import signals  # noqa: F401

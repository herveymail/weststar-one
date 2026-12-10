from django.apps import AppConfig


class IntegrationsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.integrations"
    label = "integrations"

    def ready(self):
        from django.db.models.signals import post_save

        from apps.crm.models import Client, Contact

        def client_saved(sender, instance, **kw):
            from .staffshield import mark_dirty
            mark_dirty(instance.pk)

        def contact_saved(sender, instance, **kw):
            if instance.is_primary and instance.client_id:
                from .staffshield import mark_dirty
                mark_dirty(instance.client_id)

        # StaffShield gets the client's name, industry, main contact and status: send changes on the next sync.
        post_save.connect(client_saved, sender=Client, dispatch_uid="staffshield_client", weak=False)
        post_save.connect(contact_saved, sender=Contact, dispatch_uid="staffshield_contact", weak=False)

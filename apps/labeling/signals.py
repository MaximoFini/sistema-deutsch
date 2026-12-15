from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.catalog.models import Variant

from . import codes
from .models import VariantCode


@receiver(post_save, sender=Variant, dispatch_uid="labeling.assign_code")
def assign_code_on_save(sender, instance, raw=False, **kwargs):
    """Toda variante activa recibe su código al crearse o al reactivarse."""
    if raw or not instance.is_active:
        return
    if not VariantCode.objects.filter(variant_id=instance.pk).exists():
        codes.assign_code(instance)

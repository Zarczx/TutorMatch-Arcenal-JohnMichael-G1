from decimal import Decimal

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

CACHE_KEY = "tutormatch:site-settings"
CACHE_SECONDS = 30  # each server process re-reads within 30 seconds of a change


class SiteSettings(models.Model):
    """Policy values staff can change without a code edit. There is only ever one row (pk=1)."""
    cancellation_window_hours = models.PositiveSmallIntegerField(
        default=12, validators=[MaxValueValidator(168)],
        help_text="Confirmed sessions can be cancelled freely until this many hours before they start.")
    strike_threshold = models.PositiveSmallIntegerField(
        default=3, validators=[MinValueValidator(1), MaxValueValidator(50)],
        help_text="Late cancellations or confirmed no-shows that flag a user for review.")
    strike_window_days = models.PositiveSmallIntegerField(
        default=60, validators=[MinValueValidator(1), MaxValueValidator(365)],
        help_text="Strikes older than this many days stop counting.")
    min_hourly_rate = models.DecimalField(max_digits=7, decimal_places=2, default=Decimal("0"),
                                          validators=[MinValueValidator(0)])
    max_hourly_rate = models.DecimalField(max_digits=7, decimal_places=2, default=Decimal("1000"),
                                          validators=[MinValueValidator(1)])
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")

    class Meta:
        verbose_name = verbose_name_plural = "site settings"

    def __str__(self):
        return "Site settings"

    def clean(self):
        if self.min_hourly_rate is not None and self.max_hourly_rate is not None \
                and self.min_hourly_rate > self.max_hourly_rate:
            raise ValidationError({"min_hourly_rate": "The minimum rate can’t be above the maximum."})

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
        cache.delete(CACHE_KEY)

    def delete(self, *args, **kwargs):
        raise ValidationError("Site settings can’t be deleted.")

    @classmethod
    def load(cls):
        obj = cache.get(CACHE_KEY)
        if obj is None:
            obj, _ = cls.objects.get_or_create(pk=1)
            cache.set(CACHE_KEY, obj, CACHE_SECONDS)
        return obj

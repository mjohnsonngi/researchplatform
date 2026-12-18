from django.conf import settings
from django.db import models


class ExportLog(models.Model):
    """One row per CSV download: who, when, which filters, how many rows. Re-creates any export."""
    GRAINS = [('person', 'One row per person'), ('assay', 'One row per assay'),
              ('pair', 'QTL pairs (genetic + molecular)')]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL,
                             related_name='+')
    created = models.DateTimeField(auto_now_add=True)
    grain = models.CharField(max_length=10, choices=GRAINS)
    querystring = models.TextField(blank=True, help_text="Re-open the finder with these filters.")
    recipe = models.JSONField(default=dict)
    n_rows = models.PositiveIntegerField(default=0)
    n_people = models.PositiveIntegerField(default=0)
    filename = models.CharField(max_length=120)

    class Meta:
        ordering = ['-created']
        permissions = [('use_finder', 'Can use the finder and download CSV exports')]

    def __str__(self):
        return self.filename

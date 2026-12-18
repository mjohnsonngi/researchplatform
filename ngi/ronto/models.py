from django.core.exceptions import ValidationError
from django.db import models

from sarlacc.models import (
    Assay, AssayType, Datafreeze, GeneticAssayFields, Layer, Project,
    touch_freeze_on_membership_change,
)


# Stands in for the sequencing center when it isn't known (current naming convention).
UNKNOWN_SEQCENTER = 'SC'


class WXSProject(Project):
    seqcenter = models.CharField(
        max_length=10, blank=True, default=UNKNOWN_SEQCENTER,
        help_text="Sequencing center. Leave as SC if unknown; a blank value is also written as SC.")
    WXS_CHOICES = [
        ('G', "WGS"), ('E', "WES"), ('B', "WGS_WES"), ('U', "Unknown"),
    ]
    wxs = models.CharField(max_length=1, choices=WXS_CHOICES, default='U')

    def build_full_name(self):
        "e.g. 201807_SC_WGS_PPMI  (YYYYMM, center, WGS/WES, short name)"
        return '%s_%s_%s_%s' % (
            self.start_date.strftime('%Y%m'),
            (self.seqcenter or UNKNOWN_SEQCENTER).upper(),
            self.get_wxs_display(),
            self.short_name.upper())


class WXSAssay(GeneticAssayFields, Assay):
    LAYER = Layer.GENETICS
    PROJECT_ATTR = 'wxsproject'

    class Meta:
        verbose_name = 'WGS/WES assay'

    def clean(self):
        super().clean()
        if self.assay_type not in (AssayType.WGS, AssayType.WES):
            raise ValidationError({'assay_type': 'Choose WGS or WES for a sequencing assay.'})


class WXSDatafreeze(Datafreeze):
    assays = models.ManyToManyField(WXSAssay, blank=True, related_name='datafreezes')


touch_freeze_on_membership_change(WXSDatafreeze)

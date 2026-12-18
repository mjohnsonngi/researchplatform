"""Create the Participant -> Sample -> Assay chain for data we did not generate ourselves.

Each function is "get or create", so running an import twice never makes duplicates.
Outside data usually arrives with just an ID, so these create minimal stub rows:

  Participant  only the unique_pheno_id (COHORT_IDNUM)
  Sample       no barcode, flagged physical_sample=False, tissue as given (default Unknown)
  Assay        linked to the sample and project; QC starts as not passed

Clinical information can arrive later as Phenotype records; matching them to the participant
is by the same COHORT_IDNUM, so nothing needs redoing.
"""
from .models import Participant, Sample


def get_or_create_participant(unique_pheno_id):
    participant = Participant.objects.filter(unique_pheno_id__iexact=unique_pheno_id).first()
    if participant:
        return participant, False
    return Participant.objects.create(unique_pheno_id=unique_pheno_id), True


def get_or_create_stub_sample(participant, tissue):
    """The participant's data-only sample for this tissue (no barcode, no physical specimen).

    Assumes one such sample per participant and tissue, which is right for public data. If a
    participant really has several unbarcoded samples, give them barcodes instead.
    """
    sample = Sample.objects.filter(
        participant=participant, barcode__isnull=True, tissue=tissue, physical_sample=False).first()
    if sample:
        return sample, False
    return Sample.objects.create(participant=participant, tissue=tissue, physical_sample=False), True


def get_or_create_assay(assay_model, sample, project, **fields):
    """The assay of this type for this sample in this project, creating it if missing.

    `fields` are layer-specific values, e.g. assay_type='WGS' for a WGS/WES assay.
    """
    assay = assay_model.objects.filter(sample=sample, project=project).first()
    if assay:
        return assay, False
    assay = assay_model(sample=sample, project=project, **fields)
    assay.clean()    # type/project checks (full_clean would trip over fields set in save())
    assay.save()
    return assay, True

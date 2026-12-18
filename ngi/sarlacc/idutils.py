"""ID helpers with no Django imports (easy to test on their own)."""

MAX_UPID = 40          # Participant.unique_pheno_id length
MAX_ID_NUMBER = 30     # Phenotype.id_name length
MAX_COHORT = 15        # Phenotype.cohort length
MAX_BARCODE = 30       # Sample.barcode length


def split_unique_pheno_id(upid):
    """'NIALOAD_19_L0022_X' -> ('NIALOAD', '19_L0022_X'). Splits on the FIRST underscore only,
    because the ID part of some cohorts contains underscores."""
    upid = (upid or '').strip()
    cohort, sep, id_name = upid.partition('_')
    if not sep or not cohort or not id_name:
        raise ValueError("'%s' is not in COHORT_IDNUM form" % upid)
    return cohort, id_name


def to_unique_pheno_id(raw, cohort, strip_prefix=''):
    """Turn an outside ID into our COHORT_IDNUM form.

        to_unique_pheno_id('PPMISI012345', 'PPMI', 'PPMISI')  ->  'PPMI_012345'

    Leading zeros are kept. Raises ValueError (with a readable message) for anything that
    wouldn't fit, so a bad row is caught instead of creating a malformed participant.
    """
    raw = (raw or '').strip()
    if not raw:
        raise ValueError('empty ID')
    if not cohort or len(cohort) > MAX_COHORT or '_' in cohort:
        raise ValueError("cohort '%s' must be 1-%d characters with no underscore" % (cohort, MAX_COHORT))
    if strip_prefix:
        if not raw.upper().startswith(strip_prefix.upper()):
            raise ValueError("'%s' does not start with the prefix '%s'" % (raw, strip_prefix))
        raw = raw[len(strip_prefix):].strip()
    if not raw:
        raise ValueError('nothing left after removing the prefix')
    if len(raw) > MAX_ID_NUMBER:
        raise ValueError("ID number '%s' is longer than %d characters" % (raw, MAX_ID_NUMBER))
    return '%s_%s' % (cohort, raw.upper())

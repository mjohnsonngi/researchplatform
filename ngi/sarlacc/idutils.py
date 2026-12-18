"""ID helpers with no Django imports (easy to test on their own)."""

MAX_ID_NUMBER = 10     # Phenotype.id_name length
MAX_COHORT = 15        # Phenotype.cohort length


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

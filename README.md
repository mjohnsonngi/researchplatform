# researchplatform

Internal database for finding samples across omics layers to support GWAS and QTL analyses.
Pilot scope: genetic (array, WGS/WES) and proteomic data. Django 5.2 + Postgres 17.

| App | Purpose |
|---|---|
| `sarlacc` | Core: participants, phenotypes, statuses, samples, tissue hierarchy, projects, the shared `Assay` table, data freezes |
| `bantha` | Genotyping arrays |
| `ronto` | WGS / WES |
| `tauntaun` | Proteomics |

## First-time setup (Docker)

```bash
cp .env.example .env          # then edit: set DJANGO_SECRET_KEY and POSTGRES_PASSWORD
docker compose build
docker compose up -d db
docker compose run --rm web python manage.py makemigrations
docker compose run --rm web python manage.py migrate
docker compose run --rm web python manage.py seed_vocab
docker compose run --rm web python manage.py createsuperuser
docker compose up -d
```

Open http://localhost:8215/ (redirects to the admin).

## Running without Docker (to try it before the server is ready)

You need Python 3.12+ and a local Postgres 15+ with an empty database and user.

```bash
python -m venv .venv && source .venv/bin/activate
grep -v pygraphviz requirements.txt | pip install -r /dev/stdin   # pygraphviz is only for ER diagrams
cp .env.example .env     # set POSTGRES_HOST=localhost and your local DB name/user/password
cd ngi
python manage.py makemigrations
python manage.py migrate
python manage.py seed_vocab
python manage.py createsuperuser
python manage.py runserver 8215
```

(Settings read `.env` from the repo root automatically when it isn't running in Docker.)

## Everyday commands

```bash
# prefix with:  docker compose run --rm web   (when using Docker)
python manage.py shell_plus
python manage.py check
python manage.py graph_models -a -o models.png      # ER diagram
python manage.py collectstatic --noinput            # only with DEBUG=False
```

## How the data fits together

- **Participant** is known only by its `unique_pheno_id` (`COHORT_IDNUM`, e.g. `DIAN_ABC123`), which is
  unique. If two participant records are the same person, point one's **alias** at the other;
  `participant.canonical` follows the chain.
- **Phenotype** is a record exactly as received: `cohort` + `id_name` plus the clinical fields. Its
  `participant` link starts empty. Select records in the admin and run **"Match selected (unmatched)
  records to participants by ID"**; it only fills empty links, so it never undoes a deliberate fix. To
  handle a swap, edit the phenotype's participant directly (every change is kept under **History**).
- **Race and ethnicity** are not on Participant or Phenotype. They are calculated per assay, so they live on
  the array and WGS/WES assays.
- **Statuses.** A phenotype's `final_cc_status` points at a row in **Case/control statuses**, and each
  status points at a **Simple status**. The simple status shown for a phenotype is looked up through that
  mapping, so changing a mapping updates every phenotype immediately.
  - Day to day: open *Case/control statuses* in the admin. The Simple status column is editable right in
    the list, with a "Not mapped yet" filter. Changes are recorded in History.
  - Bulk update from your spreadsheet (CSV or Excel), safe to re-run any time:
    ```bash
    python manage.py import_status_map statuses.xlsx --status-col "<status column header>" \
        --simple-col "<simple status column header>" --dry-run     # preview; drop --dry-run to save
    ```
    New statuses are added, changed mappings are updated, and a blank simple status never erases an
    existing mapping.
- **Sample** belongs to a participant, has a **Tissue** and an optional barcode (up to 16 characters). A
  barcode must be unique when present; unknown barcodes are stored as empty, and IDs built from them use
  a placeholder like `UNK57`. Tissues form a hierarchy (Brain > region, Blood > Whole blood / Plasma, CSF,
  iPSC, Unknown); add brain regions in the admin with Parent = Brain. `brain.self_and_descendants()`
  returns Brain plus every region.
- **Assay** is one assay on one sample, in any layer; array, WGS/WES and proteomics each extend it.
  `qc_pass` is a yes/no (new assays start as not passed). The Assays page shows every layer together
  with bulk pass/fail and CSV export.
- **Datafreeze** is an optional, named collection of assays. An assay can be in no freeze, one, or several.
  Add assays from the freeze's page (searchable picker). On the Assays page, filter by freeze, or by
  "(in no freeze)". Select freezes and run **Export assays in selected data freezes to CSV**.
- **Project** is a batch/run; its `full_name` is stored (e.g. `2205_BROAD_G_MYPROJECT`) and
  `Assay.full_sample_id` is `NAME^BARCODE^PROJECT`.

## Giving someone admin access

In the admin, create a user, tick **Staff status**, and grant model permissions
(add/change/view on the models they should edit).

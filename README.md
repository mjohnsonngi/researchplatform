# researchplatform

Internal database for finding samples across omics layers to support GWAS and QTL analyses.
Pilot scope: genetic (array, WGS/WES) and proteomic data. Django 5.2 + Postgres 17.

| App | Purpose |
|---|---|
| `sarlacc` | Core: participants, phenotypes, statuses, samples, tissue and ancestry hierarchies, projects, the shared `Assay` table, the base data freeze |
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
- **Phenotype** is a record exactly as received: `cohort` + `id_name` plus the clinical fields. APOE and the
  CDR fields are optional (leave blank when unknown). Its `participant` link starts empty. Select records
  in the admin and run **"Match selected (unmatched) records to participants by ID"**; it only fills empty
  links, so it never undoes a deliberate fix. To handle a swap, edit the phenotype's participant directly
  (every change is kept under **History**).
- **Statuses.** A phenotype's `final_cc_status` points at a row in **Full statuses**, and each full status
  points at a **Simple status**. The simple status shown for a phenotype is looked up through that mapping,
  so changing a mapping updates every phenotype immediately.
  - Day to day: open *Full statuses* in the admin. The Simple status column is editable right in the list,
    with a "Not mapped yet" filter. Changes are recorded in History.
  - Bulk update from your spreadsheet (CSV or Excel), safe to re-run any time:
    ```bash
    python manage.py import_status_map statuses.xlsx --status-col "<status column header>" \
        --simple-col "<simple status column header>" --dry-run     # preview; drop --dry-run to save
    ```
    New statuses are added, changed mappings are updated, and a blank simple status never erases an
    existing mapping.
- **Sample** belongs to a participant, has a **Tissue** and an optional barcode (up to 16 characters). A
  barcode must be unique when present; unknown barcodes are stored as empty, and IDs built from them use
  a placeholder like `UNK57`.
- **Tissue and Ancestry are hierarchies.** Tissue: Brain > (regions you add), Blood > Whole blood / Plasma,
  CSF, iPSC, Unknown. Ancestry: the 1000 Genomes super-populations (AFR, AMR, EAS, EUR, SAS) with their 26
  populations beneath (e.g. EUR > CEU). In the admin, the tissue and ancestry filters include everything
  beneath the row you pick (choose *Brain* and you get every brain region), and typing "Brain" in the
  search box finds samples from any region under Brain. In code:
  ```python
  brain = Tissue.objects.get(name='Brain', parent=None)
  Sample.objects.filter(tissue__in=brain.self_and_descendants())
  ```
  Add brain regions under Tissues (set Parent to Brain). Ancestry works the same way via `Ancestry`.
- **Assay** is one assay on one sample, in any layer; array, WGS/WES and proteomics each extend it.
  `qc_pass` is a yes/no (new assays start as not passed). The Assays page shows every layer together
  with bulk pass/fail and CSV export.
  - Array and WGS/WES assays also carry `reference_genome`, `PC_race` (ancestry called from PCs),
    `ADM_race` (ancestry called from ADMIXTURE), and an optional `env` path to the run's env file.
    Arrays additionally have `grouped_array` and `array_barcode`.
- **Project** is a batch/run, with a `short_name` and an `is_public_data` flag (tick it for outside data such
  as PPMI). Its `full_name` is stored (e.g. `201807_SC_WGS_PPMI`) and `Assay.full_sample_id` is
  `NAME^BARCODE^PROJECT`.
- **Datafreeze** is a named collection of assays, one kind per layer: **GWASDatafreeze**, **WXSDatafreeze**,
  **PROTDatafreeze**. Each holds only assays of its own layer. Fields: name, freeze date, description, a
  **complete** flag, and **last_modified** (also updated when assays are added or removed). An assay can be
  in no freeze, one, or several. Add assays from the freeze's page (searchable picker); on each layer's
  Assays page you can filter by freeze or by "(in no freeze)". Select freezes and run **Export assays in
  selected data freezes to CSV**.

## Adding outside / public data (e.g. PPMI WGS)

Every assay hangs off a chain: **Participant -> Sample -> Assay** (plus a **Project**). For data we did not
generate, you will know almost nothing about the person or the specimen, so those rows are created as
minimal stubs:

| Row | What it holds for outside data |
|---|---|
| Participant | just the ID, `PPMI_012345` |
| Sample | no barcode, **physical sample** unticked, tissue *Unknown* (or whatever you pass) |
| Assay | links the sample and project; QC starts as not passed |
| Project | you create it once in the admin, with **public data** ticked |

1. In the admin, add a **WGS/WES project** (e.g. short name `PPMI`, start date July 2018, sequencing center left as `SC`, type WGS, public data
   ticked). Note the full name it generates.
2. Put the IDs in a file (`.txt` with one per line, or a `.csv` / `.xlsx` with an ID column).
3. Run (use `--dry-run` first to preview):
   ```bash
   python manage.py import_public_assays ppmi_ids.txt --cohort PPMI --strip-prefix PPMISI \
       --project <full name of the project> --assay-type WGS --dry-run
   ```
   `PPMISI012345` becomes participant `PPMI_012345`; a stub sample and the WGS assay are created for it.
   Re-running reuses what exists, so it is safe to repeat or to add more IDs later. If any ID can't be
   converted, nothing is saved and the first few problems are listed.
4. **Clinical data later:** when you load PPMI phenotype records (`cohort` = `PPMI`, `id_name` = `012345`), the
   admin action *Match selected (unmatched) records to participants by ID* attaches them to the participants
   created above. A participant does not need a phenotype record to exist.
5. **Check for gaps** with the admin filters: Participants -> "has a phenotype record" / "has a sample";
   Samples -> "has an assay" and "physical sample".

The same command works for array and proteomics projects (it picks the assay type from the project).
For your own data, add samples with real barcodes in the admin or a sample-sheet importer.

## Giving someone admin access

In the admin, create a user, tick **Staff status**, and grant model permissions
(add/change/view on the models they should edit).

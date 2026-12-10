# Running Web-CDI on Google Cloud

_Updated with Claude Opus 5.5 (Nov 2026)._

Since 2026-11-19, webcdi.org runs on Google Cloud (moved from AWS; record in
[`cutover/README.md`](cutover/README.md)). Two environments, each in its own
project, built from the same configuration and the same image:

| | Production | Staging |
|---|---|---|
| Project | `hs-langcog-webcdi-prod` | `hs-langcog-webcdi` |
| Address | https://webcdi.org (global load balancer; `www` redirects) | https://webcdi-staging-qiqpffb23q-uw.a.run.app (Google sign-in) |
| Service / database | `webcdi-production`, Cloud SQL `webcdi-production-db` | `webcdi-staging`, `webcdi-staging-db` |
| Email | Postmark, From `noreply@webcdi.org` | logged, not sent |
| Deploys | each merge to `master`, **after approval** | each merge to `master`, automatically |

Data on both is Stanford Moderate Risk. Staging holds a scrubbed copy of
production and stays private.

## The image

`deploy/Dockerfile` builds the image that runs Web-CDI on Cloud Run (#677,
tracking #690). The dev image (`./Dockerfile`, used by docker-compose and CI)
is separate.

```bash
docker build -f deploy/Dockerfile -t webcdi .
```

The image runs gunicorn on `$PORT` (default 8080) as a non-root user, serves
static files itself (WhiteNoise: hashed names, Brotli/gzip, immutable caching),
and logs one JSON object per line to stdout. Any management command can run in
the same image, e.g. `python manage.py migrate` (Cloud Run jobs).

## Configuration (environment variables)

Set in the image: `AWS_INSTANCE=false`, `LOG_FORMAT=json`, `STATIC_ROOT`,
`PORT`.

Required at runtime (secrets come from Secret Manager, never the image):

| Variable | Notes |
|---|---|
| `SECRET_KEY` | required — the app refuses to start without it outside DEBUG |
| `ALLOWED_HOSTS` | JSON list, e.g. `["staging.webcdi.org", ".run.app"]` |
| `RDS_DB_NAME`, `RDS_USERNAME`, `RDS_PASSWORD`, `RDS_PORT` | Postgres |
| `RDS_HOSTNAME` | host, or `/cloudsql/<project>:<region>:<instance>` for Cloud SQL |
| `ADMINS` | `[("WebCDI","webcdi-contact@stanford.edu")]` — request errors are emailed here |
| `DEFAULT_FROM_EMAIL_NAME`, `DEFAULT_FROM_EMAIL_ADDRESS`, `DEFAULT_RECIPIENT_EMAIL`, `BROOKES_EMAIL`, `EMAIL_BACKEND` | email |
| `SITE_ID` | Django Sites row |

Optional:

| Variable | Default | Notes |
|---|---|---|
| `HTTPS_ONLY` | false | behind Cloud Run/LB: trusts `X-Forwarded-Proto`, redirects to HTTPS (except `/health/`), secure cookies, HSTS |
| `HSTS_SECONDS` | 3600 | raise once HTTPS is settled (planned after the cutover, #810) |
| `DB_CONN_MAX_AGE` | 0 | seconds to reuse DB connections (e.g. 60) |
| `WEB_CONCURRENCY`, `GUNICORN_THREADS`, `GUNICORN_TIMEOUT` | 2, 4, 300 | gunicorn |
| `PRIMARY_HOST`, `TRUSTED_ORIGINS`, `GOOGLE_ANALYTICS_ID`, `TIME_ZONE` | | see `.env.example` |
| `TEST_SITE` | false | "test site, made-up data" banner on every page and `X-Robots-Tag: noindex`; staging only (`test_site` in Terraform) |

`/health/` checks the database, cache and storage; use it for startup and
liveness probes.

## Infrastructure (`deploy/terraform`, OpenTofu)

One configuration per environment, parameterised by project (`staging.tfvars`
→ `hs-langcog-webcdi`, the dedicated project, #690; `production.tfvars` →
`hs-langcog-webcdi-prod`, which adds the load balancer in `lb.tf` for
webcdi.org, see `cutover/README.md`). It creates: APIs, an Artifact Registry
repo, Cloud SQL Postgres 16 (backups + PITR, deletion protection, reachable
only via the IAM-authenticated connector), generated secrets in Secret
Manager, runtime and scheduler service accounts (IAM grants are project-level
but conditioned to this environment's resource names), the public Cloud Run
service, and Cloud Run jobs (`migrate`, `load-instruments`, `scoring`,
`monthly-report`, `weekly-reminder`) with Cloud Scheduler triggers (email jobs
only when `enable_email_jobs = true`).

```bash
deploy/terraform/bootstrap.sh <project>            # once: private state bucket
cd deploy/terraform
tofu init -backend-config=bucket=<project>-tfstate
tofu plan -var-file=staging.tfvars -var image=<image> -out=plan.tfplan
tofu apply plan.tfplan                              # review the plan first
```

## Deploys (`.github/workflows/deploy.yml`)

After CI passes on master, GitHub Actions authenticates through Workload
Identity Federation (no keys; only `langcog/web-cdi` workflows), builds the
image on an amd64 runner, pushes it to Artifact Registry tagged with the
commit SHA, points every job at it, runs the `migrate` job, runs
`load-instruments` **only if** `instruments.json`, `instrument_families.json`,
`cdi_form_csv/` or `cdi_forms/form_data/` changed since the running image,
deploys the service,
and smoke-tests `/health/`, `/`, login and About — routing traffic back to the
previous revision if that fails. Manual run: Actions → Deploy → Run workflow.
Tofu ignores image changes, so `apply` never rolls a deploy back.

**Production** runs as a second job in the same workflow, after staging: it
waits for approval in the GitHub `production` environment (reviewers: mcfrank,
mikabr), copies the **same image** into the production registry, migrates,
reloads instruments if needed, deploys, and smoke-tests as `webcdi.org`. It
runs only while the repository variable `DEPLOY_PRODUCTION` is `true`.

- Several merges in a row each queue a production run, and only one runs at a
  time. Cancel the older waiting runs (Actions → Deploy → Cancel) and approve
  the newest, so production ends up on master's head with one approval.
- A migration in a deploy runs against production as soon as it's approved.
  Data migrations should say in their PR how many rows they change.

The deploy identity can push to the `webcdi` repository, deploy/run Cloud
Run, and act as the runtime service account only.

## Monitoring (`monitoring.tf`)

Exceptions are grouped in **Cloud Error Reporting** (the JSON logs carry
`stack_trace` + `serviceContext`). Email to webcdi-contact@stanford.edu for:
site down (`/health/` uptime check, every 5 min), ERROR logs from the service
or its jobs (at most hourly), failed job executions, >5 server errors in 10
minutes, and database CPU >80% / disk >85%.

Alerts and Django error emails go to webcdi-contact@stanford.edu. Error
emails can contain participant data: summarize them in issues, don't paste
them.

## Operating production

These need a Google account with roles on the production project.

- **Health and traffic:** `cutover/day-of/watch.sh <since-UTC>` prints
  request counts by status, error-log count and recent scoring runs (counts
  only, no identifiers).
- **One-off Django code** (counts, small fixes): `cutover/day-of/runjob.py
  webcdi-production-migrate -- shell -c "<python>"` runs it as a job
  execution and prints its log. Print aggregates, never participant data.
- **Researcher fixes** (restore a "deleted" group, grant instrument access,
  reuse a gift code): Django admin at https://webcdi.org/wcadmin/. Deleting
  never removes data; it marks rows inactive.
- **Infrastructure changes:** a saved `tofu plan` from current master,
  reviewed, then `tofu apply` of that plan (above). The production state is
  in `gs://hs-langcog-webcdi-prod-tfstate`; use a separate `TF_DATA_DIR`
  from staging's.
- **Limits to know:** Cloud Run refuses non-streamed responses over 32 MiB
  (the study API gzips its JSON for this reason, #812); the web service has
  1 CPU and 2 GiB memory (#813).
- **Backups:** daily, with point-in-time recovery; a restore to a scratch
  instance was tested on 2026-11-12 (`gcloud sql instances clone
  --point-in-time`, about 9 minutes).

First-time data: run the `migrate` job, then `load-instruments`
(`gcloud run jobs execute <name> --wait`). One-off commands run as job
executions with overridden args, e.g.
`gcloud run jobs execute webcdi-staging-migrate --args="^~^shell~-c~<python>"`.

## Staging: the public test site

Staging holds only **synthetic data** made by `seed_synthetic_data` (random
researchers, groups and responses for every instrument, scored), so it can be
public with the test-site banner. Two accounts: `staging-admin` (superuser,
for activating testers' accounts in `/wcadmin/`, since staging doesn't send
email; testers can also just use the demo account) and `demo-researcher`
(owns the demo groups). Their passwords are
passed as environment variables to the seeding run only, and kept by the team,
never in the repo.

To reset staging to fresh synthetic data (wipes everything on staging):

```bash
G="--project hs-langcog-webcdi --region us-west1 --wait"
gcloud run jobs execute webcdi-staging-migrate $G --args="^~^shell~-c~from django.conf import settings; from django.db import connection; assert settings.DJANGO_SERVER_TYPE == 'STAGING'; connection.cursor().execute('DROP SCHEMA public CASCADE; CREATE SCHEMA public'); print('CHECK reset')"
gcloud run jobs execute webcdi-staging-migrate $G
gcloud run jobs execute webcdi-staging-load-instruments $G
gcloud run jobs execute webcdi-staging-migrate $G --task-timeout=1h --args=seed_synthetic_data \
  --update-env-vars="SYNTHETIC_ADMIN_PASSWORD=$(cat admin-pw),SYNTHETIC_RESEARCHER_PASSWORD=$(cat researcher-pw)"
gcloud run jobs execute webcdi-staging-migrate $G --args="^~^shell~-c~from django.contrib.sites.models import Site; Site.objects.filter(pk=1).update(domain='webcdi-staging-qiqpffb23q-uw.a.run.app', name='Web-CDI test site')"
```

(`cutover/day-of/runjob.py` only talks to the production project.) The first
reset on 2026-12-10 took about 10 minutes: 29 groups, 290 completed and
scored administrations.

The overridden environment applies to that execution only. `seed_synthetic_data`
refuses to run on a database that already has groups, so it can't mix made-up
rows into real data.

Production cutover (done 2026-11-19): [`cutover/README.md`](cutover/README.md).
Follow-ups: #810. AWS decommissioning: #689, from about 2026-12-19.

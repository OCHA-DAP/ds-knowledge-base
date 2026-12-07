---
name: pipeline-ops
description: Deploy, debug, or modify the team's scheduled pipelines (Databricks jobs + GitHub Actions crons) — the two-axis dev/prod model, DAB conventions, secrets, and where to check what's deployed and healthy. Use BEFORE debugging a pipeline that "stopped working" or deploying/changing any scheduled job.
---

# Pipeline operations the team way

Platform reference: KB `infrastructure/databricks.md`. What's deployed and whether
it's healthy: KB `infrastructure/pipeline-registry.md` (generated; job-id-keyed,
covers Databricks AND GHA, health = last-success vs expected cadence). Per-pipeline
runbooks: KB `pipelines/*.md`.

## First move when something "stopped working"

Check **`infrastructure/pipeline-registry.md`** before reading any code — it already
knows every deployed job, its schedule, and whether it's on the rails. Many
"pipeline bugs" are a paused job, an expired token, or a job that was never the one
actually writing prod data.

## The two dev/prod axes (the subtle part — check BOTH)

A job is a real prod pipeline only if **both** are prod; they routinely mismatch
during cutovers:

1. **Deployment target** — where it runs & as whom. DAB `targets: {dev, prod}`:
   `dev` → personal interactive cluster under your user; `prod` → ephemeral Job
   Compute under a policy, explicit `root_path` + `run_as`.
2. **Data-plane mode** — which data it touches. A runtime arg (`--mode
   {local|dev|prod}` or `STAGE`) selecting DEV vs PROD DB/blob via `ocha-stratus`.

"Is this job producing prod data?" = (prod target) AND (mode=prod). The registry
records both columns for exactly this reason.

## Conventions

- **Secrets**: everything comes from the Databricks secret scope `dsci`
  (`{{secrets/dsci/<NAME>}}` → env vars that stratus reads) via the compute
  policies. **Never hard-code credentials.** The job policies inject the `dsci`
  DB and blob set plus the CDS, ECMWF, IMERG and AWS keys; anything else (the
  FloodScan GitHub token, the Listmonk keys) is not in the policy and comes in
  through `run_task.py --secret NAME`.
- **Compute policies**: jobs use **Job Compute (single node)**
  (`0017962FF5D1E3B9`); Job Compute is mid-migration, so add no new jobs to it.
  Rule and definitions: KB `infrastructure/databricks.md` → Compute policies.
  Policies are changed in Databricks; the KB only describes them.
- **DAB**: one bundle (`databricks.yml`) can define several independent jobs; jobs
  pull code via GitHub `git_source` (branch, default `main`) — the drift anchor is
  (branch + bundle file), not a SHA.
  `databricks bundle validate|deploy|run {job} -t {dev|prod} -p DEFAULT`.
- **Not every repo has a bundle** — some jobs are configured directly in the
  workspace UI (e.g. the raster pipelines); there the **workspace is the source of
  truth**, re-read it via the CLI (profile `DEFAULT`; token expires —
  `databricks auth login --host https://adb-6009046713167663.3.azuredatabricks.net --profile DEFAULT`).
- **Every job carries the standard tag block** in `databricks.yml` (in the UI only
  for the bundle-less raster jobs — a deploy resets UI edits on bundle jobs):
  `databricks: job`, `type` from the KB pipeline-page vocabulary (`dataset-ingest |
  monitoring | exposure | alert | publish | annotation | schema-owner`), `hazard`
  (framework vocabulary; omit it for hazard-agnostic jobs, don't write `none`),
  `kb` (pipeline page stem), `output_schema` as `schema.table`, `output_blob` as
  `container/prefix`, plus a one-line `description` of at most 15 words linking the
  external source. Untagged jobs are invisible to the status dashboard. Table +
  example: KB `infrastructure/databricks.md` → "Job tags".
- **Scheduled jobs never run on Personal Compute or an interactive cluster** — it
  breaks when the owner's cluster goes away and bills all-purpose rates. Dev-target
  runs may use your personal cluster; keep their schedules paused. Prod jobs target
  the Job Compute (single node) policy.
- **GHA cron pipelines exist too** (country monitoring, cholera scrapers, site
  deploys…) — same registry, same health rules; a workflow on a repo's default
  branch is the deployed thing.
- **GitHub Actions cannot reach the team Postgres servers** (private-endpoint only
  since 2026-09-30). Any job that reads or writes the database runs on Databricks; a
  workflow that needs database data reads what a Databricks job wrote to blob
  (examples: aa-tracking snapshot, the mirrors' site data, hdx-floodscan
  prepare → publish). Blob itself still works from GitHub Actions. KB
  `infrastructure/database.md` → Network access.
- **Pin `sqlalchemy>=2.0.42` when pandas is not pinned.** pandas 3.1 rejects older
  SQLAlchemy and `pd.read_sql(q, engine)` fails with `'Engine' object has no
  attribute 'cursor'` (MDG and Ethiopia jobs, December 2026). A `403 ... change the
  owner of a job` at the end of `bundle deploy` means you are not the job owner: the
  settings were applied, only the permissions step failed. KB
  `infrastructure/databricks.md` → Job tags gotchas (4) and (5).
- **Git**: changes land on `main` via PR (KB `infrastructure/conventions.md`);
  scheduled mechanical regeneration jobs are the exception.

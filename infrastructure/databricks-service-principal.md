---
content_type: infrastructure
last_reviewed: "2026-10-19"   # bump when a human verifies the page is still accurate
---

# Proposal: Databricks permissions and the production service principal

> **Status: proposal for team review. First written 2026-10-19, revised 2026-12-22. Nothing on this page has been set up.** Discuss it on [#790](https://github.com/OCHA-DAP/ds-knowledge-base/pull/790). If the team agrees, this page becomes the how-to, and the `prod` target in [databricks-bundle-template.md](databricks-bundle-template.md) changes to match.

Platform background: [databricks.md](databricks.md). Job counts below were read from the workspace on 2026-12-22.

## Summary

- **Pipeline owners** write, test and merge their own pipelines.
- **The data engineer** approves each release to production and is the team's only workspace admin.
- **One service principal**, `dsci-pipelines`, deploys, owns and runs every production job.

## The problem

**Production jobs depend on personal accounts.** All 34 active scheduled jobs run as a person. If an account is disabled, or loses a permission its jobs need, those jobs stop. [Databricks recommends](https://learn.microsoft.com/en-us/azure/databricks/jobs/privileges) a service principal for this reason.

**Ownership moves with every deploy.** A bundle deploy makes the deployer the job owner. When someone else deploys, the last step fails with a 403 ([databricks.md → Job tags](databricks.md#job-tags--required-on-every-scheduled-job), gotcha 5).

**Deployment state is in personal folders.** Every prod target sets `root_path: /Workspace/Users/<person>/.bundle/...`. If that folder is lost, the next deploy creates a second copy of each job, and both copies run.

## Who can do what

| Action | Pipeline owner | Data engineer | Service principal |
|---|---|---|---|
| Write the pipeline and its `databricks.yml` | Yes | For their own pipelines | No |
| Run a dev copy (`-t dev`) | Yes, as themselves | Yes, as themselves | No |
| Merge to `main` | Yes | Yes | No |
| Approve a production release | No | **Yes**, or the backup approver | No |
| Deploy to production | No | By hand in an emergency only | After approval |
| Start or cancel a production run, read its logs (the pilot checks the logs) | Yes | Yes | Yes |
| Edit, pause or delete a production job | Through a release | Through a release, or directly in an emergency | When it deploys |
| Write production data | Through a released job | Through a released job | Yes |
| Change secrets, compute policies and groups | No | Yes | No |

**The `dsci` group gets `CAN_MANAGE_RUN` on production jobs, not `CAN_MANAGE`.** A person with `CAN_MANAGE` can edit the job's tasks, and the edited job keeps running as its `run_as` identity ([docs](https://learn.microsoft.com/en-us/azure/databricks/jobs/privileges)). With a service principal as `run_as`, `CAN_MANAGE` would let anyone in the group run any code as the service principal. The October version of this page proposed `CAN_MANAGE`.

`CAN_MANAGE_RUN` also lets a person change parameters for one run. If a parameter sets the database or the email recipients, the code should refuse unexpected values.

**Data engineer permissions:** workspace admin; Service Principal Manager on `dsci-pipelines`; `MANAGE` on the secret scopes; admin on the GitHub pipeline repos. Their own account does not run or own production jobs. An emergency deploy signs in with the service principal's credential, because a deploy from a personal account would make that person the job owner.

**Pipeline owners** have the Maintain role on their GitHub repos, which cannot change the approval settings.

**Backup approver:** one more named person who can approve releases in GitHub. They do not need Databricks admin rights.

## Releasing to production

1. The owner merges to `main`. Production does not change.
2. The owner starts the release workflow in GitHub Actions.
3. The data engineer or the backup approves. The workflow links the comparison between the last released commit and the new one.
4. The workflow deploys as `dsci-pipelines`, with each job fixed to the approved commit (`git_commit` instead of `git_branch`).

The approval checks that a dev run of the same code succeeded, that someone other than the author reviewed the trigger logic, which database and tables the job writes, who receives its emails, its schedule, machine size and timeout, and that failure alerts reach the owner.

To go back, revert on `main` and release again. One-off production work, such as a backfill, is an unscheduled job in the bundle: it is released the same way, and the owner then starts it.

### Bundle `prod` target

```yaml
variables:
  policy_id:
    description: Compute policy, set per target.
  git_branch:
    description: Branch a dev copy runs. Override it to test a branch before merging.
    default: main
  git_commit:
    description: Commit to release. Set by the release workflow.

resources:
  jobs:
    <job_key>:
      permissions:
        - group_name: dsci
          level: CAN_MANAGE_RUN
        # A deploy sets the full access list. Repeat any existing grant to
        # another service principal here, or the deploy removes it.
      job_clusters:
        - job_cluster_key: main
          new_cluster:
            policy_id: ${var.policy_id}
      # ... the rest of the job, without git_source

targets:
  dev:
    mode: development
    default: true
    workspace:
      profile: DEFAULT
    variables:
      policy_id: "0017962FF5D1E3B9"   # Job Compute (single node)
      git_commit: unused
    resources:
      jobs:
        <job_key>:
          git_source:
            git_provider: gitHub
            git_url: https://github.com/OCHA-DAP/<repo>.git
            git_branch: ${var.git_branch}

  prod:
    mode: production
    workspace:
      # host, not profile: CI has no ~/.databrickscfg.
      host: https://adb-6009046713167663.3.azuredatabricks.net
      root_path: /Workspace/Users/<dsci-pipelines application id>/.bundle/${bundle.name}/${bundle.target}
    run_as:
      service_principal_name: <dsci-pipelines application id>
    variables:
      policy_id: "<production policy id>"
    resources:
      jobs:
        <job_key>:
          git_source:
            git_provider: gitHub
            git_url: https://github.com/OCHA-DAP/<repo>.git
            git_commit: ${var.git_commit}
```

A production deploy that names no commit stops with an error, and dev copies need no commit. Both were checked with `bundle validate` only (CLI 1.18.0), on a minimal test bundle.

`root_path` is the service principal's own folder. The October version used `/Workspace/Shared`, which every workspace user can change by default.

### Release workflow (`.github/workflows/release-production.yml`)

```yaml
name: Release to production
on: workflow_dispatch
permissions:
  contents: read
  deployments: read
concurrency:
  group: release-production
jobs:
  prepare:                       # no credentials; runs before the approval
    runs-on: ubuntu-latest
    steps:
      - name: Link the comparison with the last released commit
        env:
          GH_TOKEN: ${{ github.token }}
        run: |
          LAST=""
          while read -r ID COMMIT; do
            STATE=$(gh api "repos/$GITHUB_REPOSITORY/deployments/$ID/statuses" --jq '.[0].state')
            if [ "$STATE" = success ]; then LAST=$COMMIT; break; fi
          done < <(gh api "repos/$GITHUB_REPOSITORY/deployments?environment=production&per_page=30" --jq '.[] | "\(.id) \(.sha)"')
          if [ -n "$LAST" ]; then
            echo "Changes: $GITHUB_SERVER_URL/$GITHUB_REPOSITORY/compare/$LAST...$GITHUB_SHA" >> "$GITHUB_STEP_SUMMARY"
          else
            echo "First release of $GITHUB_SHA" >> "$GITHUB_STEP_SUMMARY"
          fi
  deploy:
    needs: prepare
    runs-on: ubuntu-latest
    environment: production      # waits here for the approval
    env:
      BUNDLE_VAR_git_commit: ${{ github.sha }}
      DATABRICKS_HOST: https://adb-6009046713167663.3.azuredatabricks.net
      DATABRICKS_CLIENT_ID: ${{ vars.DATABRICKS_CLIENT_ID }}
      DATABRICKS_CLIENT_SECRET: ${{ secrets.DATABRICKS_CLIENT_SECRET }}
    steps:
      - uses: actions/checkout@v4
      - uses: databricks/setup-cli@v1.18.0
      - run: databricks bundle validate -t prod
      - run: databricks bundle plan -t prod
      - run: databricks bundle deploy -t prod
```

This workflow has not been run. The pilot tests it. It always releases the commit it was started on, so the approved comparison also covers changes to the workflow file. A request that is waiting for approval probably blocks later ones, so reject requests that are no longer needed. The pilot also checks whether someone with write access can add a false deployment record through the GitHub API. If so, the approver compares with the job's current commit in Databricks.

**GitHub `production` environment, in each pipeline repo:** required reviewers are the data engineer and the backup, "prevent self-review" is on, "allow administrators to bypass" is off, and deployment branches are limited to `main`. It holds the variable `DATABRICKS_CLIENT_ID` and the secret `DATABRICKS_CLIENT_SECRET`.

**Why an environment secret and not an organization secret.** [Anyone with write access to a repo has read access to its secrets](https://docs.github.com/en/actions/reference/security/secure-use), so an organization secret would let a workflow on any branch deploy without approval. An environment secret is given to a job only after the approval.

## Service principal and secrets

- **`dsci-pipelines` is a Databricks-managed service principal.** The workspace has no Unity Catalog metastore, so a workspace admin can create it. No Entra ID app registration is needed. It is not a workspace admin.
- **Production write credentials have their own secret scope, `dsci-prod`**, which only the service principal and the data engineer can read. Databricks sets access per scope, not per secret. The shared `dsci` scope is read-only for everyone except the data engineer.
- **A new compute policy for production**, a copy of Job Compute (single node) that reads from `dsci-prod`, usable by the service principal only. Job Compute (single node) is the policy for dev runs, open to the `dsci` group.
- **Narrow service principals stay as they are.** `fji-fms-relay` and `ds-aa-tracking-publish` are used only to start specific jobs. Keep their grants when moving those jobs.

## Setting it up

| Step | Who |
|---|---|
| Create the service principal: `databricks service-principals create --display-name dsci-pipelines` | data engineer |
| Create the `dsci-prod` scope and the production policy, and give the service principal access to both. During the move it can also use Job Compute (single node). | data engineer |
| Create its OAuth secret (`databricks service-principal-secrets-proxy create <id>`), store it with the client ID in each repo's `production` environment, and record the expiry date | data engineer, with admin on the repo |
| Decide the Git credential for private repos (`ds-aa-moz-cyclones-monitoring`, `ds-cerf-food-security`). Jobs clone their code as `run_as`. A personal token would bring back the dependency on one person. | to decide |
| Find out who made the existing `databricks-service-principal` before reusing or deleting it | data engineer |

## Moving a bundle

1. **PR in the repo:** the targets, policy variable and permissions above, and the release workflow.
2. **Make the service principal the owner of each existing job.** Only a workspace admin can change a job owner.
3. **Bind the existing jobs before the first deploy.** A new `root_path` starts with an empty deployment state, and without a bind the first deploy **creates a second copy of every job**. The data engineer signs in as the service principal and runs, for each job, `databricks bundle deployment bind <resource_key> <job_id> -t prod --var git_commit=<commit>`. Then `databricks bundle plan -t prod --var git_commit=<commit>` must show updates only, no creates.
4. **Release and approve.** Start one run and check that the cluster starts, the approved commit is cloned, secrets resolve and the output lands.
5. **Delete the old bundle folder** in the previous deployer's workspace folder, so nobody deploys from it.

**Pilot: `ds-population-mirror`.** A public repo with one job that writes the dev database, so a test run is harmless. Also check there that a person with `CAN_MANAGE_RUN` can read the full run log and cannot edit the job. Then repeat with one job that writes production data before moving the rest. Personal workspace admin rights are removed last, after every job has moved.

## Jobs that need extra care

- **Unscheduled jobs in production bundles**, such as the Fiji, Vanuatu and Cuba forecast monitors, move with their bundle.
- **Pipeline Status Refresh** (`ds-pipelines-status`) and the token behind [pipeline-registry.md](pipeline-registry.md) list every job through the API and see only the jobs their identity can view. Move them when the service principal owns all production jobs, and before the token owner's admin rights are removed: a person's tokens [stop working](https://learn.microsoft.com/en-us/azure/databricks/security/auth/api-access-permissions) when they lose the right to use tokens.
- **ds-storms-pipeline starts other jobs** (Cuba Hurricane Forecast Monitor, HTI Hurricane Monitoring) through `databricks/trigger_job.py`. The service principal needs `CAN_MANAGE_RUN` on them until it owns them.
- **Jobs that run from a feature branch** have to be merged first, because releases come from `main` only.
- **Raster jobs without a bundle** (`ds-raster-pipelines`: Run ERA5, IMERG, SEAS5, FloodScan, and the Raster Stats jobs they start). Bring them into a bundle, or they stay outside the approval step.

## Decisions for the team

1. **Approval step.** Recommended: approve each release, as above. Alternatives: the data engineer approves pull requests that touch pipeline files (CODEOWNERS), which adds no step but needs a complete file list in every repo; or approves every pull request to `main`, which also holds up analysis and website changes.
2. **Backup approver.** One named person. Without one, nothing can be released while the data engineer is away, and nobody can approve the data engineer's own pipelines.
3. **Who keeps workspace admin rights.** Recommended: the data engineer, plus the TSS administrators.
4. **One service principal for all production jobs**, or one per repo. Recommended: one. All production jobs need the same credentials, so separate identities would not limit much.
5. **Git credential for private repos.**

## Alternatives considered

- **Keep personal accounts, but one person always deploys.** Stops ownership moving, but all production jobs still depend on that person's account.
- **Deploy on every merge to `main`** (the October version of this page). Fewer steps, but the only control is the pull request review.
- **An Entra ID–managed service principal.** Needs an app registration in the UN tenant through OICT. Not needed for anything on this page.
- **GitHub OIDC federation instead of an OAuth secret.** No stored secret, but the federation policy has to be created by a Databricks account admin. A possible later improvement.

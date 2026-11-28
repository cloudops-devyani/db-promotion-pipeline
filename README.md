# Database Promotion Pipeline

Automated, safe delivery of **database schema changes** from **dev → staging → production** using
**GitHub Actions** and **Flyway** (PostgreSQL).

A developer adds one SQL file in a pull request. The pipeline proves it is safe, applies it to each
environment in order, pauses for human approval before production, and can undo it afterwards.

**Live showcase:** https://cloudops-devyani.github.io/db-promotion-pipeline/ (interactive walkthrough plus live GitHub Actions status; source in [site/](site/index.html)).

## How it works

```mermaid
flowchart LR
    PR[Pull request<br/>new migration file] --> CI

    subgraph CI [CI - runs on a throwaway Postgres]
      G1[Gate 1<br/>Migration guard] --> G2[Gate 2<br/>Fresh install + tests] --> G3[Gate 3<br/>Upgrade path]
    end

    CI -->|merge to main| V[Verify again]
    V --> DEV[Deploy: dev] --> STG[Deploy: staging] --> APP{{Manual approval}} --> PROD[Deploy: production<br/>with schema backup]

    N[Nightly] --> DRIFT[Drift check<br/>all environments]
    M[Manual] --> RB[Rollback latest<br/>migration]
```

## What each part does

| Piece | File | Purpose |
|---|---|---|
| Migrations | `db/migrations/V*__*.sql` | Versioned, append-only schema changes (the single source of truth) |
| Migration guard | `scripts/migration_guard.py` | Blocks bad naming, edited history, destructive SQL (`DROP TABLE`, `TRUNCATE`, `DELETE` without `WHERE`) |
| Behaviour tests | `db/tests/` | Prove constraints and defaults work on a freshly built database |
| CI workflow | `.github/workflows/ci.yml` | Runs the three gates on every pull request |
| Deploy workflow | `.github/workflows/deploy.yml` | Promotes dev → staging → production with an approval gate |
| Promote action | `.github/actions/promote/` | Backup, migrate, validate and smoke-check one environment |
| Rollback workflow | `.github/workflows/rollback.yml` | Undoes the latest migration using `db/rollback/U*.sql` |
| Drift check | `.github/workflows/drift-check.yml` | Nightly: detects history edits and manual schema changes |

### The three CI gates
1. **Guard:** naming (`V<n>__snake_case.sql`, no gaps), immutability (existing migrations are never edited, renamed or deleted),
   destructive statements (blocked unless the file has `-- guard:allow-destructive <reason>`).
2. **Fresh install:** builds the whole schema from zero on a real PostgreSQL and runs behaviour tests.
3. **Upgrade path:** applies the migrations from the base branch first, then the new ones, the way a real environment upgrades.

### Safety features
- **Approval gate** before production (GitHub Environment with required reviewers).
- **Schema backup** (`pg_dump --schema-only`) saved as a run artifact before production changes and before any rollback.
- **Read-only smoke check** after each deploy (no failed migrations, core tables present).
- **`flyway clean` is disabled**, so the pipeline can never wipe a database.
- **One deployment at a time** (`concurrency` group), never cancelled mid-migration.
- **Least privilege:** workflows have `contents: read` only; credentials live in per-environment secrets.

## Setup (about 20 minutes, free)

You need a GitHub repository and one PostgreSQL server with three databases. [Neon](https://neon.tech) has a free tier.

1. **Create three databases** on the same server named, for example, `shop_dev`, `shop_staging`, `shop_prod`.
   Use the **direct** connection host (not the pooled one).
2. **Push this folder** to a new GitHub repository.
3. **Create three environments:** *Settings → Environments* → `dev`, `staging`, `production`.
4. In **`production`**, enable **Required reviewers** and add yourself.
5. In **each** environment add four secrets (the values differ per environment):

   | Secret | Example |
   |---|---|
   | `DB_HOST` | `ep-example-123.eu-central-1.aws.neon.tech` |
   | `DB_NAME` | `shop_dev` / `shop_staging` / `shop_prod` |
   | `DB_USER` | `app_owner` |
   | `DB_PASSWORD` | *(your password)* |

6. **Protect `main`:** *Settings → Branches → Add rule* → require a pull request and the status check **Verify migrations**.
7. Edit `.github/CODEOWNERS` and put your GitHub username in.

If an environment has no `DB_HOST` secret the pipeline uses a **temporary demo PostgreSQL** started on the runner: it is first
brought to the previous version, then the new migration is promoted through it. The whole flow (including the production approval
gate) therefore works the moment you push, with no external accounts. Add the secrets to target real, persistent databases.
`scripts/setup_environments.py` automates Neon + GitHub environment setup.

## Demo script (what to record for your portfolio)

1. **Good change:** open a PR that adds `V5__add_order_notes.sql` (`ALTER TABLE orders ADD COLUMN notes TEXT;`)
   and its `U5` rollback. Show the three gates going green.
2. **Bad change:** open a PR using `examples/V5__drop_orders_BAD_EXAMPLE.sql.txt` as `V5__drop_orders.sql`.
   Show the guard blocking it with a clear message.
3. **Promotion:** merge the good PR. Show dev and staging deploying, the workflow **waiting for approval**, then approve and watch production deploy.
   Open the run summary to show the before/after version table.
4. **Rollback:** run *Rollback database change* for production, version 5. Show the backup artifact and the new version.
5. **Drift:** add a column by hand in staging, run *Drift check*, and show it failing with a diff.

## Try it locally first (needs Docker Desktop)

```powershell
docker compose -f docker-compose.local.yml up -d
.\scripts\promote-local.ps1 -Env dev                  # dev is at V4
.\scripts\promote-local.ps1 -Env staging -Target 3    # staging is one version behind
.\scripts\promote-local.ps1 -Env status               # compare versions across environments
.\scripts\promote-local.ps1 -Env all                  # promote everything to V4
```

Run the guard and its tests without Docker:

```powershell
pip install pytest
python -m pytest -q tests
python scripts/migration_guard.py
```

## Adding a migration (the daily workflow)

1. Create `db/migrations/V5__short_description.sql` (next number, lowercase, underscores).
2. Create `db/rollback/U5__short_description.sql` that undoes it.
3. Open a PR. Fix anything the gates report. Never edit an existing `V*` file.

## Design decisions and limits

- **Why Flyway?** Simple, widely used, plain SQL files. The free edition has no built-in undo, so rollback is implemented here
  as explicit scripts plus a history-row removal, executed in one transaction.
- **Rollback is for the latest migration only.** Older changes are fixed forward with a new migration. This matches common practice,
  because undoing an old change can destroy data written since.
- **Rolling back a `DROP`-style undo loses data** (for example removing a column drops its values). The pre-rollback backup stores schema, not data.
  For data safety use your database provider's point-in-time restore.
- **Drift check** compares columns, indexes and constraints in the `public` schema. It does not compare functions, views or permissions.
- **Not covered:** zero-downtime patterns for very large tables (online index builds, batched backfills). Those need extra review beyond what a pipeline can check.

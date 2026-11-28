## What database change is this?

## Checklist
- [ ] New migration file only (no edits to existing `V*__*.sql`)
- [ ] Rollback script added in `db/rollback/U<version>__*.sql`
- [ ] Safe for a live database (no long table locks; defaults/backfills considered)
- [ ] If destructive: `-- guard:allow-destructive <reason>` added and reason explained here

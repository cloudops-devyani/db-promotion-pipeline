-- Undo for V4. Run only through the "Rollback database change" workflow.
ALTER TABLE customers DROP COLUMN loyalty_tier;

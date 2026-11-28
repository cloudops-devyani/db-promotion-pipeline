-- Undo for V3. Run only through the "Rollback database change" workflow.
DROP INDEX idx_orders_customer_id;
ALTER TABLE orders DROP COLUMN status;

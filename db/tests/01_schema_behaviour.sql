-- Behaviour tests for the fully migrated schema.
-- Run only against a throwaway database (CI). Everything is rolled back at the end.
\set ON_ERROR_STOP on
BEGIN;

-- 1. Structure exists
DO $$
BEGIN
    IF to_regclass('public.customers') IS NULL THEN RAISE EXCEPTION 'FAIL: customers table missing'; END IF;
    IF to_regclass('public.orders') IS NULL THEN RAISE EXCEPTION 'FAIL: orders table missing'; END IF;
    IF to_regclass('public.idx_orders_customer_id') IS NULL THEN RAISE EXCEPTION 'FAIL: index idx_orders_customer_id missing'; END IF;
END $$;

-- 2. Defaults introduced by V3 and V4
DO $$
DECLARE
    cid BIGINT;
    oid BIGINT;
    tier TEXT;
    st TEXT;
BEGIN
    INSERT INTO customers (email, full_name) VALUES ('a@example.com', 'Asha Rao') RETURNING id INTO cid;
    SELECT loyalty_tier INTO tier FROM customers WHERE id = cid;
    IF tier <> 'standard' THEN RAISE EXCEPTION 'FAIL: loyalty_tier default is %, expected standard', tier; END IF;

    INSERT INTO orders (customer_id, total_cents) VALUES (cid, 1999) RETURNING id INTO oid;
    SELECT status INTO st FROM orders WHERE id = oid;
    IF st <> 'pending' THEN RAISE EXCEPTION 'FAIL: order status default is %, expected pending', st; END IF;
END $$;

-- 3. Constraints reject bad data (each block must raise, otherwise the test fails)
DO $$
BEGIN
    BEGIN
        INSERT INTO customers (email, full_name) VALUES ('a@example.com', 'Duplicate');
        RAISE EXCEPTION 'FAIL: duplicate email was accepted';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;

    BEGIN
        INSERT INTO orders (customer_id, total_cents) VALUES (-1, 100);
        RAISE EXCEPTION 'FAIL: order with unknown customer was accepted';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;

    BEGIN
        INSERT INTO orders (customer_id, total_cents)
            SELECT id, -5 FROM customers WHERE email = 'a@example.com';
        RAISE EXCEPTION 'FAIL: negative order total was accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;

    BEGIN
        UPDATE orders SET status = 'teleported';
        RAISE EXCEPTION 'FAIL: invalid order status was accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
END $$;

ROLLBACK;
\echo 'All schema behaviour tests passed'

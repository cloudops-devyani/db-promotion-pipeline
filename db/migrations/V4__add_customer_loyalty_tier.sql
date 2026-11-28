ALTER TABLE customers
    ADD COLUMN loyalty_tier TEXT NOT NULL DEFAULT 'standard'
    CHECK (loyalty_tier IN ('standard', 'silver', 'gold'));

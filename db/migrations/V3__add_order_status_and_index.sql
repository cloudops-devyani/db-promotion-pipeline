ALTER TABLE orders
    ADD COLUMN status TEXT NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending', 'paid', 'shipped', 'cancelled'));

CREATE INDEX idx_orders_customer_id ON orders (customer_id);

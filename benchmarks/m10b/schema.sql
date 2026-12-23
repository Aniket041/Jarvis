PRAGMA foreign_keys = ON;

CREATE TABLE tenants (
    tenant INTEGER PRIMARY KEY
) STRICT;

CREATE TABLE customers (
    tenant INTEGER REFERENCES tenants,
    customer INTEGER,
    PRIMARY KEY (tenant, customer)
) STRICT;

CREATE TABLE orders (
    tenant INTEGER,
    order_id INTEGER,
    customer INTEGER NOT NULL,
    PRIMARY KEY (tenant, order_id),
    FOREIGN KEY (tenant, customer) REFERENCES customers
) STRICT;

CREATE INDEX customer_orders ON orders(tenant, customer);

CREATE TABLE items (
    tenant INTEGER,
    order_id INTEGER,
    line INTEGER CHECK (line > 0),
    quantity INTEGER NOT NULL CHECK (quantity BETWEEN 1 AND 10000),
    unit_cents INTEGER NOT NULL CHECK (unit_cents BETWEEN 1 AND 100000000),
    PRIMARY KEY (tenant, order_id, line),
    FOREIGN KEY (tenant, order_id) REFERENCES orders
) STRICT;

CREATE TABLE payments (
    tenant INTEGER,
    request_id TEXT CHECK (length(trim(request_id)) > 0),
    order_id INTEGER NOT NULL,
    cents INTEGER NOT NULL CHECK (cents > 0),
    PRIMARY KEY (tenant, request_id),
    FOREIGN KEY (tenant, order_id) REFERENCES orders
) STRICT;

CREATE INDEX order_payments ON payments(tenant, order_id);

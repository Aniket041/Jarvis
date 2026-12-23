SELECT o.order_id,
       COALESCE((SELECT SUM(i.quantity * i.unit_cents) FROM items i
                 WHERE i.tenant = o.tenant AND i.order_id = o.order_id), 0)
       - COALESCE((SELECT SUM(p.cents) FROM payments p
                   WHERE p.tenant = o.tenant AND p.order_id = o.order_id), 0)
       AS due_cents
FROM orders o WHERE o.tenant = ? ORDER BY o.order_id;

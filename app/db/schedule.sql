-- Tomorrow's schedule by technician
SELECT t.name AS technician,
       b.slot,
       c.name AS customer,
       v.appliance,
       v.landmark,
       b.status,
       b.reason
FROM bookings b
JOIN technicians t ON t.id = b.technician_id
JOIN visits v      ON v.id = b.visit_id
JOIN customers c   ON c.id = v.customer_id
WHERE b.visit_date = CURRENT_DATE + 1
  AND b.status <> 'released'
ORDER BY t.name, b.slot;

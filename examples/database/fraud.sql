-- Made-up data for the Fraud Analytics team.
CREATE TABLE fraud.alerts (id integer PRIMARY KEY, amount numeric(12, 2), region text, opened date);
COMMENT ON COLUMN fraud.alerts.amount IS 'Amount in dollars';
INSERT INTO fraud.alerts VALUES
    (1, 120.50, 'EAST', '2026-01-05'),
    (2, 980.00, 'WEST', '2026-01-09'),
    (3, 43.25, 'EAST', '2026-02-01'),
    (4, 1500.00, 'WEST', NULL);

CREATE TABLE fraud.regions (region text PRIMARY KEY, manager text);
INSERT INTO fraud.regions VALUES ('EAST', 'Lee'), ('WEST', 'Kim');

-- Made-up data for the Credit Risk team.
CREATE TABLE credit.accounts (account integer PRIMARY KEY, balance numeric(12, 2), grade text, opened date);
COMMENT ON COLUMN credit.accounts.balance IS 'Balance in dollars';
INSERT INTO credit.accounts VALUES
    (101, 2500.00, 'A', '2024-03-01'),
    (102, 910.75, 'C', '2025-07-15'),
    (103, 12000.00, 'A', '2023-11-30');

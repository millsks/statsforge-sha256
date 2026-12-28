/* Make the made-up data that the other programs use. Run this first. */
/* Every value comes from a formula, so each run gives the same data. */

data work.customers;
  length region $5 segment $8;
  format opened date9.;
  do customer_id = 1001 to 1040;
    select (mod(customer_id, 4));
      when (0) region = 'EAST';
      when (1) region = 'WEST';
      when (2) region = 'NORTH';
      otherwise region = 'SOUTH';
    end;
    if mod(customer_id, 3) = 0 then segment = 'BUSINESS';
    else segment = 'PERSONAL';
    opened = mdy(1 + mod(customer_id, 12), 1 + mod(customer_id * 7, 28), 2015 + mod(customer_id, 10));
    score = 500 + mod(customer_id * 53, 350);
    if mod(customer_id, 11) = 0 then score = .A;       /* refused */
    else if mod(customer_id, 13) = 0 then score = .;   /* unknown */
    output;
  end;
  label customer_id = 'Customer number'
        region      = 'Region'
        segment     = 'Customer type'
        opened      = 'Date opened'
        score       = 'Credit score';
run;

data work.transactions;
  length type $1;
  format posted date9. amount dollar12.2;
  do customer_id = 1001 to 1040;
    do month = 1 to 12;
      posted = mdy(month, 1 + mod(customer_id * month, 28), 2026);
      amount = round(50 + mod(customer_id * 37 + month * 113, 900) + mod(customer_id * month, 100) / 100, 0.01);
      if mod(customer_id + month, 5) = 0 then type = 'P';
      else type = 'D';
      if mod(customer_id * month, 97) = 0 then amount = .;
      flagged = (amount > 850);
      output;
    end;
  end;
  drop month;
  label customer_id = 'Customer number'
        posted      = 'Date posted'
        amount      = 'Amount'
        type        = 'Deposit (D) or payment (P)'
        flagged     = 'Flagged for review';
run;

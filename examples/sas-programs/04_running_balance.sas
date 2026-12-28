/* Follow each customer's balance through the year. */
/* These DATA step habits are easy to get wrong in Python. */

proc sort data=work.customers out=work.customers_sorted;
  by customer_id;
run;

proc sort data=work.transactions out=work.transactions_sorted;
  by customer_id posted;
run;

data work.balances(drop=i previous)
     work.year_end(keep=customer_id region balance largest months_open quarter1-quarter4);
  merge work.customers_sorted(in=in_customers)
        work.transactions_sorted(in=in_transactions);
  by customer_id;
  if in_customers and in_transactions;

  array quarter{4} quarter1-quarter4;
  retain balance largest quarter1-quarter4;

  /* LAG has to run on every row, not only when it's needed. */
  previous = lag(amount);

  if first.customer_id then do;
    balance = 0;
    largest = .;
    previous = .;
    do i = 1 to 4;
      quarter{i} = 0;
    end;
  end;

  /* A sum statement skips missing amounts. A plus sign would not. */
  if type = 'D' then balance + amount;
  else balance + (-amount);

  largest = max(largest, amount);
  quarter{qtr(posted)} = sum(quarter{qtr(posted)}, amount);
  change = amount - previous;
  months_open = intck('month', opened, posted);
  next_review = intnx('month', posted, 3, 'end');
  format next_review date9. balance largest change dollar12.2;

  output work.balances;
  if last.customer_id then output work.year_end;
run;

/* Missing values sort first and count as less than any number. */
data work.score_groups;
  set work.customers;
  length score_group $8;
  if score = .A then score_group = 'Refused';
  else if missing(score) then score_group = 'Unknown';
  else if score < 600 then score_group = 'Low';
  else if score < 720 then score_group = 'Medium';
  else score_group = 'High';
run;

title 'Year-end balances';

proc print data=work.year_end(obs=10) noobs;
run;

title;

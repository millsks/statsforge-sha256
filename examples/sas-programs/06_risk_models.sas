/* Fit two standard models and check the first one's leftovers. */

proc sql;
  create table work.model_data as
  select c.customer_id,
         c.segment,
         c.score,
         (mdy(12, 31, 2026) - c.opened) / 365.25 as years_open,
         mean(t.amount) as average_amount,
         max(t.flagged) as ever_flagged
  from work.customers as c, work.transactions as t
  where c.customer_id = t.customer_id
  group by c.customer_id, c.segment, c.score, c.opened;
quit;

ods graphics on;

title 'What explains the average amount?';

/* Rows with a missing score are left out without an error. */
proc reg data=work.model_data plots(only)=diagnostics;
  model average_amount = score years_open / vif;
  output out=work.fitted predicted=predicted residual=leftover;
run;
quit;

/* PCTLDEF=5 is the default. Python tools often use another method. */
proc univariate data=work.fitted normal pctldef=5;
  var leftover;
  histogram leftover / normal;
run;

title 'Which customers are likely to be flagged?';

proc logistic data=work.model_data;
  class segment (ref='PERSONAL') / param=ref;
  model ever_flagged(event='1') = score average_amount segment;
run;

ods graphics off;
title;

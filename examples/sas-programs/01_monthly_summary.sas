/* Total and average transactions for each month. */

title 'Transactions by month, 2026';

proc means data=work.transactions n nmiss sum mean min max maxdec=2;
  class posted;
  format posted monyy7.;
  var amount;
run;

proc sort data=work.transactions out=work.largest;
  by descending amount customer_id;
run;

title 'Ten largest transactions';

proc print data=work.largest(obs=10) label noobs;
  var customer_id posted amount type;
run;

title;

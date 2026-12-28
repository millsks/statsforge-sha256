/* A nightly job that depends on systems outside SAS. */
/* Don't run it. The server, share, address and password are all made up. */

options symbolgen mlogic;

%include '/shared/example/macros/setup.sas';

libname wh oracle user=report_user password='EXAMPLE-NOT-REAL' path='EXAMPLEDB' schema=sales;
libname archive '/shared/example/archive' access=readonly;
filename feed pipe 'gunzip -c /shared/example/incoming/transactions.csv.gz';

data work.feed;
  infile feed dsd dlm=',' firstobs=2 truncover;
  input customer_id
        posted :yymmdd10.
        amount :comma12.
        type   :$1.;
  format posted date9.;
run;

/* This SQL is written for Oracle, not SAS. */
proc sql;
  connect to oracle (user=report_user password='EXAMPLE-NOT-REAL' path='EXAMPLEDB');
  create table work.known as
  select * from connection to oracle
    (select customer_id, region, nvl(score, 0) as score
       from sales.customers
      where status = 'OPEN' and rownum <= 100000);
  disconnect from oracle;
quit;

/* Look up each customer in memory, and keep the rows that don't match. */
data work.matched work.rejected;
  if _n_ = 1 then do;
    if 0 then set work.known;
    declare hash customers(dataset: 'work.known');
    customers.defineKey('customer_id');
    customers.defineData('region', 'score');
    customers.defineDone();
  end;
  set work.feed;
  call missing(region, score);
  if customers.find() = 0 then output work.matched;
  else output work.rejected;
run;

proc append base=wh.transactions data=work.matched force;
run;

proc datasets library=work nolist;
  delete feed;
quit;

filename notice email to='team@example.com' subject='Nightly load finished';

data _null_;
  file notice;
  put 'Rows without a known customer: ' rejected;
  stop;
  set work.rejected nobs=rejected;   /* never runs, but gives the count */
run;

x 'mv /shared/example/incoming/transactions.csv.gz /shared/example/done/';

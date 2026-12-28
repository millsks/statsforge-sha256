/* Count customers by region and type, and test whether the two are related. */

title 'Customers by region and type';

proc freq data=work.customers order=freq;
  tables region;
  tables region * segment / chisq nocol nopercent;
run;

/* Count missing scores as a group of their own. */
proc freq data=work.customers;
  where score <= .Z;
  tables score / missing;
run;

title;

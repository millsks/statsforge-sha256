/* Make the same report for every region. */
/* The code that runs depends on the data, which makes it hard to convert. */

options mprint;

%macro row_count(data);
  %local handle rows;
  %let handle = %sysfunc(open(&data));
  %let rows = %sysfunc(attrn(&handle, nlobs));
  %let handle = %sysfunc(close(&handle));
  &rows
%mend row_count;

%macro region_report(region=, minimum=0);
  data work.report_&region;
    merge work.customers(in=wanted where=(region = "&region"))
          work.transactions(where=(amount >= &minimum));
    by customer_id;
    if wanted and not missing(amount);
  run;

  %if %row_count(work.report_&region) > 0 %then %do;
    title "Transactions of &minimum or more: &region";
    proc means data=work.report_&region n sum mean maxdec=2;
      class segment;
      var amount;
    run;
    title;
  %end;
  %else %put NOTE: Nothing to report for &region..;
%mend region_report;

%macro all_regions(minimum=0);
  %local i total;
  proc sql noprint;
    select distinct region
      into :region1 - :region99
      from work.customers;
    %let total = &sqlobs;
  quit;

  %do i = 1 %to &total;
    %region_report(region=&&region&i, minimum=&minimum)
  %end;
%mend all_regions;

%all_regions(minimum=500)

/* Write one call for each customer type, then run them. */
data _null_;
  set work.customers(keep=segment);
  by segment notsorted;
  length code $200;
  declare hash seen;
  retain started 0;
  if not started then do;
    seen = _new_ hash();
    seen.defineKey('segment');
    seen.defineDone();
    started = 1;
  end;
  if seen.check() ne 0 then do;
    seen.add();
    code = cats('proc freq data=work.customers; where segment = "', segment, '"; tables region; run;');
    call execute(code);
  end;
run;

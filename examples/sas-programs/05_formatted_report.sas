/* Make a finished report as a PDF and an Excel workbook. */

%let output_folder = %sysfunc(pathname(work));

proc format;
  value $region_name
    'EAST'  = 'Eastern'
    'WEST'  = 'Western'
    'NORTH' = 'Northern'
    'SOUTH' = 'Southern';
  value score_band
    .A        = 'Refused'
    .         = 'Unknown'
    low -< 600 = 'Below 600'
    600 -< 720 = '600 to 719'
    720 - high = '720 and above';
  picture thousands (round)
    low - high = '000,009.9K' (mult=0.01);
run;

proc sql;
  create table work.report as
  select c.region, c.segment, c.score, t.amount, t.flagged
  from work.customers as c, work.transactions as t
  where c.customer_id = t.customer_id;
quit;

ods pdf file="&output_folder/customer_report.pdf" style=journal;
ods excel file="&output_folder/customer_report.xlsx"
  options(sheet_name='By region' embedded_titles='yes');

title1 'Customer activity, 2026';
title2 'Made-up data';
footnote 'Amounts include deposits and payments.';

proc report data=work.report nowd;
  column region segment amount amount=average flagged;
  define region  / group 'Region' format=$region_name.;
  define segment / group 'Customer type';
  define amount  / analysis sum 'Total' format=dollar14.2;
  define average / analysis mean 'Average' format=dollar10.2;
  define flagged / analysis sum 'Flagged' format=comma8.;
  break after region / summarize style=[fontweight=bold];
  rbreak after / summarize style=[fontweight=bold];
run;

ods excel options(sheet_name='By credit score');

proc tabulate data=work.report missing;
  class score region;
  var amount;
  format score score_band. region $region_name.;
  table score='Credit score' all='All customers',
        region='Region' * amount=' ' * (n='Count' sum='Total' * f=thousands.);
run;

ods excel close;
ods pdf close;
title;
footnote;

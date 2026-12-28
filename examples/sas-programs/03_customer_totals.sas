/* Join customers to their transactions and rank the regions. */

proc sql;
  create table work.customer_totals as
  select c.customer_id,
         c.region,
         c.segment,
         count(t.amount) as transactions,
         sum(case when t.type = 'D' then t.amount else 0 end) as deposits format=dollar12.2,
         sum(case when t.type = 'P' then t.amount else 0 end) as payments format=dollar12.2,
         calculated deposits - calculated payments as net format=dollar12.2
  from work.customers as c
       left join work.transactions as t
       on c.customer_id = t.customer_id
  group by c.customer_id, c.region, c.segment
  having calculated transactions > 0
  order by net desc, c.customer_id;

  title 'Net amount by region';
  select region,
         count(*) as customers,
         sum(net) as net format=dollar14.2
  from work.customer_totals
  group by region
  order by net desc;
quit;

title;

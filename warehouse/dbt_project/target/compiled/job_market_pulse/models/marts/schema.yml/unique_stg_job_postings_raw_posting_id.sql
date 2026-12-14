
    
    

select
    raw_posting_id as unique_field,
    count(*) as n_records

from "job_market_pulse"."analytics"."stg_job_postings"
where raw_posting_id is not null
group by raw_posting_id
having count(*) > 1



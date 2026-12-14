
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select raw_posting_id
from "job_market_pulse"."analytics"."stg_job_postings"
where raw_posting_id is null



  
  
      
    ) dbt_internal_test
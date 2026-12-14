
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select posting_count
from "job_market_pulse"."analytics"."fct_skill_demand"
where posting_count is null



  
  
      
    ) dbt_internal_test
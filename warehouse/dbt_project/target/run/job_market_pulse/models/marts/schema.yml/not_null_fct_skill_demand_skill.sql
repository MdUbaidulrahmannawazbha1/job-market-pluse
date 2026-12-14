
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select skill
from "job_market_pulse"."analytics"."fct_skill_demand"
where skill is null



  
  
      
    ) dbt_internal_test
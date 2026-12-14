
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select posted_date
from "job_market_pulse"."analytics"."fct_skill_demand"
where posted_date is null



  
  
      
    ) dbt_internal_test
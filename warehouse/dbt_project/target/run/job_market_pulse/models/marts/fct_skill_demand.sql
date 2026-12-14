
  create view "job_market_pulse"."analytics"."fct_skill_demand__dbt_tmp"
    
    
  as (
    -- Daily demand per skill: number of distinct postings mentioning the skill.
with skills as (
    select
        s.posted_date,
        s.raw_posting_id,
        lower(trim(skill.value)) as skill
    from "job_market_pulse"."analytics"."stg_job_postings" s
    cross join lateral jsonb_array_elements_text(s.skills) as skill(value)
    where s.posted_date is not null
      and jsonb_typeof(s.skills) = 'array'
)

select
    posted_date,
    skill,
    count(distinct raw_posting_id) as posting_count
from skills
where skill <> ''
group by posted_date, skill
  );
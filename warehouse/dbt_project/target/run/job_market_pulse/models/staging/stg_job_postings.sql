
  create view "job_market_pulse"."analytics"."stg_job_postings__dbt_tmp"
    
    
  as (
    -- One row per raw posting, joined to its most recent successful extraction.
with latest_extraction as (
    select distinct on (raw_posting_id)
        raw_posting_id,
        extracted_payload
    from "job_market_pulse"."public"."postings_structured"
    where status = 'succeeded'
      and extracted_payload is not null
    order by raw_posting_id, created_at desc
),

joined as (
    select
        rp.id as raw_posting_id,
        rp.source,
        rp.raw_id,
        rp.title,
        rp.company,
        rp.location,
        -- posted_date is stored as text; only parse values that start with YYYY-MM-DD
        case
            when rp.posted_date ~ '^\d{4}-\d{2}-\d{2}'
                then left(rp.posted_date, 10)::date
        end as posted_date,
        rp.ingested_at,
        le.extracted_payload ->> 'seniority' as seniority,
        le.extracted_payload ->> 'role_category' as role_category,
        le.extracted_payload ->> 'remote_policy' as remote_policy,
        le.extracted_payload ->> 'employment_type' as employment_type,
        coalesce(le.extracted_payload -> 'skills', '[]'::jsonb) as skills
    from "job_market_pulse"."public"."raw_postings" rp
    join latest_extraction le on le.raw_posting_id = rp.id
)

select * from joined
  );
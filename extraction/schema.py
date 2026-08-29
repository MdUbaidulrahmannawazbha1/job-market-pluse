from __future__ import annotations

from pydantic import BaseModel, Field, model_validator


class SalaryRange(BaseModel):
    min_amount: float | None = None
    max_amount: float | None = None
    currency: str | None = None

    @model_validator(mode="after")
    def validate_bounds(self) -> "SalaryRange":
        if self.min_amount is not None and self.max_amount is not None and self.min_amount > self.max_amount:
            raise ValueError("salary_range.min_amount cannot be greater than salary_range.max_amount")
        return self


class ExtractedJobPosting(BaseModel):
    skills: list[str] = Field(default_factory=list)
    seniority: str | None = None
    salary_range: SalaryRange | None = None
    location: str | None = None
    tech_stack: list[str] = Field(default_factory=list)
    role_category: str | None = None

    full_description: str | None = None
    requirements: list[str] = Field(default_factory=list)
    benefits: list[str] = Field(default_factory=list)
    application_link: str | None = None
    employment_type: str | None = None
    remote_policy: str | None = None

    recruiter_name: str | None = None
    contact_email: str | None = None
    company_name: str | None = None
    company_size_hint: str | None = None


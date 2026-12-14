variable "project_name" {
  type    = string
  default = "job-market-pulse"
}

variable "aws_region" {
  type    = string
  default = "ap-south-1"
}

variable "image_tag" {
  description = "Tag of the dashboard image pushed to ECR"
  type        = string
  default     = "latest"
}

variable "database_url" {
  description = "Postgres connection string (pgvector-enabled, e.g. managed Postgres)"
  type        = string
  sensitive   = true
}

variable "groq_api_key" {
  description = "Groq API key for the Ask tab"
  type        = string
  sensitive   = true
  default     = ""
}

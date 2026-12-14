terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

# Container registry for the dashboard image (built from the repo Dockerfile).
resource "aws_ecr_repository" "dashboard" {
  name                 = "${var.project_name}-dashboard"
  image_tag_mutability = "MUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }
}

# Lets App Runner pull from the private ECR repository.
resource "aws_iam_role" "apprunner_ecr_access" {
  name = "${var.project_name}-apprunner-ecr"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "build.apprunner.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "apprunner_ecr_access" {
  role       = aws_iam_role.apprunner_ecr_access.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSAppRunnerServicePolicyForECRAccess"
}

# Push an image to the ECR repo before the first apply of this service
# (apply the repository first: terraform apply -target=aws_ecr_repository.dashboard).
resource "aws_apprunner_service" "dashboard" {
  service_name = "${var.project_name}-dashboard"

  source_configuration {
    authentication_configuration {
      access_role_arn = aws_iam_role.apprunner_ecr_access.arn
    }

    image_repository {
      image_identifier      = "${aws_ecr_repository.dashboard.repository_url}:${var.image_tag}"
      image_repository_type = "ECR"

      image_configuration {
        port = "8501"
        runtime_environment_variables = {
          DATABASE_URL = var.database_url
          GROQ_API_KEY = var.groq_api_key
        }
      }
    }

    auto_deployments_enabled = false
  }

  instance_configuration {
    cpu    = "1024"
    memory = "2048"
  }

  depends_on = [aws_iam_role_policy_attachment.apprunner_ecr_access]
}

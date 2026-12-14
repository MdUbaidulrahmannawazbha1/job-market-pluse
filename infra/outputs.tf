output "project_name" {
  value = var.project_name
}

output "ecr_repository_url" {
  value = aws_ecr_repository.dashboard.repository_url
}

output "dashboard_url" {
  value = "https://${aws_apprunner_service.dashboard.service_url}"
}

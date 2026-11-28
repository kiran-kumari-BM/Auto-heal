variable "aws_region" {
  description = "AWS region for the AutoHeal EC2 deployment"
  type        = string
  default     = "ap-south-1"
}

variable "project_name" {
  description = "Project tag prefix"
  type        = string
  default     = "autoheal"
}

variable "instance_type" {
  description = "EC2 instance type"
  type        = string
  default     = "t3.medium"
}

variable "key_name" {
  description = "Optional EC2 SSH key pair name"
  type        = string
  default     = ""
}

variable "allowed_ssh_cidr" {
  description = "CIDR block allowed for SSH"
  type        = string
  default     = "0.0.0.0/0"
}

variable "repo_url" {
  description = "Git repository URL to deploy via Docker Compose"
  type        = string
  default     = "https://github.com/kiran-kumari-BM/Auto-heal.git"
}

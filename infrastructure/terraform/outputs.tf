output "ec2_public_ip" {
  description = "Public IP of the provisioned AutoHeal EC2 instance"
  value       = aws_instance.autoheal_ec2.public_ip
}

output "prometheus_url" {
  description = "Prometheus UI endpoint"
  value       = "http://${aws_instance.autoheal_ec2.public_ip}:9090"
}

output "alertmanager_url" {
  description = "Alertmanager UI endpoint"
  value       = "http://${aws_instance.autoheal_ec2.public_ip}:9093"
}

output "grafana_url" {
  description = "Grafana UI endpoint (PromQL connected to Prometheus)"
  value       = "http://${aws_instance.autoheal_ec2.public_ip}:3000"
}

output "node_exporter_url" {
  description = "Node Exporter metrics endpoint"
  value       = "http://${aws_instance.autoheal_ec2.public_ip}:9100/metrics"
}

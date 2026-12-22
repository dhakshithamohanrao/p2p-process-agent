# One small public page on Azure Container Apps. It sleeps when nobody visits.
terraform {
  required_version = ">= 1.6"
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
  }
}

provider "azurerm" {
  features {}
  subscription_id = var.subscription_id
}

resource "azurerm_resource_group" "p2p" {
  name     = "p2p-process-agent"
  location = var.location
}

resource "azurerm_log_analytics_workspace" "p2p" {
  name                = "p2p-logs"
  location            = azurerm_resource_group.p2p.location
  resource_group_name = azurerm_resource_group.p2p.name
  sku                 = "PerGB2018"
  retention_in_days   = 30
  daily_quota_gb      = 0.1
}

resource "azurerm_container_app_environment" "p2p" {
  name                       = "p2p-env"
  location                   = azurerm_resource_group.p2p.location
  resource_group_name        = azurerm_resource_group.p2p.name
  log_analytics_workspace_id = azurerm_log_analytics_workspace.p2p.id
}

resource "azurerm_container_app" "p2p" {
  name                         = "p2p-agent"
  resource_group_name          = azurerm_resource_group.p2p.name
  container_app_environment_id = azurerm_container_app_environment.p2p.id
  revision_mode                = "Single"

  dynamic "secret" {
    for_each = nonsensitive(toset(keys(var.model_settings)))
    content {
      name  = lower(replace(secret.value, "_", "-"))
      value = var.model_settings[secret.value]
    }
  }

  template {
    min_replicas = 0
    # Exactly one, because questions are counted inside the container.
    max_replicas = 1

    container {
      name   = "app"
      image  = var.image
      cpu    = 1
      memory = "2Gi"

      env {
        name  = "P2P_PUBLIC"
        value = "1"
      }
      env {
        name  = "P2P_MODEL"
        value = var.model
      }
      env {
        name  = "P2P_DAILY_LIMIT"
        value = tostring(var.daily_limit)
      }
      dynamic "env" {
        for_each = nonsensitive(toset(keys(var.model_settings)))
        content {
          name        = env.value
          secret_name = lower(replace(env.value, "_", "-"))
        }
      }

      readiness_probe {
        transport = "HTTP"
        port      = 8501
        path      = "/_stcore/health"
      }
    }
  }

  ingress {
    external_enabled = true
    target_port      = 8501
    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }
}

resource "azurerm_consumption_budget_resource_group" "p2p" {
  name              = "p2p-budget"
  resource_group_id = azurerm_resource_group.p2p.id
  amount            = var.monthly_budget
  time_grain        = "Monthly"

  time_period {
    start_date = var.budget_start
  }

  notification {
    operator       = "GreaterThan"
    threshold      = 50
    contact_emails = [var.contact_email]
  }
}

output "address" {
  value = "https://${azurerm_container_app.p2p.ingress[0].fqdn}"
}

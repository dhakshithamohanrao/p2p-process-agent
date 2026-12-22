variable "subscription_id" {
  type = string
}

variable "image" {
  type        = string
  description = "The full image, such as ghcr.io/<owner>/p2p-process-agent:v0.8"
}

variable "location" {
  type    = string
  default = "westeurope"
}

variable "model" {
  type        = string
  default     = ""
  description = "provider:model as in .env.example. Empty means that only the examples work."
}

variable "model_settings" {
  type        = map(string)
  default     = {}
  sensitive   = true
  description = "The key and address of the model, such as { AZURE_OPENAI_API_KEY = \"...\" }"
}

variable "daily_limit" {
  type    = number
  default = 30
}

variable "monthly_budget" {
  type        = number
  default     = 10
  description = "Azure sends an email at half of this amount. It does not stop anything."
}

variable "budget_start" {
  type        = string
  description = "First day of the current month, such as 2027-01-01T00:00:00Z"
}

variable "contact_email" {
  type = string
}

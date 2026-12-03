variable "cloud" {
  type        = string
  description = "Target cloud for this stack."
  validation {
    condition     = contains(["gcp", "aws"], var.cloud)
    error_message = "cloud must be \"gcp\" or \"aws\"."
  }
}

variable "region" {
  type = string
}

variable "gcp_project" {
  type    = string
  default = ""
}

variable "name_prefix" {
  type    = string
  default = "icpac-ews-demo"
}

variable "labels" {
  type    = map(string)
  default = { app = "ews", env = "staging" }
}

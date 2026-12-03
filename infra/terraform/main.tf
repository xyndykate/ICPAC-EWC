terraform {
  required_version = ">= 1.6"
  required_providers {
    google = { source = "hashicorp/google", version = "~> 6.0" }
    aws    = { source = "hashicorp/aws", version = "~> 5.0" }
  }
}

provider "google" {
  project = var.gcp_project
  region  = var.region
}

provider "aws" {
  region = var.region
}

# Same contract on either cloud: one versioned, private bucket for COG/Zarr/STAC products.
# Cluster, database and Argo CD bootstrap modules plug in the same way (count switched on var.cloud).
module "gcs" {
  count  = var.cloud == "gcp" ? 1 : 0
  source = "./modules/gcs"
  name   = "${var.name_prefix}-products"
  region = var.region
  labels = var.labels
}

module "s3" {
  count  = var.cloud == "aws" ? 1 : 0
  source = "./modules/s3"
  name   = "${var.name_prefix}-products"
  labels = var.labels
}

output "products_url" {
  value = one(concat(module.gcs[*].url, module.s3[*].url))
}

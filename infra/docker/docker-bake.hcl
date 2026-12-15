# The two images that compose builds, as bake targets, so CI can restore their layers from the
# GitHub Actions cache. `docker buildx bake` cannot read compose.yaml from the repository root:
# it resolves `env_file` from the working directory and wants every required variable set.
# Keep the contexts and tags in step with compose.yaml.

variable "PIPELINES_IMAGE_TAG" {
  default = "dev"
}

group "default" {
  targets = ["postgres", "dagster-code"]
}

target "postgres" {
  context = "infra/docker/postgres"
  tags    = ["mercury-postgres"]
}

target "dagster-code" {
  context    = "."
  dockerfile = "apps/pipelines/Dockerfile"
  tags       = ["mercury_pipelines:${PIPELINES_IMAGE_TAG}"]
}

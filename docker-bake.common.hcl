variable "REGISTRY" {
  default = "ghcr.io/wasmedge/devcontainer"
}

variable "VERSION" {
  default = "latest"
}

# tag("ubuntu-24.04", ["plugins", "arm"]) => ${REGISTRY}/ubuntu-24.04:${VERSION}-plugins-arm
function "tag" {
  params = [package, suffixes]
  result = "${REGISTRY}/${package}:${join("-", concat([VERSION], suffixes))}"
}

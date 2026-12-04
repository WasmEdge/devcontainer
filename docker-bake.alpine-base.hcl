group "default" {
  targets = ["amd64", "arm"]
}

group "amd64" {
  targets = ["alpine-base-amd64"]
}

group "arm" {
  targets = ["alpine-base-arm64"]
}

target "alpine-base" {
  dockerfile = "Dockerfile.alpine-base"
  context    = "."

  matrix     = {
    arch = ["amd64", "arm64"]
  }

  name       = "alpine-base-${arch}"
  platforms  = ["linux/${arch}"]
  tags       = [tag("alpine-3.23", compact([arch == "arm64" ? "arm" : ""]))]
}

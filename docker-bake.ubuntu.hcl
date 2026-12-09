group "default" {
  targets = ["amd64", "arm64"]
}

group "amd64" {
  targets = ["base", "plugins", "cuda"]
}

group "arm64" {
  targets = ["base-2004-arm64"]
}

function "no-dot" {
  params = [ubuntu]
  result = replace(ubuntu, ".", "")
}

function "major" {
  params = [ubuntu]
  result = regex("^[[:digit:]]+", ubuntu)
}

function "ubuntu-digest" {
  params = [ubuntu]
  result = lookup({
    "20.04" = "sha256:8feb4d8ca5354def3d8fce243717141ce31e2c428701f6682bd2fafe15388214",
    "22.04" = "sha256:b000e69a50ff940390233025e7a337fb8469b509e2334fa4d018ac30f3e18cdb",
    "24.04" = "sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391"
  }, ubuntu, "")
}

target "base" {
  dockerfile = "Dockerfile.ubuntu-base"
  context    = "."

  matrix     = {
    ubuntu = ["20.04", "24.04"]
  }

  name       = "base-${no-dot(ubuntu)}"
  platforms  = ["linux/amd64"]
  tags       = [tag("ubuntu-${ubuntu}", [])]
  args       = {
    UBUNTU_VER    = major(ubuntu)
    UBUNTU_DIGEST = ubuntu-digest(ubuntu)
  }
}

target "plugins" {
  dockerfile = "./Dockerfile.ubuntu-plugins-deps"
  context    = "."

  matrix     = {
    ubuntu = ["20.04", "24.04"]
  }

  name       = "plugins-${no-dot(ubuntu)}"
  platforms  = ["linux/amd64"]
  contexts   = {
    "local/tmp:base-${ubuntu}" = "target:base-${no-dot(ubuntu)}"
  }
  tags       = [tag("ubuntu-${ubuntu}", ["plugins"])]
  args       = {
    BASE_IMAGE = "local/tmp:base-${ubuntu}"
    UBUNTU_VER = major(ubuntu)
  }
}

target "cuda" {
  dockerfile = "Dockerfile.ubuntu-cuda"
  context    = "."

  matrix     = {
    cuda = ["11.3", "12.0"]
  }

  name       = "cuda${major(cuda)}-2004"
  platforms  = ["linux/amd64"]
  contexts   = {
    "local/tmp:base-20.04" = "target:base-2004"
  }
  tags       = [tag("ubuntu-20.04", ["cuda${major(cuda)}"])]
  args       = {
    BASE_IMAGE = "local/tmp:base-20.04"
    NVCC_VER   = replace(cuda, ".", "-")
  }
}

target "base-2004-arm64" {
  dockerfile = "Dockerfile.ubuntu-base"
  context    = "."
  platforms  = ["linux/arm64"]
  tags       = [tag("ubuntu-20.04", ["arm"])]
  args       = {
    UBUNTU_VER    = "20"
    UBUNTU_DIGEST = ubuntu-digest("20.04")
  }
}

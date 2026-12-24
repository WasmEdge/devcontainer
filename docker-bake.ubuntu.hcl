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
    "22.04" = "sha256:f8094bc50f643efc04935a4bc01e4050c7e117cfaefc6653c8215aa876f7762f",
    "24.04" = "sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09"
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

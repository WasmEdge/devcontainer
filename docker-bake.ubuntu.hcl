group "default" {
  targets = [
    "base",
    "plugins",
    "cuda",
    "base-2004-arm",
  ]
}

function "no-dot" {
  params = [ubuntu]
  result = replace(ubuntu, ".", "")
}

function "major" {
  params = [ubuntu]
  result = regex("^[[:digit:]]+", ubuntu)
}

function "tags" {
  params = [target, ubuntu]
  result = [for tag in compact([
    target == "base" && ubuntu == "24.04" ? "latest" : "",
    join("-", compact([
      "ubuntu",
      ubuntu,
      "build",
      "clang",
      target == "plugins" ? "plugins-deps" : "",
    ])),
  ]) : "wasmedge/wasmedge:${tag}"]
}

target "base" {
  dockerfile = "Dockerfile.ubuntu-base"
  context    = "."

  matrix     = {
    ubuntu = ["20.04", "24.04"]
  }

  name       = "base-${no-dot(ubuntu)}"
  tags       = tags("base", ubuntu)
  args       = {
    UBUNTU_VER = major(ubuntu)
  }
}

target "plugins" {
  dockerfile = "./Dockerfile.ubuntu-plugins-deps"
  context    = "."

  matrix     = {
    ubuntu = ["20.04", "24.04"]
  }

  name       = "plugins-${no-dot(ubuntu)}"
  contexts   = {
    "local/tmp:base-${ubuntu}" = "target:base-${no-dot(ubuntu)}"
  }
  tags       = tags("plugins", ubuntu)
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
  contexts   = {
    "local/tmp:base-20.04" = "target:base-2004"
  }
  tags       = ["wasmedge/wasmedge:ubuntu-20.04-build-gcc-cuda${major(cuda)}"]
  args       = {
    BASE_IMAGE = "local/tmp:base-20.04"
    NVCC_VER   = replace(cuda, ".", "-")
  }
}

target "base-2004-arm" {
  dockerfile = "Dockerfile.ubuntu-base"
  context    = "."
  platforms  = ["linux/arm64"]
  tags       = [for tag in tags("base", "20.04") : "${tag}-aarch64"]
  args       = {
    UBUNTU_VER = "20"
  }
}

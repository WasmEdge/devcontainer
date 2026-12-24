group "default" {
  targets = ["amd64", "arm64"]
}

group "amd64" {
  targets = ["base-amd64", "plugins-amd64"]
}

group "arm64" {
  targets = ["base-arm64", "plugins-arm64"]
}

target "base" {
  dockerfile = "Dockerfile.manylinux_2_28-base"
  context    = "."
}

target "plugins-base" {
  dockerfile = "./Dockerfile.manylinux_2_28-plugins-deps"
  context    = "."
}

target "base-amd64" {
  inherits  = ["base"]
  platforms = ["linux/amd64"]
  tags      = [tag("manylinux_2_28", [])]
  args      = {
    LLVM_TARGETS = "X86;BPF",
    LLVM_TRIPLE  = "x86_64-pc-linux-gnu"
  }
}

target "plugins-amd64" {
  inherits  = ["plugins-base"]
  platforms = ["linux/amd64"]
  tags      = [tag("manylinux_2_28", ["plugins"])]
  contexts  = {
    "local/tmp:manylinux_2_28-amd64" = "target:base-amd64"
  }
  args      = {
    BASE_IMAGE = "local/tmp:manylinux_2_28-amd64"
  }
}

target "base-arm64" {
  inherits  = ["base"]
  platforms = ["linux/arm64"]
  tags      = [tag("manylinux_2_28", ["arm"])]
  args      = {
    BASE_IMAGE   = "quay.io/pypa/manylinux_2_28_aarch64:2026.12.19-1@sha256:1f465d74b21124b939ef162897c89b92d97d287e3e82480618edd5a9ae5126a6",
    LLVM_TARGETS = "AArch64;BPF",
    LLVM_TRIPLE  = "aarch64-redhat-linux-gnu"
  }
}

target "plugins-arm64" {
  inherits  = ["plugins-base"]
  platforms = ["linux/arm64"]
  tags      = [tag("manylinux_2_28", ["plugins", "arm"])]
  contexts  = {
    "local/tmp:manylinux_2_28-arm64" = "target:base-arm64"
  }
  args      = {
    BASE_IMAGE = "local/tmp:manylinux_2_28-arm64"
  }
}

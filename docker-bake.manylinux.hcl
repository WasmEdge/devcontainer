group "default" {
  targets = ["amd64", "arm"]
}

group "amd64" {
  targets = ["x86_64", "x86_64-plugins"]
}

group "arm" {
  targets = ["aarch64", "aarch64-plugins"]
}

target "base" {
  dockerfile = "Dockerfile.manylinux_2_28-base"
  context    = "."
}

target "plugins-base" {
  dockerfile = "./Dockerfile.manylinux_2_28-plugins-deps"
  context    = "."
}

target "x86_64" {
  inherits  = ["base"]
  platforms = ["linux/amd64"]
  tags      = [tag("manylinux_2_28", [])]
  args      = {
    LLVM_TARGETS = "X86;BPF",
    LLVM_TRIPLE  = "x86_64-pc-linux-gnu"
  }
}

target "x86_64-plugins" {
  inherits  = ["plugins-base"]
  platforms = ["linux/amd64"]
  tags      = [tag("manylinux_2_28", ["plugins"])]
  contexts  = {
    "local/tmp:manylinux_2_28-x86_64" = "target:x86_64"
  }
  args      = {
    BASE_IMAGE = "local/tmp:manylinux_2_28-x86_64"
  }
}

target "aarch64" {
  inherits  = ["base"]
  platforms = ["linux/arm64"]
  tags      = [tag("manylinux_2_28", ["arm"])]
  args      = {
    BASE_IMAGE   = "quay.io/pypa/manylinux_2_28_aarch64",
    LLVM_TARGETS = "AArch64;BPF",
    LLVM_TRIPLE  = "aarch64-redhat-linux-gnu"
  }
}

target "aarch64-plugins" {
  inherits  = ["plugins-base"]
  platforms = ["linux/arm64"]
  tags      = [tag("manylinux_2_28", ["plugins", "arm"])]
  contexts  = {
    "local/tmp:manylinux_2_28-aarch64" = "target:aarch64"
  }
  args      = {
    BASE_IMAGE = "local/tmp:manylinux_2_28-aarch64"
  }
}

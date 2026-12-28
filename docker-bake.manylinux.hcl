group "default" {
  targets = ["amd64", "arm64"]
}

group "amd64" {
  targets = ["base-amd64", "plugins-amd64", "cuda"]
}

group "arm64" {
  targets = ["base-arm64", "plugins-arm64"]
}

function "major" {
  params = [cuda]
  result = regex("^[[:digit:]]+", cuda)
}

# gcc-toolset for nvcc, which rejects newer host compilers. CUDA 11.3 also accepts
# GCC 10, but the g++ of gcc-toolset-10 crashes on the CUDA sources of ggml.
function "cuda-gcc-toolset" {
  params = [cuda]
  result = lookup({
    "11.3" = "9",
    "12.9" = "13"
  }, cuda, "")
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

target "cuda" {
  dockerfile = "Dockerfile.manylinux_2_28-cuda"
  context    = "."

  matrix     = {
    cuda = ["11.3", "12.9"]
  }

  name       = "cuda${major(cuda)}-amd64"
  platforms  = ["linux/amd64"]
  contexts   = {
    "local/tmp:manylinux_2_28-amd64" = "target:base-amd64"
  }
  tags       = [tag("manylinux_2_28", ["cuda${major(cuda)}"])]
  args       = {
    BASE_IMAGE  = "local/tmp:manylinux_2_28-amd64"
    CUDA_VER    = replace(cuda, ".", "-")
    GCC_TOOLSET = cuda-gcc-toolset(cuda)
  }
}

target "base-arm64" {
  inherits  = ["base"]
  platforms = ["linux/arm64"]
  tags      = [tag("manylinux_2_28", ["arm"])]
  args      = {
    BASE_IMAGE   = "quay.io/pypa/manylinux_2_28_aarch64:2026.12.03-1@sha256:01a8d5028c95d9911c7f820d0948cf51ab3f20a6894486e3f1759d8c2744f634",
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

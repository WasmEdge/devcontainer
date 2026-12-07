# Devcontainer for WasmEdge

> [!WARNING]
> **Work in Progress**

Current WasmEdge snapshot: `512db9f513fff9facac396ac72f31748de638797`

This repository owns the Dockerfiles, dependency scripts, Bake definitions,
and image-building workflow for reusable WasmEdge development environments.
`.github/workflows/docker.yml` builds Ubuntu, manylinux, and Alpine LLD
dependency images natively on `ubuntu-26.04` (x86_64) and `ubuntu-26.04-arm`
(Arm) runners. Static-build and legacy definitions are retained, but CI does
not build them or OpenWrt images.

## Images

Images are published to `ghcr.io/wasmedge/devcontainer/<package>:<tag>`.
Pull requests only build images. Pushes to `main` publish `latest` tags, and
pushing a git tag publishes tags with that version instead of `latest`.

| Package | Tags |
| --- | --- |
| `ubuntu-24.04` | `latest`, `latest-plugins` |
| `ubuntu-20.04` | `latest`, `latest-arm`, `latest-plugins`, `latest-cuda11`, `latest-cuda12` |
| `manylinux_2_28` | `latest`, `latest-arm`, `latest-plugins`, `latest-plugins-arm` |
| `alpine-3.23` | `latest`, `latest-arm` |

Tags follow `<version>[-<variant>][-arm]`. Each tag is a single-architecture
image; tags without `-arm` are x86_64. `plugins` images add plugin build
dependencies, and `cuda11`/`cuda12` images add the CUDA compiler.

Ubuntu images install both GCC and Clang and default to Clang. To build with
GCC, set `CC=gcc` and `CXX=g++`. CUDA images default to GCC.

## Local builds

Tags are defined in `docker-bake.common.hcl`; pass it with a family's Bake
file:

```sh
docker buildx bake -f docker-bake.common.hcl -f docker-bake.ubuntu.hcl amd64
VERSION=0.18.2 docker buildx bake -f docker-bake.common.hcl -f docker-bake.manylinux.hcl arm64
```

## Layout

| Path | Contents |
| --- | --- |
| `Dockerfile.*` | WasmEdge development, CI, plugin, static, legacy, and release image definitions. |
| `docker-bake.*.hcl` | Docker Buildx Bake definitions for CI-built image families, shared tag definitions, and retained Alpine/Debian static builds. |
| `SHA256SUM.*` | Checksums used by the manylinux image definitions. |
| `build-manylinux.sh` | Legacy manylinux image build helper. |
| `scripts/` | Dockerfile-consumed dependency installers, build helpers, test data helpers, and patches, grouped by dependency family. |
| `.github/workflows/` | Image build/publication workflow (`docker.yml`) and repository lint workflow (`super-linter.yml`). |

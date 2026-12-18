# Devcontainer for WasmEdge

> [!WARNING]
> **Work in Progress**

Current WasmEdge snapshot: `1a4cd482fb188ccd0ad067d453db1a2c0ee455d4`

This repository owns the Dockerfiles, dependency scripts, Bake definitions,
and image-building workflow for reusable WasmEdge development environments.
`.github/workflows/docker.yml` builds Ubuntu, manylinux, and Alpine LLD
dependency images natively on `ubuntu-26.04` (x86_64) and `ubuntu-26.04-arm`
(Arm) runners. Static-build definitions are retained, but CI does not build
them or OpenWrt images.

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

### Docker Hub

The GHCR packages are private and used by WasmEdge's CI. The same images are
public on Docker Hub as `wasmedge/wasmedge`: after each successful publication
on `main`, `.github/workflows/mirror-dockerhub.yml` copies them by digest. Where
both architectures exist, the Docker Hub tag is a single multi-architecture tag.
If any image build in a run fails, that run mirrors nothing; a manual run of the
workflow on `main` mirrors the images currently on GHCR.

| Docker Hub tag | GHCR package: tags | Architectures |
| --- | --- | --- |
| `ubuntu-24.04` | `ubuntu-24.04`: `latest` | x86_64 |
| `ubuntu-24.04-plugins` | `ubuntu-24.04`: `latest-plugins` | x86_64 |
| `ubuntu-20.04` | `ubuntu-20.04`: `latest`, `latest-arm` | x86_64, arm64 |
| `ubuntu-20.04-plugins` | `ubuntu-20.04`: `latest-plugins` | x86_64 |
| `ubuntu-20.04-cuda11` | `ubuntu-20.04`: `latest-cuda11` | x86_64 |
| `ubuntu-20.04-cuda12` | `ubuntu-20.04`: `latest-cuda12` | x86_64 |
| `manylinux_2_28` | `manylinux_2_28`: `latest`, `latest-arm` | x86_64, arm64 |
| `manylinux_2_28-plugins` | `manylinux_2_28`: `latest-plugins`, `latest-plugins-arm` | x86_64, arm64 |
| `alpine-3.23` | `alpine-3.23`: `latest`, `latest-arm` | x86_64, arm64 |

Compatibility aliases keep older names updated: `latest` (same image as
`ubuntu-24.04`), `manylinux_2_28_x86_64` and `manylinux_2_28_aarch64` (the
single-architecture `manylinux_2_28` images), and `alpine-base-3.23` (same image as
`alpine-3.23`).

Other existing `wasmedge/wasmedge` tags are kept but not updated.

### Adding an image package

Packages are private. The first publication of a new package creates it under
the WasmEdge organization, but other repositories' workflows cannot pull it
yet. After the first run that publishes the package, someone with admin access
to the package grants WasmEdge's CI access. Packages published by this
repository's workflow inherit its access, so admins of this repository have
admin access to them, as do organization owners. GitHub provides this setting
only in the web UI:

1. In the WasmEdge organization's **Packages** tab, open the new package, for
   example `devcontainer/ubuntu-24.04`.
2. Select **Package settings**.
3. Under **Manage Actions access**, select **Add Repository** and add
   `WasmEdge/WasmEdge`.
4. Make sure its role is **Read**, which is enough to pull images, whatever
   role GitHub preselects.

To publish the new image on Docker Hub as well, add a line to `MIRROR_MAP` in
`.github/workflows/mirror-dockerhub.yml` and add the tag to the Docker Hub table
above.

## Base-image digest updates

Upstream base images are pinned by digest. Every Monday at 09:00 Asia/Taipei,
`.github/workflows/update-digests.yml` runs
`scripts/digest-updater/update_digests.py`, which moves each pin to the current
digest of its tag, and the manylinux_2_28 pins to the newest dated tag that
both architectures have. If anything moved, a GitHub App opens or updates one
pull request with the changes, so the image builds run on it before a
maintainer merges it. When the pins already match, an open update pull request
is closed. The workflow can also be run manually.

The pull request marks `Dockerfile.alpine-static` and `Dockerfile.debian-static`
with `(*)`: CI here does not build the static images, and they are verified
when WasmEdge moves its devcontainer reference.
Ubuntu 20.04 and the `wasmedge/wasmedge` images that this repository publishes
are not updated.

Any other digest in a `Dockerfile.*` or `docker-bake.*.hcl` file fails the run.
To add a pin, add an entry to `PINS` (to keep it updated) or `IGNORED` in
`update_digests.py`. The app's Client ID is the `DIGEST_UPDATER_ID` repository
variable and its private key the `DIGEST_UPDATER_KEY` secret; the app needs
Contents and Pull requests read and write access to this repository.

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
| `Dockerfile.*` | WasmEdge development, CI, plugin, and static image definitions. |
| `docker-bake.*.hcl` | Docker Buildx Bake definitions for CI-built image families, shared tag definitions, and retained Alpine/Debian static builds. |
| `SHA256SUM.*` | Checksums used by the manylinux image definitions. |
| `build-manylinux.sh` | Legacy manylinux image build helper. |
| `scripts/` | Dockerfile-consumed dependency installers, build helpers, test data helpers, and patches, grouped by dependency family; `scripts/digest-updater/` holds the base-image digest updater. |
| `.github/workflows/` | Image build/publication workflow (`docker.yml`), Docker Hub mirror (`mirror-dockerhub.yml`), weekly base-image digest updates (`update-digests.yml`), and repository lint workflow (`super-linter.yml`). |

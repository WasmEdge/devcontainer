#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: Copyright The WasmEdge Authors
"""Update the upstream base-image digest pins in Dockerfiles and Bake files.

Prints a Markdown summary of the updates; --apply also rewrites the files.
"""

import json
import re
import sys
import urllib.request
from collections import namedtuple
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
D = r"(?P<digest>sha256:[0-9a-f]{64})"
DATED_TAG = r"\d{4}\.\d\d\.\d\d-\d+"
ALPINE = rf"alpine:\$\{{ALPINE_VERSION\}}@{D}"
XX = rf"tonistiigi/xx:\$\{{XX_VERSION\}}@{D}"

# (image, tag, [(file, pattern)]). Each ${VAR} in a pattern must be set to the
# tag by an ARG in that file. Tag None: dated tags, moved together to the newest
# tag that all of them have.
PINS = [
    ("docker.io/library/alpine", "3.23", [("Dockerfile.alpine-base", ALPINE), ("Dockerfile.alpine-static", ALPINE)]),
    ("docker.io/library/ubuntu", "24.04", [("docker-bake.ubuntu.hcl", rf'"24\.04" = "{D}"')]),
    ("docker.io/library/ubuntu", "22.04", [
        ("docker-bake.ubuntu.hcl", rf'"22\.04" = "{D}"'),
        ("Dockerfile.ubuntu-base", rf"^ARG UBUNTU_DIGEST={D}$"),
    ]),
    ("docker.io/library/debian", "bookworm", [("Dockerfile.debian-static", rf"debian:\$\{{DEBIAN_VERSION\}}@{D}")]),
    ("docker.io/tonistiigi/xx", "1.10.0", [("Dockerfile.alpine-static", XX), ("Dockerfile.debian-static", XX)]),
    ("quay.io/pypa/manylinux_2_28_x86_64", None, [
        ("Dockerfile.manylinux_2_28-base", rf"manylinux_2_28_x86_64:(?P<tag>{DATED_TAG})@{D}"),
    ]),
    ("quay.io/pypa/manylinux_2_28_aarch64", None, [
        ("docker-bake.manylinux.hcl", rf"manylinux_2_28_aarch64:(?P<tag>{DATED_TAG})@{D}"),
    ]),
]
# Ubuntu 20.04 is frozen upstream, and wasmedge/wasmedge images are published by
# this repository, so updating them would never settle.
IGNORED = [rf'"20\.04" = "{D}"', rf'wasmedge/wasmedge:[^@\s"]+@{D}']
# Static images are built by WasmEdge, not by this repository's CI.
NOT_BUILT = {"Dockerfile.alpine-static", "Dockerfile.debian-static"}
ACCEPT = ", ".join([
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
    "application/vnd.docker.distribution.manifest.v2+json",
    "application/vnd.oci.image.manifest.v1+json",
])

Update = namedtuple("Update", "image old_tag new_tag old new files")


def fetch(url, headers=None, method="GET"):
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers or {}, method=method), timeout=30)


def registry_digest(image, tag):
    host, repo = image.split("/", 1)
    headers = {"Accept": ACCEPT}
    if host == "docker.io":
        host = "registry-1.docker.io"
        auth = f"https://auth.docker.io/token?service=registry.docker.io&scope=repository:{repo}:pull"
        headers["Authorization"] = "Bearer " + json.load(fetch(auth))["token"]
    with fetch(f"https://{host}/v2/{repo}/manifests/{tag}", headers, "HEAD") as response:
        digest = response.headers["Docker-Content-Digest"]
    if not digest:
        sys.exit(f"error: no digest for {image}:{tag}")
    return digest


def registry_tags(image):
    # quay.io lists the newest tags first, so one page holds the newest dated tags.
    repo = image.split("/", 1)[1]
    with fetch(f"https://quay.io/api/v1/repository/{repo}/tag/?onlyActiveTags=true&limit=100") as response:
        return [t["name"] for t in json.load(response)["tags"]]


def current(root, image, tag, locations):
    """Return the (tag, digest) that all of a pin's locations agree on."""
    found = set()
    for file, pattern in locations:
        text = (root / file).read_text()
        for var in re.findall(r"\\\$\\\{(\w+)\\\}", pattern):
            if not re.search(rf"^ARG {var}={re.escape(tag)}$", text, re.M):
                sys.exit(f"error: {file}: expected ARG {var}={tag}")
        matches = list(re.finditer(pattern, text, re.M))
        if not matches:
            sys.exit(f"error: {file}: no pin for {image}")
        found |= {(m.groupdict().get("tag") or tag, m["digest"]) for m in matches}
    if len(found) != 1:
        sys.exit(f"error: {image}: pins disagree: {sorted(found)}")
    return found.pop()


def check_coverage(root):
    patterns = [pattern for *_, locations in PINS for _, pattern in locations] + IGNORED
    for f in sorted([*root.glob("Dockerfile.*"), *root.glob("docker-bake.*.hcl")]):
        text = f.read_text()
        known = {m.start("digest") for p in patterns for m in re.finditer(p, text, re.M)}
        for m in re.finditer(r"sha256:[0-9a-f]{64}", text):
            if m.start() not in known:
                line = text.count("\n", 0, m.start()) + 1
                sys.exit(f"error: {f.name}:{line}: digest not tracked by update_digests.py")


def plan(root, digest=registry_digest, tags=registry_tags):
    check_coverage(root)
    updates, dated = [], []
    for image, tag, locations in PINS:
        old_tag, old = current(root, image, tag, locations)
        files = sorted({file for file, _ in locations})
        if tag is None:
            dated.append((image, old_tag, old, files))
        elif (new := digest(image, tag)) != old:
            updates.append(Update(image, tag, tag, old, new, files))
    if dated:
        common = set.intersection(*({t for t in tags(i) if re.fullmatch(DATED_TAG, t)} for i, *_ in dated))
        if not common:
            sys.exit("error: no dated tag common to " + ", ".join(i for i, *_ in dated))
        key = lambda t: [int(n) for n in re.split(r"[.-]", t)]
        newest = max(common, key=key)
        for image, old_tag, old, files in dated:
            if key(newest) > key(old_tag):
                updates.append(Update(image, old_tag, newest, old, digest(image, newest), files))
    return updates


def apply(root, updates):
    for u in updates:
        for file in u.files:
            path = root / file
            path.write_text(path.read_text().replace(f"{u.old_tag}@{u.old}", f"{u.new_tag}@{u.new}")
                            .replace(u.old, u.new))


def summary(updates):
    lines = ["| Image | Tag | Old digest | New digest | Files |", "| --- | --- | --- | --- | --- |"]
    for u in updates:
        tag = u.new_tag if u.old_tag == u.new_tag else f"{u.old_tag} → {u.new_tag}"
        files = ", ".join(f + " (*)" * (f in NOT_BUILT) for f in u.files)
        lines.append(f"| `{u.image}` | `{tag}` | `{u.old[:19]}` | `{u.new[:19]}` | {files} |")
    if NOT_BUILT.intersection(f for u in updates for f in u.files):
        lines.append("\n(*) not built here; verified when WasmEdge moves its devcontainer reference.")
    lines.append("\nCheck the image builds on this pull request before merging.")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    updates = plan(ROOT)
    if "--apply" in sys.argv[1:]:
        apply(ROOT, updates)
    print(summary(updates) if updates else "No pin updates.", end="" if updates else "\n")

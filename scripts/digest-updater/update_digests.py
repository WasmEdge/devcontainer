#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: Copyright The WasmEdge Authors
"""Move the upstream base-image digest pins in Dockerfiles and Bake files.

Pins listed in PINS are refreshed from their registries: fixed tags get the
tag's current digest; pins in a group (manylinux) move together to the newest
dated tag that every member has. Digests listed in IGNORED are left alone.
Any other digest in a Dockerfile or Bake file is an error, so a new pin
cannot go unmonitored.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

DIGEST = r"sha256:[0-9a-f]{64}"
DATED_TAG = re.compile(r"^(\d{4})\.(\d{2})\.(\d{2})-(\d+)$")
D = rf"(?P<digest>{DIGEST})"

SUBJECT = "chore(docker): update pinned base-image digests"
NOT_BUILT = "not built here; verified when WasmEdge moves its devcontainer reference"
SCANNED = ("Dockerfile.*", "docker-bake.*.hcl")


class PinError(Exception):
    pass


@dataclass(frozen=True)
class Location:
    path: str
    pattern: str
    requires: str | None = None
    built: bool = True


@dataclass(frozen=True)
class Pin:
    name: str
    image: str
    tag: str | None
    locations: tuple[Location, ...]
    group: str | None = None


@dataclass(frozen=True)
class Change:
    pin: Pin
    old_tag: str
    new_tag: str
    old_digest: str
    new_digest: str


class Registry(Protocol):
    def digest(self, image: str, tag: str) -> str: ...

    def tags(self, image: str) -> list[str]: ...


_ALPINE = rf"alpine:\$\{{ALPINE_VERSION\}}@{D}"
_ALPINE_ARG = r"^ARG ALPINE_VERSION=3\.23$"
_XX = rf"tonistiigi/xx:\$\{{XX_VERSION\}}@{D}"
_XX_ARG = r"^ARG XX_VERSION=1\.10\.0$"

PINS: tuple[Pin, ...] = (
    Pin(
        "alpine:3.23",
        "docker.io/library/alpine",
        "3.23",
        (
            Location("Dockerfile.alpine-base", _ALPINE, _ALPINE_ARG),
            Location("Dockerfile.alpine-static", _ALPINE, _ALPINE_ARG, built=False),
        ),
    ),
    Pin(
        "ubuntu:24.04",
        "docker.io/library/ubuntu",
        "24.04",
        (Location("docker-bake.ubuntu.hcl", rf'"24\.04" = "{D}"'),),
    ),
    Pin(
        "ubuntu:22.04",
        "docker.io/library/ubuntu",
        "22.04",
        (
            Location("docker-bake.ubuntu.hcl", rf'"22\.04" = "{D}"'),
            Location("Dockerfile.ubuntu-base", rf"^ARG UBUNTU_DIGEST={D}$", r"^ARG UBUNTU_VER=22$"),
        ),
    ),
    Pin(
        "debian:bookworm",
        "docker.io/library/debian",
        "bookworm",
        (
            Location(
                "Dockerfile.debian-static",
                rf"debian:\$\{{DEBIAN_VERSION\}}@{D}",
                r"^ARG DEBIAN_VERSION=bookworm$",
                built=False,
            ),
        ),
    ),
    Pin(
        "tonistiigi/xx:1.10.0",
        "docker.io/tonistiigi/xx",
        "1.10.0",
        (
            Location("Dockerfile.alpine-static", _XX, _XX_ARG, built=False),
            Location("Dockerfile.debian-static", _XX, _XX_ARG, built=False),
        ),
    ),
    Pin(
        "manylinux_2_28_x86_64",
        "quay.io/pypa/manylinux_2_28_x86_64",
        None,
        (
            Location(
                "Dockerfile.manylinux_2_28-base",
                rf"quay\.io/pypa/manylinux_2_28_x86_64:(?P<tag>[0-9.]+-\d+)@{D}",
            ),
        ),
        group="manylinux",
    ),
    Pin(
        "manylinux_2_28_aarch64",
        "quay.io/pypa/manylinux_2_28_aarch64",
        None,
        (
            Location(
                "docker-bake.manylinux.hcl",
                rf"quay\.io/pypa/manylinux_2_28_aarch64:(?P<tag>[0-9.]+-\d+)@{D}",
            ),
        ),
        group="manylinux",
    ),
)

_SELF = rf'wasmedge/wasmedge:[^@\s"]+@{D}'

# Ubuntu 20.04 is frozen upstream; wasmedge/wasmedge images are published by
# this repository, so updating them on every run would never settle.
IGNORED: tuple[Location, ...] = (
    Location("docker-bake.ubuntu.hcl", rf'"20\.04" = "{D}"'),
    Location("Dockerfile.ubuntu-cuda", _SELF),
    Location("Dockerfile.ubuntu-plugins-deps", _SELF),
    Location("Dockerfile.manylinux_2_28-plugins-deps", _SELF),
    Location("Dockerfile.alpine-static", _SELF),
)


def _matches(root: Path, loc: Location) -> list[re.Match[str]]:
    path = root / loc.path
    if not path.is_file():
        return []
    return list(re.finditer(loc.pattern, path.read_text(), re.M))


def find_current(root: Path, pin: Pin) -> tuple[str, str]:
    found: set[tuple[str, str]] = set()
    for loc in pin.locations:
        path = root / loc.path
        if not path.is_file():
            raise PinError(f"{pin.name}: {loc.path} does not exist")
        if loc.requires and not re.search(loc.requires, path.read_text(), re.M):
            raise PinError(f"{pin.name}: {loc.path} does not match {loc.requires!r}")
        matches = _matches(root, loc)
        if not matches:
            raise PinError(f"{pin.name}: no pin found in {loc.path}")
        for m in matches:
            tag = m.groupdict().get("tag") or pin.tag
            if tag is None:
                raise PinError(f"{pin.name}: no tag in {loc.path}")
            found.add((tag, m.group("digest")))
    if len(found) != 1:
        pins = ", ".join(f"{t}@{d}" for t, d in sorted(found))
        raise PinError(f"{pin.name}: locations disagree: {pins}")
    return found.pop()


def check_coverage(root: Path) -> None:
    known = [loc for p in PINS for loc in p.locations] + list(IGNORED)
    unknown = []
    files = sorted({f for pattern in SCANNED for f in root.glob(pattern) if f.is_file()})
    for f in files:
        name = f.name
        text = f.read_text()
        covered = {
            m.span("digest") for loc in known if loc.path == name for m in _matches(root, loc)
        }
        for m in re.finditer(DIGEST, text):
            if m.span() not in covered:
                line = text.count("\n", 0, m.start()) + 1
                unknown.append(f"{name}:{line}")
    if unknown:
        raise PinError("digests not tracked or ignored by the updater: " + ", ".join(unknown))


def _dated_key(tag: str) -> tuple[int, int, int, int] | None:
    m = DATED_TAG.match(tag)
    return tuple(int(g) for g in m.groups()) if m else None  # type: ignore[return-value]


def plan(root: Path, registry: Registry) -> list[Change]:
    check_coverage(root)
    changes: list[Change] = []
    groups: dict[str, list[Pin]] = {}
    for p in PINS:
        tag, digest = find_current(root, p)
        if p.group:
            groups.setdefault(p.group, []).append(p)
            continue
        new = registry.digest(p.image, tag)
        if new != digest:
            changes.append(Change(p, tag, tag, digest, new))
    for name, members in groups.items():
        current = {p: find_current(root, p) for p in members}
        cur_tags = {tag for tag, _ in current.values()}
        if len(cur_tags) != 1:
            raise PinError(f"group {name}: members on different tags: {sorted(cur_tags)}")
        cur_tag = cur_tags.pop()
        cur_key = _dated_key(cur_tag)
        if cur_key is None:
            raise PinError(f"group {name}: current tag {cur_tag!r} is not a dated tag")
        common: set[str] | None = None
        for p in members:
            dated = {t for t in registry.tags(p.image) if _dated_key(t)}
            if not dated:
                raise PinError(f"group {name}: no dated tags listed for {p.image}")
            common = dated if common is None else common & dated
        if not common:
            raise PinError(f"group {name}: no dated tag common to {[p.image for p in members]}")
        newest = max(common, key=_dated_key)
        if _dated_key(newest) <= cur_key:
            continue
        for p in members:
            _, digest = current[p]
            changes.append(Change(p, cur_tag, newest, digest, registry.digest(p.image, newest)))
    return changes


def apply(root: Path, changes: list[Change]) -> None:
    for c in changes:
        for loc in c.pin.locations:
            path = root / loc.path
            text = path.read_text()

            def repl(m: re.Match[str]) -> str:
                out = m.group(0)
                base = m.start()
                edits = [(m.span("digest"), c.new_digest)]
                if "tag" in m.re.groupindex:
                    edits.append((m.span("tag"), c.new_tag))
                for (start, end), value in sorted(edits, reverse=True):
                    out = out[: start - base] + value + out[end - base :]
                return out

            path.write_text(re.sub(loc.pattern, repl, text, flags=re.M))


def _short(digest: str) -> str:
    return digest[: len("sha256:") + 12]


def render_summary(changes: list[Change]) -> str:
    rows = ["| Image | Tag | Old digest | New digest | Files |", "| --- | --- | --- | --- | --- |"]
    any_not_built = False
    for c in changes:
        tag = c.new_tag if c.old_tag == c.new_tag else f"{c.old_tag} → {c.new_tag}"
        files = []
        for loc in c.pin.locations:
            label = loc.path
            if not loc.built:
                label = f"{loc.path} (*)"
                any_not_built = True
            if label not in files:
                files.append(label)
        rows.append(
            f"| `{c.pin.image}` | `{tag}` | `{_short(c.old_digest)}` | "
            f"`{_short(c.new_digest)}` | {', '.join(files)} |"
        )
    parts = ["\n".join(rows)]
    if any_not_built:
        parts.append(f"(*) {NOT_BUILT}.")
    parts.append("Check the image builds on this pull request before merging.")
    return "\n\n".join(parts) + "\n"


def render_commit_message(changes: list[Change]) -> str:
    lines = [SUBJECT, ""]
    for c in changes:
        lines.append(
            f"- {c.pin.name}: {c.old_tag}@{_short(c.old_digest)} -> {c.new_tag}@{_short(c.new_digest)}"
        )
    return "\n".join(lines) + "\n"

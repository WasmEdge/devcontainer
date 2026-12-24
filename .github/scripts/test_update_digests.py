#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: Copyright The WasmEdge Authors
"""Run with: python3 -m unittest discover -s .github/scripts"""

import re
import shutil
import tempfile
import unittest
from pathlib import Path

import update_digests as ud

NEW, NEW_ARM = "sha256:" + "1" * 64, "sha256:" + "2" * 64
X86, ARM = "quay.io/pypa/manylinux_2_28_x86_64", "quay.io/pypa/manylinux_2_28_aarch64"


class UpdateDigestsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for f in [*ud.ROOT.glob("Dockerfile.*"), *ud.ROOT.glob("docker-bake.*.hcl")]:
            shutil.copy(f, self.root)
        self.edit(
            r"(manylinux_2_28_(?:x86_64|aarch64):)[0-9.]+-\d+@",
            r"\g<1>2026.12.03-1@",
            "Dockerfile.manylinux_2_28-base",
            "docker-bake.manylinux.hcl",
        )
        # The registry, unchanged by default: (image, tag) -> digest, image -> tags.
        self.digests = {
            (image, ud.current(self.root, image, tag, locs)[0]): ud.current(self.root, image, tag, locs)[1]
            for image, tag, locs in ud.PINS
        }
        self.tags = {X86: ["2026.12.03-1"], ARM: ["2026.12.03-1"]}

    def edit(self, pattern, repl, *files):
        for f in files:
            (self.root / f).write_text(re.sub(pattern, repl, (self.root / f).read_text(), flags=re.M))

    def plan(self):
        return ud.plan(self.root, lambda i, t: self.digests[(i, t)], lambda i: self.tags[i])

    def test_no_updates_when_pins_match(self):
        self.assertEqual(self.plan(), [])

    def test_digest_updates_touch_only_tracked_pins(self):
        def frozen():
            return [
                line
                for f in sorted(self.root.iterdir())
                for line in f.read_text().splitlines()
                if '"20.04"' in line or "wasmedge/wasmedge:" in line
            ]

        before = frozen()
        for key in self.digests:
            if key[0] not in (X86, ARM):
                self.digests[key] = NEW
        updates = self.plan()
        self.assertEqual(
            sorted((u.image, u.new_tag) for u in updates),
            [
                ("docker.io/library/alpine", "3.23"),
                ("docker.io/library/debian", "bookworm"),
                ("docker.io/library/ubuntu", "22.04"),
                ("docker.io/library/ubuntu", "24.04"),
                ("docker.io/tonistiigi/xx", "1.10.0"),
            ],
        )
        ud.apply(self.root, updates)
        text = "".join(f.read_text() for f in self.root.iterdir())
        self.assertEqual(text.count("alpine:${ALPINE_VERSION}@" + NEW), 3)
        self.assertEqual(text.count("tonistiigi/xx:${XX_VERSION}@" + NEW), 2)
        self.assertIn("ARG UBUNTU_DIGEST=" + NEW, text)
        self.assertEqual(frozen(), before)
        self.assertEqual(self.plan(), [])

    def test_manylinux_moves_to_newest_common_tag(self):
        self.tags = {
            X86: ["latest", "2026.12.12-1", "2026.12.11-10", "2026.12.11-9", "2026.12.03-1"],
            ARM: ["latest", "2026.12.11-10", "2026.12.11-9", "2026.12.03-1"],
        }
        self.digests[(X86, "2026.12.11-10")] = NEW
        self.digests[(ARM, "2026.12.11-10")] = NEW_ARM
        updates = self.plan()
        self.assertEqual({(u.image, u.new_tag) for u in updates}, {(X86, "2026.12.11-10"), (ARM, "2026.12.11-10")})
        ud.apply(self.root, updates)
        self.assertIn(X86 + ":2026.12.11-10@" + NEW, (self.root / "Dockerfile.manylinux_2_28-base").read_text())
        self.assertIn(ARM + ":2026.12.11-10@" + NEW_ARM, (self.root / "docker-bake.manylinux.hcl").read_text())

    def test_missing_dated_tags_fail(self):
        self.tags[ARM] = ["latest"]
        with self.assertRaises(SystemExit):
            self.plan()

    def test_unknown_digest_fails(self):
        with open(self.root / "Dockerfile.ubuntu-base", "a") as f:
            f.write("FROM foo:1@sha256:" + "f" * 64 + "\n")
        with self.assertRaises(SystemExit) as ctx:
            self.plan()
        self.assertIn("Dockerfile.ubuntu-base:", str(ctx.exception.code))

    def test_arg_mismatch_fails(self):
        self.edit(r"^ARG ALPINE_VERSION=3\.23$", "ARG ALPINE_VERSION=3.24", "Dockerfile.alpine-base")
        with self.assertRaises(SystemExit):
            self.plan()

    def test_summary_marks_static_files(self):
        update = ud.Update("docker.io/library/debian", "bookworm", "bookworm", "sha256:" + "a" * 64, NEW,
                           ["Dockerfile.debian-static"])
        text = ud.summary([update])
        self.assertIn("| `sha256:aaaaaaaaaaaa` | `sha256:111111111111` | Dockerfile.debian-static (*) |", text)
        self.assertIn("(*) not built here; verified when WasmEdge moves its devcontainer reference.", text)
        self.assertNotIn("(*)", ud.summary([update._replace(files=["docker-bake.ubuntu.hcl"])]))


if __name__ == "__main__":
    unittest.main()

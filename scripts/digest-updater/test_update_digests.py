#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: Copyright The WasmEdge Authors
"""Tests for update_digests.py; run with
python3 -m unittest discover -s scripts/digest-updater -v
"""

import io
import json
import os
import re
import shutil
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import update_digests as ud

REPO = Path(__file__).resolve().parents[2]
NEW = "sha256:" + "1" * 64
NEW_ARM = "sha256:" + "2" * 64
X86 = "quay.io/pypa/manylinux_2_28_x86_64"
ARM = "quay.io/pypa/manylinux_2_28_aarch64"


class FakeRegistry:
    def __init__(self, digests=None, tags=None, default=None, error=None):
        self.digests = digests or {}
        self.tag_lists = tags or {}
        self.default = default
        self.error = error

    def digest(self, image, tag):
        if self.error:
            raise self.error
        if (image, tag) in self.digests:
            return self.digests[(image, tag)]
        if self.default:
            return self.default
        raise KeyError((image, tag))

    def tags(self, image):
        if self.error:
            raise self.error
        return self.tag_lists[image]


def pin(name):
    return next(p for p in ud.PINS if p.name == name)


class RepoCopy(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        for pattern in ("Dockerfile.*", "docker-bake.*.hcl"):
            for f in REPO.glob(pattern):
                shutil.copy(f, self.root / f.name)

    def tearDown(self):
        self._tmp.cleanup()

    def read(self, name):
        return (self.root / name).read_text()

    def write(self, name, text):
        (self.root / name).write_text(text)

    def current_manylinux_tags(self):
        return {
            X86: [ud.find_current(self.root, pin("manylinux_2_28_x86_64"))[0]],
            ARM: [ud.find_current(self.root, pin("manylinux_2_28_aarch64"))[0]],
        }

    def set_manylinux_tag(self, tag):
        for name in ("Dockerfile.manylinux_2_28-base", "docker-bake.manylinux.hcl"):
            text = re.sub(
                r"(manylinux_2_28_(?:x86_64|aarch64):)[0-9.]+-\d+@",
                lambda m: m.group(1) + tag + "@",
                self.read(name),
            )
            self.write(name, text)


class FindCurrentTest(RepoCopy):
    def test_find_current_all_pins(self):
        for p in ud.PINS:
            tag, digest = ud.find_current(self.root, p)
            self.assertRegex(digest, r"^sha256:[0-9a-f]{64}$", p.name)
        self.assertEqual(ud.find_current(self.root, pin("alpine:3.23"))[0], "3.23")
        x86_tag = ud.find_current(self.root, pin("manylinux_2_28_x86_64"))[0]
        arm_tag = ud.find_current(self.root, pin("manylinux_2_28_aarch64"))[0]
        self.assertRegex(x86_tag, ud.DATED_TAG)
        self.assertEqual(x86_tag, arm_tag)

    def test_inconsistent_digest_fails(self):
        text = self.read("Dockerfile.alpine-base")
        digests = re.findall(r"alpine:\$\{ALPINE_VERSION\}@(sha256:[0-9a-f]{64})", text)
        self.assertEqual(len(digests), 2)
        head, sep, tail = text.rpartition(digests[1])
        self.write("Dockerfile.alpine-base", head + "sha256:" + "e" * 64 + tail)
        with self.assertRaises(ud.PinError) as ctx:
            ud.find_current(self.root, pin("alpine:3.23"))
        self.assertIn("alpine:3.23", str(ctx.exception))

    def test_requires_mismatch_fails(self):
        text = self.read("Dockerfile.alpine-base").replace(
            "ARG ALPINE_VERSION=3.23", "ARG ALPINE_VERSION=3.24"
        )
        self.write("Dockerfile.alpine-base", text)
        with self.assertRaises(ud.PinError):
            ud.find_current(self.root, pin("alpine:3.23"))


class CoverageTest(RepoCopy):
    def test_coverage_passes_on_repo(self):
        ud.check_coverage(self.root)

    def test_coverage_fails_on_unknown_digest(self):
        text = self.read("Dockerfile.ubuntu-base")
        self.write("Dockerfile.ubuntu-base", text + "FROM foo:1@sha256:" + "f" * 64 + "\n")
        with self.assertRaises(ud.PinError) as ctx:
            ud.check_coverage(self.root)
        self.assertIn("Dockerfile.ubuntu-base:", str(ctx.exception))


class PlanApplyTest(RepoCopy):
    def test_apply_digest_only(self):
        untouched = {}
        for f in self.root.iterdir():
            untouched[f.name] = [
                line
                for line in f.read_text().splitlines()
                if '"20.04"' in line or "wasmedge/wasmedge:" in line
            ]
        registry = FakeRegistry(default=NEW, tags=self.current_manylinux_tags())
        changes = ud.plan(self.root, registry)
        self.assertEqual(
            sorted(c.pin.name for c in changes),
            sorted(
                [
                    "alpine:3.23",
                    "ubuntu:24.04",
                    "ubuntu:22.04",
                    "debian:bookworm",
                    "tonistiigi/xx:1.10.0",
                ]
            ),
        )
        ud.apply(self.root, changes)
        alpine = self.read("Dockerfile.alpine-base") + self.read("Dockerfile.alpine-static")
        self.assertEqual(alpine.count("alpine:${ALPINE_VERSION}@" + NEW), 3)
        xx = self.read("Dockerfile.alpine-static") + self.read("Dockerfile.debian-static")
        self.assertEqual(xx.count("tonistiigi/xx:${XX_VERSION}@" + NEW), 2)
        self.assertIn("ARG UBUNTU_DIGEST=" + NEW, self.read("Dockerfile.ubuntu-base"))
        for name, lines in untouched.items():
            now = [
                line
                for line in self.read(name).splitlines()
                if '"20.04"' in line or "wasmedge/wasmedge:" in line
            ]
            self.assertEqual(now, lines, name)
        ud.check_coverage(self.root)
        self.assertEqual(ud.plan(self.root, registry), [])

    def test_manylinux_newest_common_tag(self):
        self.set_manylinux_tag("2026.12.03-1")
        registry = FakeRegistry(
            digests={(X86, "2026.12.11-10"): NEW, (ARM, "2026.12.11-10"): NEW_ARM},
            tags={
                X86: ["latest", "2026.12.03-1", "2026.12.11-9", "2026.12.11-10", "2026.12.12-1"],
                ARM: ["2026.12.03-1", "2026.12.11-9", "2026.12.11-10"],
            },
        )
        # Digest-only pins report no change.
        for p in ud.PINS:
            if p.tag is not None:
                registry.digests[(p.image, p.tag)] = ud.find_current(self.root, p)[1]
        changes = {c.pin.name: c for c in ud.plan(self.root, registry)}
        self.assertEqual(set(changes), {"manylinux_2_28_x86_64", "manylinux_2_28_aarch64"})
        self.assertEqual(changes["manylinux_2_28_x86_64"].new_tag, "2026.12.11-10")
        self.assertEqual(changes["manylinux_2_28_x86_64"].new_digest, NEW)
        self.assertEqual(changes["manylinux_2_28_aarch64"].new_tag, "2026.12.11-10")
        self.assertEqual(changes["manylinux_2_28_aarch64"].new_digest, NEW_ARM)
        ud.apply(self.root, list(changes.values()))
        self.assertIn(X86 + ":2026.12.11-10@" + NEW, self.read("Dockerfile.manylinux_2_28-base"))
        self.assertIn(ARM + ":2026.12.11-10@" + NEW_ARM, self.read("docker-bake.manylinux.hcl"))

    def test_manylinux_no_newer_common_tag(self):
        self.set_manylinux_tag("2026.12.11-1")
        registry = FakeRegistry(
            tags={X86: ["2026.12.11-1", "2026.12.12-1"], ARM: ["2026.12.11-1", "2026.12.09-1"]}
        )
        for p in ud.PINS:
            if p.tag is not None:
                registry.digests[(p.image, p.tag)] = ud.find_current(self.root, p)[1]
        self.assertEqual(ud.plan(self.root, registry), [])

    def test_manylinux_empty_tag_list_fails(self):
        registry = FakeRegistry(default=NEW, tags={X86: [], ARM: ["2026.12.11-1"]})
        with self.assertRaises(ud.PinError) as ctx:
            ud.plan(self.root, registry)
        self.assertIn(X86, str(ctx.exception))

    def test_manylinux_no_common_dated_tag_fails(self):
        registry = FakeRegistry(
            default=NEW, tags={X86: ["latest", "2026.12.11-1"], ARM: ["latest", "2026.12.09-1"]}
        )
        with self.assertRaises(ud.PinError):
            ud.plan(self.root, registry)

    def test_registry_error_propagates(self):
        registry = FakeRegistry(error=RuntimeError("registry down"))
        with self.assertRaises(RuntimeError):
            ud.plan(self.root, registry)


class RenderTest(unittest.TestCase):
    def change(self, name, old_tag=None, new_tag=None):
        p = pin(name)
        tag = p.tag or "2026.12.03-1"
        return ud.Change(
            pin=p,
            old_tag=old_tag or tag,
            new_tag=new_tag or tag,
            old_digest="sha256:" + "a" * 64,
            new_digest=NEW,
        )

    def test_summary_marks_not_built(self):
        summary = ud.render_summary([self.change("debian:bookworm")])
        self.assertIn("Dockerfile.debian-static (*)", summary)
        self.assertIn(
            "(*) not built here; verified when WasmEdge moves its devcontainer reference.",
            summary,
        )
        self.assertIn("Check the image builds on this pull request before merging.", summary)
        self.assertIn("sha256:aaaaaaaaaaaa", summary)
        only_built = ud.render_summary([self.change("ubuntu:24.04")])
        self.assertNotIn("(*)", only_built)

    def test_commit_message(self):
        changes = [
            self.change("ubuntu:24.04"),
            self.change("manylinux_2_28_x86_64", "2026.12.03-1", "2026.12.11-1"),
        ]
        lines = ud.render_commit_message(changes).splitlines()
        self.assertEqual(lines[0], "chore(docker): update pinned base-image digests")
        self.assertEqual(lines[1], "")
        bullets = [line for line in lines if line.startswith("- ")]
        self.assertEqual(len(bullets), 2)
        self.assertIn("2026.12.03-1@sha256:aaaaaaaaaaaa -> 2026.12.11-1@sha256:111111111111", bullets[1])


class FakeResponse:
    def __init__(self, body=b"", headers=None):
        self.body = body
        self.headers = headers or {}

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class RecordingOpener:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class HttpRegistryTest(unittest.TestCase):
    def test_manifest_head_sends_index_accept(self):
        opener = RecordingOpener(
            [
                FakeResponse(json.dumps({"token": "tok"}).encode()),
                FakeResponse(headers={"Docker-Content-Digest": NEW}),
            ]
        )
        registry = ud.HttpRegistry(opener)
        self.assertEqual(registry.digest("docker.io/library/alpine", "3.23"), NEW)
        auth, head = opener.requests
        self.assertIn("auth.docker.io/token", auth.full_url)
        self.assertIn("scope=repository:library/alpine:pull", auth.full_url)
        self.assertEqual(head.get_method(), "HEAD")
        self.assertEqual(
            head.full_url, "https://registry-1.docker.io/v2/library/alpine/manifests/3.23"
        )
        self.assertTrue(
            head.get_header("Accept").startswith("application/vnd.oci.image.index.v1+json")
        )
        self.assertEqual(head.get_header("Authorization"), "Bearer tok")

    def test_quay_digest_no_token(self):
        opener = RecordingOpener([FakeResponse(headers={"Docker-Content-Digest": NEW})])
        registry = ud.HttpRegistry(opener)
        self.assertEqual(registry.digest(X86, "2026.12.11-1"), NEW)
        (head,) = opener.requests
        self.assertEqual(
            head.full_url,
            "https://quay.io/v2/pypa/manylinux_2_28_x86_64/manifests/2026.12.11-1",
        )
        self.assertIsNone(head.get_header("Authorization"))

    def test_quay_tags_paginate(self):
        pages = [
            {"tags": [{"name": "latest"}, {"name": "2026.12.11-1"}], "has_additional": True},
            {"tags": [{"name": "2026.12.09-1"}], "has_additional": False},
        ]
        opener = RecordingOpener([FakeResponse(json.dumps(p).encode()) for p in pages])
        registry = ud.HttpRegistry(opener)
        self.assertEqual(registry.tags(X86), ["latest", "2026.12.11-1", "2026.12.09-1"])
        self.assertIn("page=1", opener.requests[0].full_url)
        self.assertIn("page=2", opener.requests[1].full_url)
        self.assertIn("onlyActiveTags=true", opener.requests[0].full_url)

    def test_http_error_raises(self):
        error = urllib.error.HTTPError("https://quay.io", 429, "Too Many Requests", {}, None)
        registry = ud.HttpRegistry(RecordingOpener([error]))
        with self.assertRaises(urllib.error.HTTPError):
            registry.digest(X86, "2026.12.11-1")

    def test_missing_digest_header_raises(self):
        registry = ud.HttpRegistry(RecordingOpener([FakeResponse()]))
        with self.assertRaises(ValueError):
            registry.digest(X86, "2026.12.11-1")


class MainTest(RepoCopy):
    def run_main(self, *args, registry):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(ud, "make_registry", return_value=registry):
            with redirect_stdout(out), redirect_stderr(err):
                code = ud.main(["--root", str(self.root), *args])
        return code, out.getvalue(), err.getvalue()

    def snapshot(self):
        return {f.name: f.read_text() for f in self.root.iterdir()}

    def test_main_dry_run_no_changes(self):
        before = self.snapshot()
        registry = FakeRegistry(default=NEW, tags=self.current_manylinux_tags())
        code, out, _ = self.run_main(registry=registry)
        self.assertEqual(code, 0)
        self.assertIn("ubuntu", out)
        self.assertEqual(self.snapshot(), before)

    def test_main_apply_writes_outputs(self):
        outdir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, outdir)
        summary, message, gh_out = outdir / "s.md", outdir / "m.txt", outdir / "out"
        registry = FakeRegistry(default=NEW, tags=self.current_manylinux_tags())
        with mock.patch.dict(os.environ, {"GITHUB_OUTPUT": str(gh_out)}):
            code, _, _ = self.run_main(
                "--apply",
                "--summary",
                str(summary),
                "--commit-message",
                str(message),
                registry=registry,
            )
        self.assertEqual(code, 0)
        self.assertIn("ARG UBUNTU_DIGEST=" + NEW, self.read("Dockerfile.ubuntu-base"))
        self.assertIn("| Image |", summary.read_text())
        self.assertTrue(message.read_text().startswith(ud.SUBJECT))
        self.assertIn("changed=true", gh_out.read_text())

    def test_main_no_changes_output(self):
        outdir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, outdir)
        registry = FakeRegistry(tags=self.current_manylinux_tags())
        for p in ud.PINS:
            if p.tag is not None:
                registry.digests[(p.image, p.tag)] = ud.find_current(self.root, p)[1]
        with mock.patch.dict(os.environ, {"GITHUB_OUTPUT": str(outdir / "out")}):
            code, out, _ = self.run_main("--summary", str(outdir / "s.md"), registry=registry)
        self.assertEqual(code, 0)
        self.assertIn("No pin updates.", out)
        self.assertFalse((outdir / "s.md").exists())
        self.assertIn("changed=false", (outdir / "out").read_text())

    def test_main_pin_error_exit_1(self):
        text = self.read("Dockerfile.ubuntu-base")
        self.write("Dockerfile.ubuntu-base", text + "FROM foo:1@sha256:" + "f" * 64 + "\n")
        code, _, err = self.run_main(registry=FakeRegistry(default=NEW))
        self.assertEqual(code, 1)
        self.assertIn("Dockerfile.ubuntu-base:", err)


if __name__ == "__main__":
    unittest.main()

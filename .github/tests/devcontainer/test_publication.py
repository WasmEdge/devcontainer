"""Small GHCR publication contract tests."""

import importlib.util
from pathlib import Path
import unittest


MODULE = Path(__file__).resolve().parents[3] / ".github/scripts/devcontainer/publication.py"


def load_module():
    spec = importlib.util.spec_from_file_location("publication", MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.publication = load_module()
        self.source = "a" * 40

    def test_durable_tag_contains_source_run_and_attempt(self):
        self.assertEqual(
            self.publication.durable_tag(self.source, 44964975569, 2),
            "build-" + self.source + "-run-44964975569-attempt-2",
        )

    def test_candidate_tag_uses_pr_merge_sha_run_and_attempt(self):
        self.assertEqual(
            self.publication.candidate_tag(123, self.source, 44964975569, 2),
            "pr-123-" + self.source + "-run-44964975569-attempt-2",
        )

    def test_tags_reject_invalid_identity(self):
        for function, args in (
            (self.publication.durable_tag, ("bad", 1, 1)),
            (self.publication.candidate_tag, (0, self.source, 1, 1)),
            (self.publication.candidate_tag, (123, "bad", 1, 1)),
            (self.publication.durable_tag, (self.source, 0, 1)),
        ):
            with self.assertRaises(ValueError):
                function(*args)

if __name__ == "__main__":
    unittest.main()

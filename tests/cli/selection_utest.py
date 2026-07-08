import unittest
from types import SimpleNamespace

from source.cli.selection import pickContext
from source.helpers.errors import ContextLoadError, ContextNotFoundError


def make_ctxs():
    """Builds the {index: context} shape returned by contextLoader.loadContext."""
    return {
        0: SimpleNamespace(projectName="orders", runId="run-001"),
        1: SimpleNamespace(projectName="billing", runId="run-002"),
        2: SimpleNamespace(projectName="billing", runId="run-003"),
    }


class TestPickContext(unittest.TestCase):
    """
    Guards §2.8: audit/profile can select their context via --project/--run-id
    without an interactive prompt, so they are usable from scripts and CI.
    """

    def setUp(self):
        self.ctxs = make_ctxs()

    def test_no_selector_returns_none_for_prompt_fallback(self):
        self.assertIsNone(pickContext(self.ctxs))

    def test_select_by_run_id(self):
        ctx = pickContext(self.ctxs, run_id="run-002")
        self.assertEqual(ctx.projectName, "billing")

    def test_select_by_unique_project_name(self):
        ctx = pickContext(self.ctxs, project="orders")
        self.assertEqual(ctx.runId, "run-001")

    def test_unknown_run_id_raises(self):
        with self.assertRaises(ContextNotFoundError):
            pickContext(self.ctxs, run_id="run-999")

    def test_unknown_project_raises(self):
        with self.assertRaises(ContextNotFoundError):
            pickContext(self.ctxs, project="nonexistent")

    def test_ambiguous_project_raises_and_lists_run_ids(self):
        with self.assertRaises(ContextLoadError) as cm:
            pickContext(self.ctxs, project="billing")
        self.assertIn("run-002", str(cm.exception))
        self.assertIn("run-003", str(cm.exception))

    def test_run_id_takes_precedence_over_project(self):
        ctx = pickContext(self.ctxs, project="orders", run_id="run-003")
        self.assertEqual(ctx.runId, "run-003")


if __name__ == "__main__":
    unittest.main()

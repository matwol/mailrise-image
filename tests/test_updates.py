"""Exercise the update workflow without GitHub or registry access."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml


class UpdateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / ".github/workflows/updates.yml"
        cls.workflow = yaml.safe_load(path.read_text())
        cls.job = cls.workflow["jobs"]["locks"]

    def test_write_scope(self):
        self.assertEqual(self.workflow["permissions"], {})
        self.assertEqual(set(self.workflow["on" if "on" in self.workflow else True]),
                         {"schedule", "workflow_dispatch"})
        self.assertEqual(self.job["if"], "github.ref == 'refs/heads/main'")
        self.assertEqual(self.job["permissions"], {"contents": "write", "pull-requests": "write"})
        self.assertFalse(self.job["steps"][0]["with"]["persist-credentials"])
        self.assertEqual(self.workflow["jobs"]["upstream"]["permissions"], {"contents": "read"})

    def test_proposal(self):
        for changed, existing, opens in [(0, "", False), (1, "pending", False), (1, "", True)]:
            with self.subTest(changed=changed, existing=existing), tempfile.TemporaryDirectory() as tmp:
                # Shell functions intercept every git and gh invocation.
                stubs = """
                git() {
                    echo "git $*" >> calls
                    if [[ $1 == diff ]]; then return "$CHANGED"; fi
                }
                gh() {
                    echo "gh $*" >> calls
                    if [[ $2 == list ]]; then echo "$EXISTING"; fi
                }
                """
                subprocess.run(
                    ["bash", "-eu", "-c", stubs + self.job["steps"][-1]["run"]],
                    cwd=tmp, check=True, capture_output=True,
                    env=dict(os.environ, GITHUB_RUN_ID="42", GITHUB_RUN_ATTEMPT="1",
                             CHANGED=str(changed), EXISTING=existing),
                )
                calls = (Path(tmp) / "calls").read_text()
                self.assertIn("git add -- requirements.lock requirements-build.lock", calls)
                self.assertEqual("git push origin HEAD:refs/heads/automation/python-42-1" in calls, opens)
                self.assertEqual("gh pr create --base main --head automation/python-42-1" in calls, opens)
                self.assertNotIn("gh pr merge", calls)

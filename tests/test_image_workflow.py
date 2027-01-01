"""Check the workflow's permission boundaries and run its shell gates offline."""

import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml


WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/image.yml"
TRUSTED = (
    "github.ref == 'refs/heads/main' && "
    "(github.event_name == 'push' || github.event_name == 'schedule' || "
    "github.event_name == 'workflow_dispatch')"
)


class ImageWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = yaml.safe_load(WORKFLOW.read_text())
        cls.jobs = cls.workflow["jobs"]

    def test_write_permissions_only_on_trusted_events(self):
        self.assertEqual(self.workflow["permissions"], {})
        self.assertEqual(self.jobs["validate"]["permissions"], {"contents": "read"})
        self.assertEqual(self.jobs["validation-gate"]["permissions"], {})
        self.assertEqual(self.jobs["publish"]["if"], TRUSTED)
        upload = self.jobs["publish-scan-results"]
        self.assertEqual(upload["if"], "!cancelled() && " + TRUSTED)
        self.assertEqual(upload["permissions"], {"contents": "read", "security-events": "write"})

    def test_compose_checks_local_image_on_both_architectures(self):
        steps = self.jobs["validate"]["steps"]
        compose, = [s for s in steps if "tests/compose.py" in s.get("run", "")]
        self.assertEqual(compose["run"], 'python3 tests/compose.py "$LOCAL_IMAGE"')
        self.assertNotIn("if", compose)
        self.assertFalse(compose.get("continue-on-error"))
        build = next(s for s in steps if "docker build " in s.get("run", ""))
        save = next(s for s in steps if "docker save " in s.get("run", ""))
        self.assertLess(steps.index(build), steps.index(compose))
        self.assertLess(steps.index(compose), steps.index(save))

    def test_scan_failures_block_publication_but_keep_reports(self):
        validate = self.jobs["validate"]
        self.assertFalse(validate.get("continue-on-error"))
        self.assertFalse(validate["strategy"]["fail-fast"])
        self.assertEqual(validate["strategy"]["matrix"]["include"], [
            {"arch": "amd64", "runner": "ubuntu-24.04"},
            {"arch": "arm64", "runner": "ubuntu-24.04-arm"},
        ])
        steps = validate["steps"]
        scans = [s for s in steps if s.get("with", {}).get("format") == "sarif"]
        self.assertEqual([s["with"].get("scan-type", "image") for s in scans], ["image", "config"])
        save = next(s for s in steps if s.get("with", {}).get("name") == "trivy-${{ matrix.arch }}")
        self.assertEqual(save["if"], "!cancelled() && steps.image-scan.outcome != 'skipped' && " + TRUSTED)
        for scan in scans:
            self.assertLess(steps.index(scan), steps.index(save))
            self.assertFalse(scan.get("continue-on-error"))
            inputs = scan["with"]
            self.assertEqual(inputs["exit-code"], "1")
            self.assertEqual(inputs["severity"], "HIGH,CRITICAL")
            self.assertEqual(inputs["limit-severities-for-sarif"], "true")
            self.assertNotIn("trivyignores", inputs)
            self.assertIn(inputs["output"], save["with"]["path"].splitlines())

        upload = self.jobs["publish-scan-results"]
        self.assertEqual(upload["needs"], "validate")
        download, image, config = upload["steps"]
        self.assertEqual(download["with"]["name"], save["with"]["name"])
        for step in (image, config):
            self.assertIn(step["with"]["sarif_file"], save["with"]["path"])

    def test_only_successful_validation_opens_gate(self):
        gate = self.jobs["validation-gate"]
        self.assertEqual(gate["name"], "Validate image")
        self.assertEqual(gate["needs"], "validate")
        self.assertEqual(gate["if"], "always()")
        self.assertEqual(self.jobs["publish"]["needs"], "validation-gate")
        step, = gate["steps"]
        self.assertEqual(step["env"]["VALIDATION_RESULT"], "${{ needs.validate.result }}")
        # A blocking finding and a scanner error both produce a failed job.
        for result in ("success", "failure", "skipped", "cancelled", ""):
            with self.subTest(result=result):
                run = subprocess.run(
                    ["/bin/bash", "-ec", step["run"]], env={"VALIDATION_RESULT": result},
                    capture_output=True,
                )
                self.assertEqual(run.returncode == 0, result == "success")

    def test_stable_promotion(self):
        script = self.jobs["publish"]["steps"][-1]["run"]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            # No real tools or credentials in the subprocess environment.
            for name, body in {
                "gh": """[[ "$*" == "api repos/test/repo/git/ref/heads/main --jq .object.sha" ]] || exit 2
echo "$HEAD_SHA"
exit "$API_STATUS"
""",
                "docker": 'echo "$*"',
            }.items():
                tool = root / name
                tool.write_text("#!/bin/bash\n" + body + "\n")
                tool.chmod(0o700)
            for current in ("a" * 40, "a" * 64):
                for head, status, expected in [
                    (current, 0, "promote"), ("b" * len(current), 0, "skip"),
                    (current, 1, "fail"), ("", 0, "fail"), ("null", 0, "fail"),
                    ("b" * (len(current) + 1), 0, "fail"),
                ]:
                    with self.subTest(current=current, head=head, status=status):
                        run = subprocess.run(
                            ["/bin/bash", "-ec", script], capture_output=True, text=True,
                            env={
                                "PATH": directory, "GITHUB_REPOSITORY": "test/repo",
                                "GITHUB_SHA": current, "GITHUB_STEP_SUMMARY": str(root / "summary"),
                                "HEAD_SHA": head, "API_STATUS": str(status),
                                "IMAGE": "test", "INDEX_DIGEST": "digest",
                            },
                        )
                        self.assertEqual(run.returncode == 0, expected != "fail", run.stderr)
                        command = "buildx imagetools create --tag test:stable test@digest\n"
                        self.assertEqual(run.stdout, command if expected == "promote" else "")

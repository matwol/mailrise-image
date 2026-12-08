import contextlib
import io
import unittest

from check_required_checks import check_requirements


class RequiredChecksTests(unittest.TestCase):
    def test_required_check_must_exist_from_expected_app_and_finish(self):
        rules = [{
            "type": "required_status_checks",
            "parameters": {
                "required_status_checks": [{"context": "Validate image", "integration_id": 15368}]
            },
        }]

        def result(name, app_id, status, conclusion):
            check = {
                "name": name, "app": {"id": app_id},
                "status": status, "conclusion": conclusion,
            }
            with contextlib.redirect_stdout(io.StringIO()):
                return check_requirements(rules, [check])

        self.assertTrue(result("Validate image", 15368, "completed", "success"))
        self.assertFalse(result("Validate image (amd64)", 15368, "completed", "success"))
        self.assertFalse(result("Validate image", 42, "completed", "success"))
        self.assertFalse(result("Validate image", 15368, "in_progress", None))
        self.assertFalse(result("Validate image", 15368, "completed", "failure"))

    def test_no_required_checks_is_reported(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertFalse(check_requirements([], []))


if __name__ == "__main__":
    unittest.main()

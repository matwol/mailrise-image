# Contributing

Issues and pull requests are welcome. For security vulnerabilities, use the
private process in [SECURITY.md](./SECURITY.md) instead of a public issue.

For code or workflow changes:

1. Keep changes focused and preserve the current image tags, runtime behavior
   and supported architectures (`linux/amd64` and `linux/arm64`).
2. Pin external GitHub Actions to full commit SHAs and include the corresponding
   release version in a comment.
3. Keep the build free of long-lived credentials and do not put secrets in
   commits, logs, test fixtures or images.
4. Run the checks relevant to the change. For container or runtime changes:

   ```sh
   docker build --pull --no-cache -t mailrise:test .
   python3 tests/smoke.py mailrise:test
   trivy image --severity HIGH,CRITICAL --exit-code 1 mailrise:test
   ```

   Run these checks on both architectures when possible; CI validates each on a
   native runner. Podman can be used by substituting `podman` for `docker` and
   setting `CONTAINER_ENGINE=podman` for the smoke test. The tests require OpenSSL.
5. Explain any security finding that must be accepted temporarily; do not add
   broad scanner exceptions or automatic dependency merging.

Pull requests targeting `main` are checked by the image validation,
dependency-review and workflow-security workflows. Since this is a
single-maintainer project, independent review is not guaranteed.

The `Validate image` required check is a stable gate: it succeeds only after
both architecture validation jobs succeed. Keep this name and its dependency
on the full validation matrix when changing the workflow.

If a pull request is waiting for a required check, compare its check runs with
the base branch's active rulesets:

```sh
python3 tests/check_required_checks.py <pull-request-number>
```

The diagnostic uses the public GitHub API and exits nonzero for missing,
unfinished or failing checks. It checks active rulesets and check runs, not
legacy branch protection or commit statuses. Run it after workflows have been
created, and inspect the pull request for other merge requirements. If a
required check was renamed, restore its stable name or update the GitHub
ruleset to require the replacement checks; do not remove validation coverage.

Run the diagnostic and image workflow tests with Python 3, PyYAML and Bash.
The promotion tests use local substitutes for GitHub CLI and Docker.

```sh
python3 -m unittest discover -s tests
```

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
   python3 tests/compose.py mailrise:test
   trivy image --severity HIGH,CRITICAL --exit-code 1 mailrise:test
   ```

   Run these checks on both architectures when possible; CI validates each on a
   native runner. Podman can be used by substituting `podman` for `docker` and
   setting `CONTAINER_ENGINE=podman` for both Python tests. Install OpenSSL
   and Docker Compose or a Podman Compose provider. The [deployment test](examples/README.md#test-without-discord)
   uses temporary credentials and a local HTTP receiver.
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

## Python updates

Keep `requirements.txt` aligned with Mailrise's `setup.cfg` and the local
Apprise range. Keep `requirements-build.txt` aligned with the upstream
`pyproject.toml` build requirements. Regenerate both locks from the repo root.

```sh
scripts/update-locks
git diff -- requirements.lock requirements-build.lock
```

Set `CONTAINER_ENGINE=podman` for Podman. The script builds the Dockerfile's
`tools` stage, then downloads wheels from PyPI for both Alpine targets using
that stage's Python and pip. It requires identical package versions across
targets and records SHA-256 for each selected wheel. Platform selection
doesn't emulate the target CPU. Native validation still matters for platform
markers, imports and binary compatibility.

The Sunday workflow runs the same command on `main`. It leaves an open
update PR untouched. Enable **Allow GitHub Actions to create and approve
pull requests** in repository Actions settings. The workflow only creates PRs.
For [token-created PRs](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow),
a maintainer with write access must approve the workflow runs. Review all
changed packages, including build tools and transitive dependencies. Check
wheel hashes against the intended PyPI releases. Investigate changed hashes
for unchanged versions. Hashes protect subsequent installs, but cannot
establish trust in the initial download.

For an urgent fix, adjust the input constraints if necessary and run
`scripts/update-locks --urgent` to skip the seven-day upload cooldown for
both locks. Review the entire diff, explain the exception in the PR and
keep the usual native checks and scans. A scheduled rebuild alone cannot
update locked wheels.

After a clean build, run these checks alongside the smoke test and scan.

```sh
docker run --rm -i --network none --entrypoint python mailrise:test \
  -c "$(cat tests/check_packages.py)" < requirements.lock
tests/reject-bad-hash.sh
```

The second check uses a temporary build context with invalid runtime hashes
and requires a pip hash error. The build uses Alpine's pip to install locked
wheels into separate environments. With automatic build isolation disabled,
the build environment must provide all of Mailrise's build requirements.
The local wheel build and install use `--no-index --no-deps`. The final
`pip check` verifies the installed dependency metadata.

## Mailrise source review

Run `scripts/check-upstream` to compare upstream main, the first GitHub tag
and the current PyPI release with [the reviewed snapshot](.github/mailrise-upstream.txt).
The weekly job fails on changes. Compare the pinned revision with upstream,
review release notes and inspect changes in packaging, routing, authentication
and SMTP handling. Update the snapshot in a reviewed PR even if the decision
is to keep the current pin. Record why in the PR.

When advancing the pin, verify the upstream commit and archive SHA-256.
Update the Dockerfile URL, checksum, revision label, package version and
the expected Mailrise version in `tests/check_packages.py`. Regenerate both
locks. Try dropping each patch in order and run the relevant checks.

| Patch | Evidence needed to retire it |
| --- | --- |
| auth-failure | Bad credentials fail cleanly and a valid retry succeeds. |
| apprise-v2 | Apprise 2 routing, attachment cleanup and error handling work upstream. |
| delivery-privacy | Mixed recipients, partial failures and log redaction pass the smoke tests. |
| wheel-config | The locked backend builds a Python 3 wheel without the obsolete universal setting. |

Inspect patch offsets and fuzz. Remove obsolete patch files and their
Dockerfile steps. Run clean builds, package checks, smoke tests and scans
on both native architectures before merging.

# Security policy

## Supported image

Only the latest image published as `stable` is maintained. Unique
`sha-<commit>-<run>-<attempt>` tags identify published builds for traceability,
but the workflow does not enforce tag immutability. Use a published image
digest for an immutable reference. Older builds are not separately supported;
images based on older Mailrise source revisions do not receive independent
security updates.

## Reporting a vulnerability

Please report suspected vulnerabilities privately through
[GitHub's private vulnerability reporting](https://github.com/matwol/mailrise-image/security/advisories/new).
Do not open a public issue containing exploit details before a fix or disclosure
plan is coordinated. If private reporting is unavailable, contact the
repository maintainer through GitHub and request a private channel.

## Handling and updates

Reports will be assessed for impact to the container image and its build and
publishing workflows. The maintainer will coordinate investigation, remediation
and disclosure with the reporter. No fixed response time or support guarantee
is promised.

The image is rebuilt weekly to pick up current Alpine package and Python
dependency releases. CI fails on high or critical Trivy image findings except
for the time-limited, package-specific exceptions in
[`.trivyignore.yaml`](./.trivyignore.yaml). The validation job also reports
unfiltered image findings.
The Alpine base digest, Mailrise source commit and dependency constraints are
updated separately through review. A new `stable` image is published after the
validation workflow succeeds on `main`.

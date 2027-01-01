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

Weekly rebuilds pick up Alpine package updates. Python dependencies stay
locked until a reviewed update merges. For urgent fixes, follow the
[lock update procedure](CONTRIBUTING.md#python-updates). High or critical
Trivy image or configuration findings and scan errors block publication.
There are no active exceptions. For any future exception, document the
affected package versions, risk and expiry in the review and set a reminder
to reassess before expiry.

The Alpine base digest, Mailrise source commit and dependency constraints are
updated separately through review. After validation and attestation, the
workflow promotes the image to `stable` only if the GitHub API still reports
the build commit as the tip of `main`.

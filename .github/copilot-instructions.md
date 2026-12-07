# Copilot instructions

This repository builds and distributes security-conscious Mailrise container
images. Apply these requirements to all code, documentation and workflow
changes.

## Security and supply chain

- Apply least privilege to runtime processes and GitHub Actions. Keep the
  container running as a non-root user.
- Pin external GitHub Actions to verified, full-length commit SHAs. Do not add
  hardcoded credentials or long-lived authentication tokens.
- Never grant publishing permissions to untrusted pull request workflows.
  Publish only container artifacts that have passed validation.
- Preserve upstream source integrity verification and automated security
  scanning and scheduled rebuilds.
- Prefer reproducible, verifiable build inputs while keeping security updates
  timely. Use minimal runtime images and mature dependencies.
- Treat changes to workflows, dependencies, Dockerfiles, artifact publishing
  and authentication as security-sensitive. Do not bypass security controls
  merely to make a build succeed.

## Compatibility and verification

- Preserve Docker and Podman compatibility.
- Verify security-relevant technical assumptions against official
  documentation. Never fabricate dependency versions, checksums, image digests
  or test results.
- Update relevant documentation and tests when behavior changes. Run the
  narrowest relevant checks and report what was and was not validated.
- Document security-relevant architectural decisions. Explicitly report
  unresolved security risks and validation limitations.
- Keep changes focused; avoid unnecessary complexity and unrelated
  modifications.

See [CONTRIBUTING.md](../CONTRIBUTING.md) for contributor checks and
[SECURITY.md](../SECURITY.md) for vulnerability reporting and image support.

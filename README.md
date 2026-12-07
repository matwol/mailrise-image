# Mailrise image

This repository builds [Mailrise](https://github.com/YoRyan/mailrise), an SMTP
gateway for [Apprise](https://github.com/caronc/apprise), including Discord
support. The build downloads Mailrise source at a fixed commit and verifies its
SHA-256 archive checksum before applying the repository's compatibility and
error-handling patches. The upstream source is MIT-licensed; its license is
included in the image at `/usr/share/licenses/mailrise/LICENSE.txt`. The
repository does not assign a new license to its original packaging and test
files; see the scope note in [LICENSE](./LICENSE).

Apprise is restricted to 2.x and tracked in `requirements.txt`. Apprise 2
changes some URL options and notification behavior; review its
[breaking changes](https://github.com/caronc/apprise/releases/tag/v2.0.0)
before upgrading an existing deployment. Other Python runtime dependencies
come from the dependency metadata of the pinned Mailrise source archive.

## Builds and image tags

Pull requests targeting `main` and pushes to `main` build the image, lint the
Dockerfile, run the SMTP smoke tests, scan for high and critical vulnerabilities,
and scan the container configuration. Weekly scheduled and manual runs are
preserved. Only successful runs on `main` publish; pull requests and manual
runs against other refs cannot publish or access GHCR write credentials.

The publishing job downloads and verifies the checksum of the exact image
archive that passed validation; it does not rebuild the image. Each publish
creates a unique `sha-<commit>-<run>-<attempt>` tag and updates `stable`.
These tags identify builds but are not protected from overwrites by the
workflow; the published image digest is the immutable identifier.
Images are currently built for the GitHub-hosted runner's native
`linux/amd64` platform; no additional architectures are advertised.

Alpine 3.25 is pinned to its verified multi-platform manifest digest. Dependabot
checks the digest weekly, while `apk upgrade` and the scheduled build keep
Alpine packages current. This separates base-image root filesystem updates
(Dependabot PRs) from package security updates (scheduled rebuilds). The
Mailrise source revision remains fixed until deliberately reviewed and updated.
The Apprise range is updated through Dependabot; dependencies declared only in
the upstream Mailrise source archive are not independently described by a
local lockfile. They are resolved on each fresh build and covered by the image
vulnerability scan. The upstream archive itself is SHA-256 verified; Python
package downloads are not installed with `pip --require-hashes`, because the
complete transitive dependency set is declared by that upstream source and is
not maintained here as a hash-locked file. This favors fresh security updates
over byte-for-byte dependency reproducibility.

## Image security and verification

High and critical Trivy image vulnerabilities and high and critical container
configuration findings fail image validation. Dependency Review blocks
dependency changes introducing moderate or worse known vulnerabilities.
Zizmor fails on medium-or-higher severity findings with medium-or-higher
confidence on pull requests and default-branch runs;
OpenSSF Scorecard runs on default-branch pushes and weekly. Trivy and Scorecard
publish SARIF results to GitHub code scanning where available.
On trusted runs, Trivy is rerun against the same validated image archive in a
separate job solely to upload image and configuration SARIF; that job alone has
code-scanning write permission.

The trusted publication job produces GitHub build-provenance and CycloneDX SBOM
attestations for the immutable image digest, using GitHub's short-lived
attestation signing. The SBOM is generated from the validated image and is
available in the registry-backed attestation. No separate Cosign signing key
is used. The workflow does not claim a SLSA conformance level.

To verify provenance for a published image with GitHub CLI:

```sh
docker pull ghcr.io/matwol/mailrise-image:stable
gh attestation verify \
  oci://ghcr.io/matwol/mailrise-image:stable \
  -R matwol/mailrise-image
```

The command verifies the digest referenced by the tag. For reproducible
deployment and rollback, resolve a tag to its digest and deploy that reference:

```sh
docker pull ghcr.io/matwol/mailrise-image:stable
docker image inspect ghcr.io/matwol/mailrise-image:stable \
  --format='{{index .RepoDigests 0}}'
```

The immutable digest is also shown in the publication workflow summary. Verify
the SBOM for the image reference with the CycloneDX predicate type
`https://cyclonedx.org/bom`:

```sh
gh attestation verify \
  oci://ghcr.io/matwol/mailrise-image:stable \
  -R matwol/mailrise-image \
  --predicate-type https://cyclonedx.org/bom \
  --format json
```

## Runtime

The image runs as UID/GID `10001:10001`; its configuration and mounted secrets
must be readable by that user. Mailrise needs writable `/tmp` for attachments.
For example, replace the configuration path below with an absolute path to a
Mailrise configuration:

```sh
docker run --rm \
  --read-only \
  --tmpfs /tmp:rw,noexec,nosuid,nodev,mode=1777 \
  --cap-drop=ALL \
  --security-opt=no-new-privileges \
  --mount type=bind,src=/absolute/path/mailrise.conf,dst=/etc/mailrise.conf,readonly \
  -p 127.0.0.1:8025:8025 \
  ghcr.io/matwol/mailrise-image:stable
```

Size the tmpfs and container memory limits for expected messages. Mount TLS
certificates and secrets read-only as needed, and ensure UID/GID `10001:10001`
can read them. Configure Mailrise to listen on the container interface, require
SMTP authentication and TLS, and expose the port beyond localhost only to
trusted clients. Do not put a Discord webhook, SMTP password, TLS key or
Cloudflare token in this repository or image.

Local checks require Docker or Podman and the OpenSSL command-line tool
(substitute `podman` for `docker` and set `CONTAINER_ENGINE=podman`):

```sh
docker build --pull --no-cache -t mailrise:test .
python3 tests/smoke.py mailrise:test
trivy image --severity HIGH,CRITICAL --exit-code 1 mailrise:test
```

The smoke test also runs the container with a read-only root filesystem, no
capabilities, `no-new-privileges`, and a restricted temporary filesystem.
A successful SMTP submission is not proof of notification delivery. When
delivery partially succeeds, an SMTP retry can duplicate notifications that
were already delivered.

Only the latest `stable` image is maintained; older unique tags identify their
builds and can be used for rollback while they remain available, but are not
separately supported.
Security reports and contribution guidance are in [SECURITY.md](./SECURITY.md)
and [CONTRIBUTING.md](./CONTRIBUTING.md).

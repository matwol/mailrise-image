# Mailrise image

This image runs [Mailrise](https://github.com/YoRyan/mailrise), an SMTP gateway
for [Apprise](https://github.com/caronc/apprise) notifications, including
Discord. The build downloads Mailrise at a fixed commit, checks the archive's
SHA-256 checksum, and applies local compatibility and error-handling patches.

Mailrise is MIT-licensed. Its license is included in the image at
`/usr/share/licenses/mailrise/LICENSE.txt`. See [LICENSE](./LICENSE) for the
scope of this repository's packaging and test files.

The image uses Apprise 2.x, as specified in `requirements.txt`. Apprise 2
changes some URL options and notification behavior, so check its
[breaking changes](https://github.com/caronc/apprise/releases/tag/v2.0.0)
before upgrading. Other Python dependencies come from Mailrise's dependency
metadata.

## Builds and image tags

CI builds and tests `linux/amd64` and `linux/arm64` images on native runners.
It lints the Dockerfile, runs SMTP smoke tests, and scans the images and
container configuration. Builds run on pushes, pull requests to `main`, a
weekly schedule, and manual dispatch.

Only successful runs on `main` can publish. Pull requests and manual runs on
other refs cannot publish or access GHCR write credentials. Both architectures
must pass validation. The publishing job checks the image archive checksums and
publishes those images without rebuilding them.

Each publish creates a `sha-<commit>-<run>-<attempt>` tag. After attestation,
the workflow checks the current `main` SHA before moving `stable`. It skips
promotion for a stale revision and fails if the lookup fails. A push can still
land between the check and the registry update. Use the multi-platform digest
for an immutable reference.
Docker and Podman select the matching architecture automatically.

Dependabot checks the Alpine manifest digest and GitHub Actions weekly.
Scheduled builds pick up Alpine package updates through `apk upgrade`.
Python package updates go through a separate weekly pull request when
the wheel hashes or versions change.

The build checks the Mailrise archive checksum and installs only wheels
from [the runtime lock](requirements.lock) and [the build lock](requirements-build.lock)
with pip hash checking. It builds patched Mailrise in a separate environment
and installs its wheel without fetching dependencies. CI checks the final
Python package list on both architectures.

Alpine packages, including Python and the builder's pip, can change between
builds. Build timestamps and generated files can also differ. Use the image
digest when you need the exact same image. See [Contributing](CONTRIBUTING.md#python-updates)
for lock regeneration, urgent fixes and Mailrise source review.

## Image security and verification

Trivy fails validation on high or critical image vulnerabilities and container
configuration findings. No package exceptions are active. Scanner errors also
block publication. Dependency Review blocks changes that introduce known
vulnerabilities of moderate severity or higher. Zizmor checks pull requests
and default-branch runs, failing on findings with medium-or-higher severity
and confidence. OpenSSF Scorecard runs on default-branch pushes and weekly.

On trusted `main` runs, validation saves Trivy SARIF reports for one day,
including reports with blocking findings. A separate job uploads the reports
to GitHub code scanning without rebuilding or rescanning the images. Only
that job in the image workflow can write security events. Pull requests
show blocking findings in the validation logs. Scorecard also uploads SARIF
where available.

The publication job creates a GitHub provenance attestation for the
multi-platform digest and a CycloneDX SBOM attestation for each platform digest.
Each SBOM comes from the corresponding validated image. Attestations are stored
in the registry and use GitHub's short-lived signing; there is no separate
Cosign key. The workflow does not claim a SLSA conformance level.

To verify provenance for a published image with GitHub CLI:

```sh
gh attestation verify \
  oci://ghcr.io/matwol/mailrise-image:stable \
  -R matwol/mailrise-image
```

This verifies the digest referenced by the tag. To deploy or roll back to an
immutable image, look up the digest and use it instead of the tag:

```sh
docker buildx imagetools inspect ghcr.io/matwol/mailrise-image:stable
```

The publication workflow summary also shows the multi-platform digest. To
verify the ARM64 SBOM, get its platform digest from the manifest list:

```sh
IMAGE=ghcr.io/matwol/mailrise-image
ARM64_DIGEST="$(docker buildx imagetools inspect --raw "$IMAGE:stable" |
  jq -er '.manifests[] | select(.platform.os == "linux" and .platform.architecture == "arm64") | .digest')"
gh attestation verify \
  "oci://$IMAGE@$ARM64_DIGEST" \
  -R matwol/mailrise-image \
  --predicate-type https://cyclonedx.org/bom \
  --format json
```

## Runtime

See the [Compose deployment](examples/README.md) for a [service definition](examples/compose.yaml),
[Mailrise configuration](examples/mailrise.conf.example) and optional SMTP readiness check.

The image runs as UID/GID `10001:10001`. Make the configuration and mounted
secrets readable by that user. Mailrise also needs a writable `/tmp` for
attachments.

Replace the configuration path in this example with an absolute path:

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

Size the tmpfs and memory limits for the messages you expect. Mount TLS
certificates and secrets read-only. Configure Mailrise to listen on the
container interface and require SMTP authentication and TLS. If you expose the
port beyond localhost, restrict access to trusted clients. Keep Discord
webhooks, SMTP passwords, TLS keys and Cloudflare tokens out of the repository
and image.

### Delivery and logs

The built-in YAML router now returns SMTP 550 at `RCPT TO` for addresses
that match no configured destination. Previously it silently skipped them.
Wildcard patterns and notification suffixes still work. If the client
continues with `DATA`, Mailrise delivers to the accepted recipients only.
Custom routers can still use the full message to decide where to send it.

Mailrise returns 554 for malformed MIME such as a multipart message with
no boundary. A routing or notification failure returns 450. Delivery can
succeed at one destination before another fails. Retrying the whole message
can duplicate notifications at destinations that already received it.
Even a successful SMTP reply cannot guarantee downstream delivery.

By default, delivery warnings include error categories, recipient counts
and message sizes in bytes. Use `-v` for routine message counts and sizes.
Both modes suppress dependency logs because they can contain SMTP addresses
and webhook URLs. Treat `-vv` debug output as sensitive. Custom Python routers
and authenticators are responsible for their own logging.

### Local checks

Local checks require Docker or Podman and the OpenSSL command-line tool
(substitute `podman` for `docker` and set `CONTAINER_ENGINE=podman`):

```sh
docker build --pull --no-cache -t mailrise:test .
python3 tests/smoke.py mailrise:test
trivy image --severity HIGH,CRITICAL --exit-code 1 mailrise:test
```

The smoke test runs the container with a read-only root filesystem, no
capabilities, `no-new-privileges` and a restricted temporary filesystem.

Only the latest `stable` image is maintained. Older unique tags can be used for
rollback while available, but are not separately supported.

See [SECURITY.md](./SECURITY.md) for security reports and
[CONTRIBUTING.md](./CONTRIBUTING.md) for contribution guidance.

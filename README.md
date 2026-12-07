# Mailrise image

This repository builds [Mailrise](https://github.com/YoRyan/mailrise), an SMTP
gateway for [Apprise](https://github.com/caronc/apprise), including Discord
support. The source revision and archive checksum are pinned in the Dockerfile.
Apprise is restricted to 2.x. The image patches Mailrise for Apprise 2
compatibility, notification error handling, and SMTP authentication failures.
It also removes Mailrise's deprecated universal wheel setting at build time.
Apprise 2 changes some URL options and notification behavior; review its
[breaking changes](https://github.com/caronc/apprise/releases/tag/v2.0.0)
before upgrading an existing deployment.

GitHub Actions lints the Dockerfile, rebuilds weekly with fresh Alpine packages
and Python dependencies, and tests SMTP STARTTLS, authentication, local
notification routing and failures, and Discord payloads and attachments
without contacting Discord. It fails on high or critical Trivy findings.
Only passing builds on `main`, scheduled runs, and manual runs publish to
`ghcr.io/matwol/mailrise-image`. Pull requests do not publish. Each build has a
unique `sha-<commit>-<run>-<attempt>` tag; `stable` points to the latest
passing build.

Rebuilding does not update the pinned Mailrise source revision or the Alpine
release series. Review and update those separately. Scheduled workflows can be
disabled by GitHub after repository inactivity; monitor workflow and image
freshness externally. A successful SMTP submission is not proof of delivery.
When delivery partially succeeds, an SMTP retry can duplicate notifications
that were already delivered.

The GitHub package may need to be made public in its package settings after the
first publish. The image runs as UID/GID `10001:10001`; its configuration and
mounted secrets must be readable by that user. No Discord webhook, SMTP
password, TLS key or Cloudflare token
belongs in this repository or image. Deployment, certificate issuance and
renewal, image verification, rollback, and production monitoring are managed
separately.

Local checks require Docker or Podman and the OpenSSL command-line tool
(substitute `podman` for `docker` and set `CONTAINER_ENGINE=podman` for the
smoke test):

```sh
docker build --pull --no-cache -t mailrise:test .
python3 tests/smoke.py mailrise:test
trivy image --severity HIGH,CRITICAL --exit-code 1 mailrise:test
```

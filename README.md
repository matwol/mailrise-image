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

## Hardened runtime

The container engine must enforce runtime restrictions; the image cannot set
them itself. For example, replace the configuration path below with an absolute
path to a Mailrise configuration:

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

Mailrise needs writable `/tmp` for attachments; size the tmpfs and container
memory limits for expected messages. Mount TLS certificates and secrets
read-only as needed, and ensure UID/GID `10001:10001` can read them. Configure
Mailrise to listen on the container interface, require SMTP authentication and
TLS, and expose the port beyond localhost only to trusted clients.
The smoke test runs with these restrictions and checks attachment handling.

Local checks require Docker or Podman and the OpenSSL command-line tool
(substitute `podman` for `docker` and set `CONTAINER_ENGINE=podman` for the
smoke test):

```sh
docker build --pull --no-cache -t mailrise:test .
python3 tests/smoke.py mailrise:test
trivy image --severity HIGH,CRITICAL --exit-code 1 mailrise:test
```

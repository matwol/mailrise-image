# Mailrise with Docker Compose or Podman Compose

This example requires STARTTLS and SMTP authentication on `127.0.0.1:8025` and routes
mail for `alerts@mailrise.xyz` to one Discord webhook. The SMTP account is
`alerts`. Only the host needs access to the published port. Other containers
on the Compose network can reach the listener directly.

## Prepare the files

From the repository root, copy the example to a new private directory on
a Linux host. Keep live credentials outside the checkout.

```sh
umask 077
mkdir "$HOME/mailrise"
cp examples/compose.yaml examples/ready.py "$HOME/mailrise/"
mkdir "$HOME/mailrise/secrets"
cp examples/mailrise.conf.example "$HOME/mailrise/secrets/mailrise.conf"
cd "$HOME/mailrise"
chmod 644 ready.py
```

Edit the copied [configuration](mailrise.conf.example) at
`$HOME/mailrise/secrets/mailrise.conf`. Replace the password with a unique
random value (for example, generate one with `openssl rand -hex 32`).
Replace both placeholders in `discord://WEBHOOK_ID/WEBHOOK_TOKEN` with
the ID and token from the end of the Discord webhook URL. Keep the quotes.
Treat the entire URL as a secret.

Put the PEM certificate chain in `secrets/cert.pem` and its matching
unencrypted private key in `secrets/key.pem`. Use a certificate valid for
the name clients connect to, such as `localhost` for local testing.
Configure clients to trust its issuer and verify the name.

The container runs as UID and GID 10001. Give its mapped group read access
and directory traversal. With default rootless Podman mappings, run

```sh
podman unshare chgrp -R 10001 secrets
chmod 750 secrets
chmod 640 secrets/*
```

For rootful Docker without user namespace remapping, substitute
`sudo chgrp -R 10001 secrets` for the first command. Check that the host
group has no unintended members. For other mappings, use the host group
corresponding to container GID 10001. See [Podman user namespaces](https://docs.podman.io/en/latest/markdown/podman-unshare.1.html).
Both bind mounts are read-only. The [Z option](https://docs.docker.com/engine/storage/bind-mounts/#configure-the-selinux-label)
can change SELinux labels on the host. Use dedicated copies.

## Start and check the listener

Run these commands in `$HOME/mailrise`. Substitute `podman compose` with
a Compose provider installed for Podman. Set `MAILRISE_IMAGE` to a verified
digest reference to pin the deployment. The default is the moving `stable` tag.

```sh
docker compose up -d
docker compose ps -a
docker compose exec -T mailrise python /ready.py
```

The optional [probe](ready.py) exits zero after a successful SMTP exchange.
It reads the internal port and TLS mode from the mounted configuration,
negotiates STARTTLS for either STARTTLS mode, uses implicit TLS for
`onconnect` and plaintext for `off`. It trusts the mounted certificate on
loopback and skips hostname matching. It checks neither authentication nor
delivery. Send a test message from an authenticated client and confirm
receipt in Discord. If startup fails, check `docker compose logs mailrise`,
file permissions, certificate pairing and YAML syntax. Treat logs as sensitive.

Keep the listener reachable on container loopback. If you change its port,
update the container side of the port mapping too. Recreate the service
after changing secrets or configuration. To omit readiness checks, remove
the healthcheck and the `ready.py` mount. Stop with `docker compose down`.

## Size the limits

The read-only service drops all capabilities and prevents privilege gain.
Its writable `/tmp` has a 64 MiB ceiling and disables execution, device
nodes and set-ID bits. Budget for decoded attachments across concurrent
messages. The 256 MiB memory limit must also accommodate tmpfs usage,
the Python process, encoded mail and decoded copies. Base64 alone adds
about a third to the attachment size. [tmpfs data can reach swap](https://docs.docker.com/engine/storage/tmpfs/).
The one-CPU limit can slow MIME decoding and TLS under load, keeping
messages in memory longer. Test peak concurrency, verify the host enforces
the limits and cap message sizes at the sending relay. Exhaustion can
interrupt delivery or kill the process.

## Test without Discord

From the repository root, with OpenSSL and a local image, run
`python3 tests/compose.py mailrise:test` or
`CONTAINER_ENGINE=podman python3 tests/compose.py localhost/mailrise:test`.
The test uses temporary credentials, a random host port and a loopback
HTTP receiver inside the container. It checks readiness, STARTTLS,
authentication, delivery and startup failure with invalid YAML.

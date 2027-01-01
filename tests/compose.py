"""Exercise the deployment example with temporary credentials and loopback delivery."""
import os
from pathlib import Path
import secrets
import shutil
import smtplib
import ssl
import subprocess
import sys
import tempfile
import time

from smoke import unused_port


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
RECEIVER = """
from http.server import BaseHTTPRequestHandler, HTTPServer
class Receiver(BaseHTTPRequestHandler):
    def do_POST(self):
        assert b'example delivery' in self.rfile.read(int(self.headers['Content-Length']))
        self.send_response(200)
        self.end_headers()
        print('received', flush=True)
server = HTTPServer(('127.0.0.1', 8080), Receiver)
server.timeout = 20
print('ready', flush=True)
server.handle_request()
"""


def exercise(path, image):
    engine = os.environ.get("CONTAINER_ENGINE", "docker")
    project = "mailrise-" + secrets.token_hex(5)
    port = unused_port()
    password = secrets.token_hex(24)
    config = path / "secrets"
    config.mkdir()
    shutil.copy(EXAMPLES / "ready.py", path)
    compose = (EXAMPLES / "compose.yaml").read_text()
    (path / "compose.yaml").write_text(
        compose.replace("8025:8025", f"{port}:8025").replace("interval: 30s", "interval: 2s")
    )
    subprocess.run([
        "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
        "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
        "-keyout", "key.pem", "-out", "cert.pem",
    ], cwd=config, check=True, stderr=subprocess.DEVNULL)
    template = (EXAMPLES / "mailrise.conf.example").read_text()
    (config / "mailrise.conf").write_text(
        template.replace("REPLACE_WITH_RANDOM_PASSWORD", password)
        .replace("discord://WEBHOOK_ID/WEBHOOK_TOKEN", "json://127.0.0.1:8080/")
    )
    # Exercise the documented group mapping with rootless Podman.
    # Elsewhere the private temporary parent protects the disposable files.
    rootless = engine == "podman" and os.getuid() != 0
    if rootless:
        subprocess.run(["podman", "unshare", "chgrp", "-R", "10001", config], check=True)
    config.chmod(0o750 if rootless else 0o755)
    for file in config.iterdir():
        file.chmod(0o640 if rootless else 0o644)
    (path / "ready.py").chmod(0o644)

    def run(*args):
        return subprocess.run(
            [engine, *args], cwd=path, check=True, text=True, stdout=subprocess.PIPE,
            env=dict(os.environ, MAILRISE_IMAGE=image), timeout=60,
        ).stdout.strip()

    def start():
        run("compose", "-p", project, "up", "-d")
        container = run("ps", "-aq", "--filter", f"label=com.docker.compose.project={project}")
        if not container:
            raise RuntimeError("Compose did not create a container")
        return container

    def down():
        run("compose", "-p", project, "down")

    try:
        container = start()
        for _ in range(45):
            status = run("inspect", "--format", "{{.State.Health.Status}}", container)
            if status == "healthy":
                break
            time.sleep(1)
        else:
            raise RuntimeError(f"Listener failed readiness check ({status})")
        mounts = run("exec", container, "cat", "/proc/mounts")
        options = {line.split()[1]: line.split()[3].split(",") for line in mounts.splitlines()}
        for mount in ("/", "/config", "/ready.py"):
            assert "ro" in options[mount], mount
        assert {"rw", "noexec", "nosuid", "nodev", "size=65536k"} <= set(options["/tmp"])
        with subprocess.Popen(
            [engine, "exec", container, "python", "-c", RECEIVER],
            stdout=subprocess.PIPE, text=True,
        ) as receiver:
            assert receiver.stdout.readline().strip() == "ready"
            context = ssl.create_default_context(cafile=str(config / "cert.pem"))
            with smtplib.SMTP("localhost", port, timeout=5) as smtp:
                smtp.ehlo()
                assert smtp.mail("test@example.org")[0] == 530
                smtp.starttls(context=context)
                smtp.ehlo()
                assert smtp.mail("test@example.org")[0] == 530
                smtp.login("alerts", password)
                smtp.sendmail("test@example.org", "alerts@mailrise.xyz",
                              "Subject: test\r\n\r\nexample delivery")
            assert receiver.communicate(timeout=10)[0].strip() == "received"
        down()
        (config / "mailrise.conf").write_text("listen: [")
        container = start()
        for _ in range(15):
            state = run("inspect", "--format", "{{.State.Status}} {{.State.ExitCode}}", container)
            if state.startswith("exited "):
                assert state != "exited 0"
                break
            time.sleep(1)
        else:
            raise RuntimeError(f"Invalid configuration did not stop Mailrise ({state})")
    finally:
        down()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: compose.py IMAGE")
    with tempfile.TemporaryDirectory() as directory:
        exercise(Path(directory), sys.argv[1])

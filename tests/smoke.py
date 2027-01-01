#!/usr/bin/env python3
import json
import os
import shutil
import smtplib
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


messages = []
PRIVATE = (
    "sender@example.com", "relay@mailrise.xyz", "unknown@mailrise.xyz",
    "team42.warning@EXAMPLE.ORG", "broken@mailrise.xyz", "SMTP smoke test",
    "Notification test body", "private-file.bin", "webhook-canary",
)


def check_private(output):
    for value in PRIVATE:
        if value.lower() in output.lower():
            raise AssertionError("private test data in SMTP reply or logs")
    assert "Traceback" not in output


class SMTP(smtplib.SMTP):
    def getreply(self):
        code, reply = super().getreply()
        check_private(reply.decode(errors="replace"))
        return code, reply


class Receiver(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        failed = "failure" in self.path
        messages.append((failed, json.loads(body)))
        self.send_response(503 if failed else 200)
        self.end_headers()

    def log_message(self, *_args):
        pass


def unused_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def exercise_delivery(smtp):
    message = EmailMessage()
    message["From"] = "sender@example.com"
    message["To"] = "relay@mailrise.xyz"
    message["Subject"] = "SMTP smoke test"
    message.set_content("Notification test body")
    message.add_attachment(b"data", maintype="application", subtype="octet-stream",
                           filename="private-file.bin")
    content = message.as_bytes(policy=message.policy.clone(linesep="\r\n"))

    def submit(recipients, expected, deliveries, data=content):
        messages.clear()
        assert smtp.mail(message["From"])[0] == 250
        for address, code in recipients:
            actual = smtp.rcpt(address)[0]
            assert actual == code, (actual, code)
        if expected is None:
            assert smtp.rset()[0] == 250
        else:
            actual = smtp.data(data)[0]
            assert actual == expected, (actual, expected)
        assert sorted(failed for failed, _ in messages) == deliveries
        for _, payload in messages:
            assert "SMTP smoke test" in payload["title"]
            assert "Notification test body" in payload["message"]

    relay = ("relay@mailrise.xyz", 250)
    unknown = ("unknown@mailrise.xyz", 550)
    broken = ("broken@mailrise.xyz", 250)
    submit([unknown], None, [])
    submit([relay], 250, [False])
    submit([relay, unknown], 250, [False])
    submit([("team42.warning@EXAMPLE.ORG", 250)], 250, [False])
    submit([broken], 450, [True])
    submit([relay, broken], 450, [False, True])
    submit([relay], 554, [], b"Content-Type: multipart/mixed\r\n\r\nmissing boundary")
    submit([relay], 250, [False])


def check_server(engine, hardening, image, path, port, options):
    process = subprocess.Popen(
        [engine, "run", "--rm", *hardening, "--network", "host", "-v",
         f"{path}:/test:ro", image, *options, "/test/mailrise.conf"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    try:
        deadline = time.monotonic() + 30
        while True:
            try:
                smtp = SMTP("localhost", port, timeout=3)
                break
            except (ConnectionRefusedError, TimeoutError):
                if process.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError("Mailrise did not start")
                time.sleep(0.2)
        with smtp:
            smtp.ehlo()
            code, _ = smtp.mail("sender@example.com")
            if code != 530:
                raise AssertionError(f"plaintext SMTP was not rejected: {code}")
            smtp.starttls(context=ssl.create_default_context(cafile=str(path / "cert.pem")))
            smtp.ehlo()
            code, _ = smtp.mail("sender@example.com")
            if code != 530:
                raise AssertionError(f"unauthenticated SMTP was not rejected: {code}")
            try:
                smtp.login("testuser", "wrong")
            except smtplib.SMTPAuthenticationError as exc:
                if exc.smtp_code != 535:
                    raise
            else:
                raise AssertionError("incorrect password was accepted")
            smtp.login("testuser", "testpassword")
            exercise_delivery(smtp)
        process.terminate()
        output, _ = process.communicate(timeout=10)
        assert process.returncode == 0, process.returncode
        check_private(output)
        assert "Notification failed" in output and "recipients=2 bytes=" in output
        if options:
            assert "Received email: recipients=1 bytes=" in output
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.communicate()


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: smoke.py IMAGE")
    if shutil.which("openssl") is None:
        raise SystemExit("openssl is required to run tests/smoke.py")
    engine = os.environ.get("CONTAINER_ENGINE", "docker")
    hardening = [
        "--read-only",
        "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,mode=1777",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
    ]
    subprocess.run(
        [
            engine, "run", "--rm", "-i", *hardening, "--network", "none",
            "--entrypoint", "/opt/mailrise/bin/python", sys.argv[1], "-",
        ],
        input=Path(__file__).with_name("container_checks.py").read_bytes(),
        check=True,
    )
    receiver = ThreadingHTTPServer(("127.0.0.1", 0), Receiver)
    thread = threading.Thread(target=receiver.serve_forever, daemon=True)
    thread.start()
    port = unused_port()
    try:
        with tempfile.TemporaryDirectory(prefix="mailrise-test-") as directory:
            path = Path(directory)
            path.chmod(0o755)
            subprocess.run(
                [
                    "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                    "-keyout", str(path / "key.pem"), "-out", str(path / "cert.pem"),
                    "-days", "1", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=DNS:localhost",
                ],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            (path / "key.pem").chmod(0o644)
            (path / "mailrise.conf").write_text(
                f"""listen:
  host: 127.0.0.1
  port: {port}
tls:
  mode: starttlsrequire
  certfile: /test/cert.pem
  keyfile: /test/key.pem
smtp:
  auth:
    basic:
      testuser: testpassword
configs:
  relay:
    urls:
      - json://127.0.0.1:{receiver.server_port}/webhook-canary
  "team*@example.org":
    urls:
      - json://127.0.0.1:{receiver.server_port}/webhook-canary
  broken:
    urls:
      - json://127.0.0.1:{receiver.server_port}/failure/webhook-canary
""",
                encoding="utf-8",
            )
            (path / "invalid.conf").write_text("configs: [webhook-canary", encoding="utf-8")
            invalid = subprocess.run(
                [engine, "run", "--rm", *hardening, "--network", "none", "-v",
                 f"{directory}:/test:ro", sys.argv[1], "/test/invalid.conf"],
                capture_output=True, text=True, timeout=30,
            )
            assert invalid.returncode == 1 and "Configuration error" in invalid.stdout
            check_private(invalid.stdout + invalid.stderr)
            for options in ([], ["-v"]):
                check_server(engine, hardening, sys.argv[1], path, port, options)
            print("Runtime, Discord, SMTP, delivery, privacy and shutdown checks passed")
    finally:
        receiver.shutdown()
        receiver.server_close()


if __name__ == "__main__":
    main()

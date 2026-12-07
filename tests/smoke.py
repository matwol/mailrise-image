#!/usr/bin/env python3
import json
import os
import queue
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


messages = queue.Queue()


class Receiver(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        messages.put(json.loads(body))
        self.send_response(200)
        self.end_headers()

    def log_message(self, *_args):
        pass


def unused_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: smoke.py IMAGE")
    if shutil.which("openssl") is None:
        raise SystemExit("openssl is required to run tests/smoke.py")
    engine = os.environ.get("CONTAINER_ENGINE", "docker")
    subprocess.run(
        [
            engine, "run", "--rm", "--network", "none", "--entrypoint",
            "/opt/mailrise/bin/python", sys.argv[1], "-c",
            """
import json
from unittest.mock import patch
from apprise import Apprise

client = Apprise()
assert client.add("discord://123456789012345678/ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")
with patch("requests.post") as post:
    post.return_value.status_code = 204
    post.return_value.headers = {}
    assert client.notify(title="Test subject", body="Test body")
    payload = json.loads(post.call_args.kwargs["data"])
    assert "Test subject" in json.dumps(payload)
    assert "Test body" in json.dumps(payload)
    assert post.call_args.args[0].startswith("https://discord.com/api/webhooks/")
""",
        ],
        check=True,
    )
    receiver = ThreadingHTTPServer(("127.0.0.1", 0), Receiver)
    thread = threading.Thread(target=receiver.serve_forever, daemon=True)
    thread.start()
    port = unused_port()
    process = None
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
      - json://127.0.0.1:{receiver.server_port}
""",
                encoding="utf-8",
            )
            process = subprocess.Popen(
                [engine, "run", "--rm", "--network", "host", "-v",
                 f"{directory}:/test:ro", sys.argv[1], "/test/mailrise.conf"],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            )
            deadline = time.monotonic() + 30
            while True:
                try:
                    smtp = smtplib.SMTP("localhost", port, timeout=3)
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
                message = EmailMessage()
                message["From"] = "sender@example.com"
                message["To"] = "relay@mailrise.xyz"
                message["Subject"] = "SMTP smoke test"
                message.set_content("Notification test body")
                smtp.send_message(message)
            result = messages.get(timeout=10)
            if "SMTP smoke test" not in result["title"] or "Notification test body" not in result["message"]:
                raise AssertionError(f"unexpected notification payload: {result!r}")
            print("Discord adapter, SMTP TLS, authentication and notification routing passed")
    finally:
        if process is not None:
            process.terminate()
            try:
                output, _ = process.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                output, _ = process.communicate()
            if process.returncode not in (0, -15):
                print(output, file=sys.stderr)
        receiver.shutdown()
        receiver.server_close()


if __name__ == "__main__":
    main()

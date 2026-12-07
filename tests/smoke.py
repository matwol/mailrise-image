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
        if self.server.fail_notifications:
            self.send_response(503)
            self.end_headers()
            return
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
    hardening = [
        "--read-only",
        "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,mode=1777",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
    ]
    subprocess.run(
        [
            engine, "run", "--rm", *hardening, "--network", "none", "--entrypoint",
            "/opt/mailrise/bin/python", sys.argv[1], "-c",
            """
import asyncio
import json
import os
from email.message import EmailMessage
from types import SimpleNamespace
from unittest.mock import Mock, patch
from apprise import Apprise
from mailrise.router import AppriseNotification, EmailAttachment
from mailrise.smtp import AppriseHandler, AppriseNotifyFailure, _apprise_notify

assert os.statvfs("/").f_flag & os.ST_RDONLY
tmp_flags = os.statvfs("/tmp").f_flag
required_tmp_flags = os.ST_NOEXEC | os.ST_NOSUID | os.ST_NODEV
assert not tmp_flags & os.ST_RDONLY
assert tmp_flags & required_tmp_flags == required_tmp_flags
with open("/proc/self/status", encoding="utf-8") as status_file:
    status = dict(line.rstrip().split(":", 1) for line in status_file if ":" in line)
assert int(status["CapEff"].strip(), 16) == 0
assert status["NoNewPrivs"].strip() == "1"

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

class Router:
    async def email_to_apprise(self, **kwargs):
        yield AppriseNotification(config="", title="test", body="test")

logger = Mock()
config = SimpleNamespace(logger=logger, router=Router())
message = EmailMessage()
message["From"] = "sender@example.com"
message["To"] = "relay@mailrise.xyz"
message["Subject"] = "test"
message.set_content("test")
envelope = SimpleNamespace(content=message.as_bytes(), rcpt_tos=["relay@mailrise.xyz"])
session = SimpleNamespace(auth_data=None)
for error in (AppriseNotifyFailure(), RuntimeError("unexpected delivery error")):
    with patch("mailrise.smtp._apprise_notify", side_effect=error):
        response = asyncio.run(AppriseHandler(config).handle_DATA(None, session, envelope))
        assert response.startswith("450 "), response
assert logger.error.call_args.kwargs["exc_info"][1].args == ("unexpected delivery error",)

paths = []
async def fail_with_attachment(**kwargs):
    attachment = kwargs["attach"][0]
    assert attachment.download()
    paths.append(attachment.download_path)
    raise RuntimeError("attachment delivery error")

notification = AppriseNotification(
    config="urls:\\n  - json://127.0.0.1:12345\\n", config_format="yaml",
    title="test", body="test", attachments=[EmailAttachment(b"data", "test.txt")],
)
with patch("apprise.Apprise.async_notify", side_effect=fail_with_attachment):
    try:
        asyncio.run(_apprise_notify(config, notification))
    except RuntimeError as error:
        assert str(error) == "attachment delivery error"
    else:
        raise AssertionError("notification exception was not propagated")
assert paths and not os.path.exists(paths[0])

url = "discord://123456789012345678/ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"
notification = notification._replace(config="urls:\\n  - " + url + "\\n")
with patch("requests.post") as post:
    post.return_value.status_code = 204
    post.return_value.headers = {}
    asyncio.run(_apprise_notify(config, notification))
    files = [part for call in post.call_args_list for part in (call.kwargs.get("files") or [])]
    assert len(files) == 1 and files[0][1][0] == "test.txt"
    assert files[0][1][1].closed and not os.path.exists(files[0][1][1].name)
""",
        ],
        check=True,
    )
    receiver = ThreadingHTTPServer(("127.0.0.1", 0), Receiver)
    receiver.fail_notifications = False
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
                [engine, "run", "--rm", *hardening, "--network", "host", "-v",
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
                receiver.fail_notifications = True
                try:
                    smtp.send_message(message)
                except smtplib.SMTPDataError as exc:
                    if exc.smtp_code != 450:
                        raise
                else:
                    raise AssertionError("notification failure was accepted")
            result = messages.get(timeout=10)
            if "SMTP smoke test" not in result["title"] or "Notification test body" not in result["message"]:
                raise AssertionError(f"unexpected notification payload: {result!r}")
            print("Discord adapter, SMTP TLS, authentication, routing and failure handling passed")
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

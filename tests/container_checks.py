import asyncio
import json
import os
from email.message import EmailMessage
from types import SimpleNamespace
from unittest.mock import Mock, patch

from apprise import Apprise
from mailrise.router import AppriseNotification, EmailAttachment
from mailrise.smtp import AppriseHandler, AppriseNotifyFailure, _apprise_notify

assert (os.getuid(), os.getgid()) == (10001, 10001)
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
        assert kwargs["email"].body == "test"
        yield AppriseNotification(config="", title="test", body="test")


logger = Mock()
config = SimpleNamespace(logger=logger, router=Router())
message = EmailMessage()
message["From"] = "sender@example.com"
message["To"] = "relay@mailrise.xyz"
message["Subject"] = "test"
message.set_content("test")
envelope = SimpleNamespace(content=message.as_bytes(), rcpt_tos=[])
session = SimpleNamespace(auth_data=None)
handler = AppriseHandler(config)
assert asyncio.run(handler.handle_RCPT(None, session, envelope, "custom@example.org", [])) == "250 OK"
assert envelope.rcpt_tos == ["custom@example.org"]
with patch("mailrise.smtp._apprise_notify", return_value=None) as notify:
    assert asyncio.run(handler.handle_DATA(None, session, envelope)) == "250 OK"
    notify.assert_awaited_once()

for error in (AppriseNotifyFailure(), RuntimeError("unexpected delivery error")):
    with patch("mailrise.smtp._apprise_notify", side_effect=error):
        response = asyncio.run(handler.handle_DATA(None, session, envelope))
        assert response == "450 failed to send notification"
assert "unexpected delivery error" not in repr(logger.mock_calls)
assert "RuntimeError" in repr(logger.warning.call_args)


config.router = Mock()
config.router.email_to_apprise.side_effect = RuntimeError("private webhook")
assert asyncio.run(handler.handle_DATA(None, session, envelope)) == "450 routing failed"
assert asyncio.run(handler.handle_exception(ValueError("private webhook"))).startswith("451 ")
assert "private webhook" not in repr(logger.mock_calls)


paths = []


async def fail_with_attachment(**kwargs):
    attachment = kwargs["attach"][0]
    assert attachment.download()
    paths.append(attachment.download_path)
    raise RuntimeError("attachment delivery error")


notification = AppriseNotification(
    config="urls:\n  - json://127.0.0.1:12345\n", config_format="yaml",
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
notification = notification._replace(config="urls:\n  - " + url + "\n")
with patch("requests.post") as post:
    post.return_value.status_code = 204
    post.return_value.headers = {}
    asyncio.run(_apprise_notify(config, notification))
    files = [part for call in post.call_args_list for part in (call.kwargs.get("files") or [])]
    assert len(files) == 1 and files[0][1][0] == "test.txt"
    assert files[0][1][1].closed and not os.path.exists(files[0][1][1].name)

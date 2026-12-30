"""Probe the local Mailrise listener without submitting credentials or mail."""
import smtplib
import ssl

import yaml


def check():
    with open("/config/mailrise.conf", encoding="utf-8") as source:
        config = yaml.safe_load(source)
    address = ("127.0.0.1", config["listen"]["port"])
    tls = config.get("tls") or {}
    mode = (tls.get("mode") or "off").lower()
    if mode == "off":
        client = smtplib.SMTP(*address, timeout=3)
    else:
        # Trust the mounted leaf certificate for this loopback connection.
        context = ssl.create_default_context(cafile=tls["certfile"])
        context.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
        context.check_hostname = False
        if mode == "onconnect":
            client = smtplib.SMTP_SSL(*address, timeout=3, context=context)
        elif mode in ("starttls", "starttlsrequire"):
            client = smtplib.SMTP(*address, timeout=3)
            client.starttls(context=context)
        else:
            raise ValueError("Unsupported TLS mode")
    with client:
        return client.ehlo()[0] == 250 and client.noop()[0] == 250


if __name__ == "__main__":
    try:
        ready = check()
    except Exception:
        # Configuration errors can include credentials in their traceback.
        ready = False
    raise SystemExit(0 if ready else 1)

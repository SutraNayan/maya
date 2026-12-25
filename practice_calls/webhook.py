"""Ask a bot's server to answer, the way Twilio does: a signed request to its voice webhook."""

import asyncio
import base64
import hashlib
import hmac
import html
import re
import urllib.error
import urllib.request
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from urllib.parse import urlencode, urlsplit

TIMEOUT_S = 10.0
_STREAM = re.compile(r'<Stream\s[^>]*?url="([^"]*)"')
_PARAMETER = re.compile(r'<Parameter\s+name="([^"]*)"\s+value="([^"]*)"')


class WebhookError(Exception):
    """The server didn't answer like a Twilio voice webhook. Never holds the auth token."""


@dataclass(frozen=True)
class Stream:
    url: str
    parameters: dict[str, str]


def signature(url: str, fields: Sequence[tuple[str, str]], auth_token: str) -> str:
    """Twilio's X-Twilio-Signature: HMAC-SHA1 over the address and the sorted fields."""
    message = url + "".join(name + value for name, value in sorted(set(fields)))
    digest = hmac.new(auth_token.encode(), message.encode(), hashlib.sha1).digest()
    return base64.b64encode(digest).decode()


def read_twiml(twiml: str) -> Stream:
    found = _STREAM.search(twiml)
    if found is None:
        raise WebhookError("the server's answer has no <Stream>, so there is nothing to call")
    pairs = {html.unescape(name): html.unescape(value) for name, value in _PARAMETER.findall(twiml)}
    return Stream(html.unescape(found.group(1)), pairs)


def _post(url: str, fields: Sequence[tuple[str, str]], auth_token: str) -> str:
    if urlsplit(url).scheme not in ("http", "https"):
        raise WebhookError("the webhook address must start with http:// or https://")
    request = urllib.request.Request(  # noqa: S310 - checked just above
        url,
        data=urlencode(fields).encode(),
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "X-Twilio-Signature": signature(url, fields, auth_token),
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:  # noqa: S310
            return response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as problem:
        raise WebhookError(f"the server answered HTTP {problem.code}") from None
    except OSError as problem:
        raise WebhookError(f"I couldn't reach the server ({type(problem).__name__})") from None


async def answer(url: str, auth_token: str, to_number: str = "+15550100000") -> Stream:
    fields = [
        ("CallSid", "CA" + uuid.uuid4().hex),
        ("AccountSid", "AC" + "0" * 32),
        ("From", "+15550100199"),  # a number reserved for fiction
        ("To", to_number),
        ("CallStatus", "ringing"),
        ("Direction", "inbound"),
    ]
    return read_twiml(await asyncio.to_thread(_post, url, fields, auth_token))

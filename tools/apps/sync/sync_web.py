#!/usr/bin/env python3
"""HTTP for the ways to sync: one kept connection, no redirects, plain errors."""
from datetime import datetime, timezone
import http.client
import ipaddress
import json
import os
import socket
import ssl
from urllib.parse import urlencode, urlsplit

import import_os_saves as ios

AGENT = "birdOS-sync/1"
CHUNK = 256 << 10


class ServerError(ValueError):
    """The server answered, but not with what was asked."""

    def __init__(self, status, detail=""):
        super().__init__({401: "sign in again", 403: "the server doesn't allow this",
                          404: "no longer on the server"}.get(status, f"the server said {status}"))
        self.status, self.detail = status, detail


class Offline(OSError):
    """No answer. What was finished before stays finished."""


def file_name(name):
    """A name from the server as the card can hold it."""
    out = "".join("_" if ord(c) < 32 or c in '<>:"/\\|?*' else c for c in ios.nfc(name)).rstrip(" .")
    ios.check(out and not out.startswith(".") and len(out.encode()) <= 240, "unusable file name")
    return out


def stamp(text):
    if not text:
        return 0.0
    when = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return (when if when.tzinfo else when.replace(tzinfo=timezone.utc)).timestamp()


class Http:
    """One connection, kept open. Never follows a redirect, so a token can
    only reach the address the person entered."""

    def __init__(self, origin, token=None, timeout=20, basic=None):
        self.link = None
        self.origin, self.token, self.timeout = origin.rstrip("/"), token, timeout
        self.basic = basic          # base64 of name:password
        self.cookies = {}           # a session saves Nextcloud checking the password each time
        self.at = urlsplit(self.origin)

    def open(self):
        kind = http.client.HTTPSConnection if self.at.scheme == "https" else http.client.HTTPConnection
        extra = {"context": ssl.create_default_context()} if self.at.scheme == "https" else {}
        self.link = kind(self.at.hostname, self.at.port, timeout=self.timeout, **extra)

    def close(self):
        if self.link:
            self.link.close()
        self.link = None

    def __del__(self):
        # Some stores live for just one comparison. Keep the connection for that
        # whole comparison, then release it when the store goes away.
        self.close()

    def sign(self):
        if self.basic:
            return {"Authorization": "Basic " + self.basic}
        return {"Authorization": "Bearer " + self.token} if self.token else {}

    def stream(self, path, start=0):
        """(where it really starts, chunks) of a big file. The rest of one when
        the server can do that, else all of it again."""
        self.close()
        self.open()
        head = {"User-Agent": AGENT, **self.sign()}
        if start:
            head["Range"] = f"bytes={start}-"
        try:
            self.link.request("GET", self.at.path + path, headers=head)
            answer = self.link.getresponse()
        except ssl.SSLCertVerificationError:
            raise
        except (OSError, http.client.HTTPException) as error:
            raise Offline(type(error).__name__) from None
        if answer.status not in (200, 206):
            self.close()
            raise ServerError(answer.status)
        if answer.status == 206:
            ios.check((answer.getheader("Content-Range") or "").startswith(f"bytes {start}-"), "the server sent another part")
        elif start:
            start = 0

        def chunks():
            try:
                while data := answer.read(CHUNK):
                    yield data
            except (OSError, http.client.HTTPException) as error:
                raise Offline(type(error).__name__) from None
            finally:
                self.close()
        return start, chunks()

    def ask(self, method, path, query=None, body=None, kind="application/json", limit=64 << 20, head=None):
        """The answer's bytes. Its headers stay in self.head."""
        target = self.at.path + path + ("?" + urlencode(query, doseq=True) if query else "")
        head = {"User-Agent": AGENT, "Accept": "*/*", **self.sign(), **(head or {})}
        if self.cookies:
            head["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        if body is not None:
            head["Content-Type"] = kind
        for again in (True, False):
            fresh = self.link is None
            try:
                if fresh:
                    self.open()
                self.link.request(method, target, body, head)
                answer = self.link.getresponse()
                size = answer.getheader("Content-Length")
                if size and int(size) > limit:
                    self.close()
                    raise ServerError(answer.status, "too big")
                data = answer.read(limit + 1)
                # Python hands back a cut answer as if it were whole when its
                # length was named: a part of a save must never pass for one.
                if answer.length and len(data) <= limit:
                    raise http.client.IncompleteRead(data, answer.length)
                break
            except ssl.SSLCertVerificationError:
                self.close()
                raise
            except (OSError, http.client.HTTPException) as error:
                self.close()
                # A server may close an idle connection. Only a request that
                # changes nothing is safe to send twice.
                if fresh or not again or method not in ("GET", "PROPFIND"):
                    raise Offline(str(error) or type(error).__name__) from None
        if len(data) > limit:
            self.close()
            raise ServerError(answer.status, "too big")
        if answer.getheader("Connection", "").lower() == "close":
            self.close()
        self.head = answer.headers
        if self.basic:
            for line in answer.headers.get_all("Set-Cookie", ()):
                name, is_, value = line.partition(";")[0].partition("=")
                if is_ and len(self.cookies) < 20:
                    self.cookies[name.strip()] = value.strip()
        if not 200 <= answer.status < 300:
            try:
                detail = json.loads(data).get("detail", "")
            except (ValueError, AttributeError):
                detail = ""
            error = ServerError(answer.status, detail)
            error.where = answer.getheader("Location")
            raise error
        return data

    def json(self, method, path, query=None, value=None, **more):
        body = None if value is None else json.dumps(value).encode()
        try:
            return json.loads(self.ask(method, path, query, body, **more) or b"null")
        except UnicodeDecodeError:
            raise ServerError(200, "not JSON") from None


def candidates(typed, ports=(8080,)):
    """What a person types, as addresses to try. The encrypted one first."""
    text = typed.strip().rstrip("/")
    if "://" not in text:
        text = "//" + text
    parts = urlsplit(text)
    ios.check(parts.hostname and not parts.username and parts.scheme in ("", "http", "https"), "not an address")
    rest = parts.netloc + parts.path
    if parts.scheme:
        return [f"{parts.scheme}://{rest}"]
    out = [f"https://{rest}", f"http://{rest}"]
    if parts.port is None and not parts.path:
        out += [f"http://{rest}:{port}" for port in ports]
    return out


HOME = ("local", "lan", "home", "internal", "localdomain", "home.arpa", "fritz.box", "ts.net")


def exposed(origin):
    """True when saves and the sign-in would cross the internet unencrypted.
    The network answers what address a name has, so a name of the internet
    counts as the internet even when it points into the home."""
    at = urlsplit(origin)
    if at.scheme == "https":
        return False
    name = at.hostname.rstrip(".")
    if "." in name and ":" not in name and not name.replace(".", "").isdigit() \
            and not name.endswith(tuple("." + x for x in HOME)):
        return True
    for *_, address in socket.getaddrinfo(at.hostname, None):
        ip = ipaddress.ip_address(address[0].split("%")[0])
        # 100.64/10 is what Tailscale hands out, and that is encrypted.
        if ip.is_global or not (ip.is_private or ip.is_loopback or ip.is_link_local
                                or ip in ipaddress.ip_network("100.64.0.0/10")):
            return True
    return False


def reach(typed, path, test, wrong, ports=(8080,), timeout=6):
    """(address, what test says) for the first address that has it. `test` gets
    a connection without a sign-in, because nothing is known about it yet."""
    trouble, unsafe = None, False
    tries = candidates(typed, ports)
    for origin in tries:
        # A bad certificate on the internet isn't answered by going without one.
        if unsafe and exposed(origin):
            break
        web = Http(origin, timeout=timeout)
        try:
            return origin, test(web)
        except ServerError as error:
            # The usual one: http that sends everybody to https.
            where = getattr(error, "where", None) or ""
            if error.status in (301, 302, 307, 308) and where.endswith(path) \
                    and urlsplit(where).hostname == web.at.hostname and len(tries) < 8:
                tries.append(where.removesuffix(path))
            trouble = trouble if isinstance(trouble, (ssl.SSLError, ServerError)) else error
        except (OSError, ValueError, KeyError, TypeError) as error:
            unsafe = unsafe or isinstance(error, ssl.SSLError)
            # What a server said tells more than one that didn't answer.
            if isinstance(error, ssl.SSLError) or not isinstance(trouble, (ssl.SSLError, ServerError)):
                trouble = error
        finally:
            web.close()
    if isinstance(trouble, (OSError, ServerError)):
        raise trouble
    raise ValueError(wrong)

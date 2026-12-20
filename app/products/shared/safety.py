"""Safe fetching of user-supplied URLs.

Users type any address, so the server must never be tricked into calling itself or a
private network (SSRF). Every hop, including redirects, is checked before connecting.
"""

import ipaddress
import os
import socket
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

import ssl
import time

import urllib3


USER_AGENT = "Mozilla/5.0 (compatible; GoalEngineSiteCheck/1.0; +https://solve.chetanbuilds.com)"
MAX_BYTES = 1_500_000
MAX_REDIRECTS = 5


class UnsafeURL(ValueError):
    pass


def normalize_url(raw: str) -> str:
    raw = (raw or "").strip().strip("<>\"'")
    if not raw:
        raise UnsafeURL("Website address is empty")
    if "://" not in raw:
        raw = "https://" + raw
    try:
        parsed = urlparse(raw)
        port = parsed.port
        host = (parsed.hostname or "").lower().rstrip(".")
    except ValueError as exc:
        raise UnsafeURL("That doesn't look like a website address") from exc
    if parsed.scheme not in ("http", "https") or not host or parsed.username or parsed.password:
        raise UnsafeURL("Only normal website addresses (http/https) can be checked")
    if port not in (None, 80, 443):
        raise UnsafeURL("Only standard web ports can be checked")
    if ("." not in host and ":" not in host) or host.endswith((".local", ".internal", ".localhost")) or "%" in host:
        raise UnsafeURL("That doesn't look like a public website address")
    display = f"[{host}]" if ":" in host else host
    if port is not None:
        display += f":{port}"
    return f"{parsed.scheme}://{display}{parsed.path or '/'}" + (f"?{parsed.query}" if parsed.query else "")


# Include public-looking platform addresses and IPv6 transition ranges that can
# translate into otherwise blocked IPv4 destinations.
_BLOCKED = tuple(ipaddress.ip_network(n) for n in (
    "168.63.129.16/32", "169.254.0.0/16", "100.64.0.0/10",
    "64:ff9b::/96", "64:ff9b:1::/48", "2002::/16", "2001::/32",
))


def _public_ip(value: str) -> str:
    ip = ipaddress.ip_address(value)
    mapped = getattr(ip, "ipv4_mapped", None)
    own = {value.strip() for value in os.getenv("SERVER_IP", "").split(",") if value.strip()}
    if (not ip.is_global or ip.is_private or ip.is_loopback or ip.is_link_local
            or ip.is_reserved or ip.is_multicast or ip.is_unspecified or str(ip) in own
            or (mapped is not None and not mapped.is_global)
            or any(ip in net for net in _BLOCKED)
            or (mapped is not None and any(mapped in net for net in _BLOCKED))):
        raise UnsafeURL("That address points to a private network and can't be checked")
    return str(ip)


def assert_public_host(host: str) -> str:
    """Resolve once and return a numeric destination; reject a mixed public/private answer."""
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise UnsafeURL("domain does not resolve") from exc
    addresses = [_public_ip(info[4][0]) for info in infos]
    if not addresses:
        raise UnsafeURL("domain does not resolve")
    return addresses[0]


def _pool(parsed, ip, verify, timeout):
    """Use the checked IP for the socket and original name for Host, TLS SNI and certificate verification."""
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    kwargs = {"host": ip, "port": port, "timeout": timeout}
    if parsed.scheme == "https":
        return urllib3.HTTPSConnectionPool(**kwargs, server_hostname=parsed.hostname,
            assert_hostname=parsed.hostname if verify else False,
            cert_reqs=ssl.CERT_REQUIRED if verify else ssl.CERT_NONE)
    return urllib3.HTTPConnectionPool(**kwargs)


@dataclass
class Page:
    url: str
    final_url: str = ""
    status: int = 0
    headers: dict[str, str] = field(default_factory=dict)
    text: str = ""
    seconds: float = 0.0
    redirects: list[str] = field(default_factory=list)
    error: str = ""           # dns / ssl / timeout / connect / unsafe / other
    error_detail: str = ""


def fetch(url: str, *, verify: bool = True, timeout: float = 12.0, resolve=assert_public_host) -> Page:
    page = Page(url=url)
    current = url
    try:
        for _ in range(MAX_REDIRECTS + 1):
            current = normalize_url(current)
            parsed = urlparse(current)
            ip = _public_ip(resolve(parsed.hostname or ""))
            pool = _pool(parsed, ip, verify, timeout)
            response = None
            start = time.monotonic()
            try:
                target = parsed.path or "/"
                if parsed.query:
                    target += "?" + parsed.query
                response = pool.request("GET", target, redirect=False, retries=False, preload_content=False,
                    headers={"Host": parsed.netloc, "User-Agent": USER_AGENT, "Accept": "text/html,*/*;q=0.8"})
                page.seconds += time.monotonic() - start
                location = response.headers.get("location")
                if response.status in (301, 302, 303, 307, 308) and location:
                    current = normalize_url(urljoin(current, location))
                    page.redirects.append(current)
                    continue
                page.status = response.status
                page.final_url = current
                page.headers = {k.lower(): v for k, v in response.headers.items()}
                ctype = page.headers.get("content-type", "text/html")
                if any(t in ctype for t in ("html", "csv", "text/plain", "json")):
                    raw = response.read(MAX_BYTES, decode_content=True)
                    charset = ctype.partition("charset=")[2].split(";")[0].strip().strip('"') or "utf-8"
                    try:
                        page.text = raw.decode(charset, errors="replace")
                    except LookupError:
                        page.text = raw.decode("utf-8", errors="replace")
                return page
            finally:
                if response is not None:
                    response.close()
                pool.close()
        page.error, page.error_detail = "other", "too many redirects"
    except UnsafeURL as exc:
        page.error, page.error_detail = ("dns" if "resolve" in str(exc) else "unsafe"), str(exc)
    except urllib3.exceptions.SSLError as exc:
        text = str(exc).lower()
        reason = ("certificate has expired" if "expired" in text else
                  "certificate is for a different domain" if "hostname" in text or "match" in text else
                  "certificate could not be verified")
        page.error, page.error_detail = "ssl", reason
    except (urllib3.exceptions.ConnectTimeoutError, urllib3.exceptions.ReadTimeoutError):
        page.error, page.error_detail = "timeout", "no response within time limit"
    except (urllib3.exceptions.NewConnectionError, urllib3.exceptions.ProtocolError):
        page.error, page.error_detail = "connect", "connection refused or reset"
    except (urllib3.exceptions.HTTPError, ValueError, OSError) as exc:
        page.error, page.error_detail = "other", str(exc)[:200]
    return page

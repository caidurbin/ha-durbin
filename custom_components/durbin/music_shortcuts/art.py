"""Downloading and storing music shortcut artwork."""

from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import shutil
import socket
from pathlib import Path

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from yarl import URL

from ..const import DOMAIN

MAX_ART_BYTES = 5 * 1024 * 1024
MAX_REDIRECTS = 3
TIMEOUT_SECONDS = 30
REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
# IPv6 ranges that carry an IPv4 address in their last 32 bits, which
# ip_address().is_global would judge as IPv6 alone.
_EMBEDS_IPV4 = (
    ipaddress.IPv6Network("64:ff9b::/96"),  # NAT64
    ipaddress.IPv6Network("::/96"),  # IPv4-compatible (deprecated)
)


def _error(reason: str, url: str) -> ServiceValidationError:
    return ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="art_download_failed",
        translation_placeholders={"url": url, "reason": reason},
    )


def image_extension(data: bytes) -> str | None:
    """The file extension for a JPEG, PNG or WebP image, read from its bytes."""
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def is_public_address(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Whether an address is on the public internet, looking inside IPv6
    forms that carry an IPv4 address."""
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is not None:
            return address.ipv4_mapped.is_global
        if any(address in network for network in _EMBEDS_IPV4):
            return ipaddress.IPv4Address(int(address) & 0xFFFFFFFF).is_global
    return address.is_global


async def async_check_public_host(hass: HomeAssistant, host: str) -> None:
    """Refuse a host that is, or resolves to, a non-public address.

    Art URLs come from outside sources, so a download must not reach the local
    network. Each redirect hop is checked too. The check resolves the name
    itself, so a name that resolves differently a moment later could still
    slip through; the download is a single GET with no credentials.
    """
    try:
        infos = await hass.loop.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as err:
        raise ValueError("the host name could not be resolved") from err
    for *_, sockaddr in infos:
        # A scoped IPv6 address comes back as "fe80::1%en0".
        address = ipaddress.ip_address(str(sockaddr[0]).split("%", 1)[0])
        if not is_public_address(address):
            raise ValueError("the host is not on the public internet")


async def async_fetch_art(hass: HomeAssistant, url: str, art_dir: Path) -> str:
    """Download an image and return the name of the file it was saved as.

    The name is a hash of the content, so the integration can serve the files
    with long cache headers: new art gets a new URL.
    """
    session = async_get_clientsession(hass)
    target = URL(url)
    data = bytearray()
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            for _ in range(MAX_REDIRECTS + 1):
                if target.scheme != "https" or not target.raw_host:
                    raise _error("the URL must use https", url)
                try:
                    # raw_host is the encoded name aiohttp connects to.
                    await async_check_public_host(hass, target.raw_host)
                except ValueError as err:
                    raise _error(str(err), url) from err
                async with session.get(target, allow_redirects=False) as resp:
                    if resp.status in REDIRECT_STATUSES:
                        location = resp.headers.get("Location")
                        if not location:
                            raise _error("a redirect gave no location", url)
                        try:
                            target = target.join(URL(location))
                        except ValueError as err:
                            raise _error("a redirect gave a bad location", url) from err
                        continue
                    if resp.status != 200:
                        raise _error(f"HTTP {resp.status}", url)
                    async for chunk in resp.content.iter_chunked(64 * 1024):
                        data += chunk
                        if len(data) > MAX_ART_BYTES:
                            raise _error("the image is larger than 5 MB", url)
                    break
            else:
                raise _error("too many redirects", url)
    except TimeoutError as err:
        raise _error("the download timed out", url) from err
    except aiohttp.ClientError as err:
        raise _error("the download failed", url) from err

    content = bytes(data)
    extension = image_extension(content)
    if extension is None:
        raise _error("it is not a JPEG, PNG or WebP image", url)
    name = f"{hashlib.sha256(content).hexdigest()[:32]}.{extension}"
    await hass.async_add_executor_job(_write_art, art_dir, name, content)
    return name


def _write_art(art_dir: Path, name: str, content: bytes) -> None:
    art_dir.mkdir(parents=True, exist_ok=True)
    (art_dir / name).write_bytes(content)


def remove_art(art_dir: Path, name: str) -> None:
    """Delete an art file. Runs in the executor."""
    (art_dir / name).unlink(missing_ok=True)


def remove_unused_art(art_dir: Path, used: set[str]) -> None:
    """Delete art files no shortcut uses, such as one left by a crash."""
    if art_dir.is_dir():
        for path in art_dir.iterdir():
            if path.is_file() and path.name not in used:
                path.unlink(missing_ok=True)


def remove_all_art(art_dir: Path) -> None:
    """Delete the art folder. Runs in the executor."""
    shutil.rmtree(art_dir, ignore_errors=True)

import ipaddress
import socket
from urllib.parse import urlparse

from app.services.platform_detector import detect_platform


ALLOWED_SCHEMES = {"http", "https"}
ALLOWED_PORTS = {80, 443}


class UnsafeUrlError(ValueError):
    pass


def validate_public_url(raw_url: str) -> dict:
    parsed = urlparse(raw_url)

    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise UnsafeUrlError("Only HTTP and HTTPS URLs are allowed.")
    if parsed.username or parsed.password:
        raise UnsafeUrlError("URLs containing credentials are not allowed.")
    if not parsed.hostname:
        raise UnsafeUrlError("A valid hostname is required.")

    hostname = parsed.hostname.rstrip(".").lower()
    if hostname == "localhost" or hostname.endswith(".localhost"):
        raise UnsafeUrlError("Local network hosts are not allowed.")

    port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
    if port not in ALLOWED_PORTS:
        raise UnsafeUrlError("Only ports 80 and 443 are allowed.")

    try:
        addresses = {item[4][0] for item in socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)}
    except socket.gaierror as exc:
        raise UnsafeUrlError("The hostname could not be resolved.") from exc

    if not addresses:
        raise UnsafeUrlError("The hostname did not resolve to an address.")

    for address in addresses:
        try:
            ip = ipaddress.ip_address(address)
        except ValueError as exc:
            raise UnsafeUrlError("The hostname resolved to an invalid address.") from exc
        if (
            not ip.is_global
            or ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            raise UnsafeUrlError("Private, local, or reserved network addresses are not allowed.")

    platform = detect_platform(raw_url)
    return {
        "url": raw_url,
        "platform": platform.name,
        "is_direct_url": platform.is_direct_url,
        "hostname": hostname,
    }

"""Unauthenticated IPv4 diagnostics for the system route or a VPN candidate."""

import ipaddress
import json
import subprocess
import tomllib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from urllib.parse import urlsplit

from sign_box import runtime

IPIFY = "https://api.ipify.org/"
OBSERVERS = (
    ("ipify #1", IPIFY),
    ("ipify #2", IPIFY),
    ("ipify #3", IPIFY),
    ("AWS Check IP", "https://checkip.amazonaws.com/"),
)
ROUTES = {
    "system": "system route (sing-box active)",
    "system-stopped": "system route (sing-box inactive)",
    "socks": "temporary SOCKS",
}
ROUTE_ERRORS = {
    "relay-required": "TUN is active. Run signboxtools probe-relay once to enable direct tests.",
    "relay-unavailable": "The configured probe relay did not authenticate. Check signboxtools probe-relay.",
}


@dataclass(frozen=True)
class Report:
    lines: tuple[str, ...]
    has_ipv4: bool

    def __str__(self):
        return "\n".join(self.lines)


def load_endpoints(paths):
    file = paths.config / "ip-check.toml"
    try:
        with file.open("rb") as stream:
            values = tomllib.load(stream).get("endpoints", [])
    except FileNotFoundError:
        return ()
    if not isinstance(values, list):
        raise ValueError("ip-check.toml: endpoints must be an array of domains or HTTPS URLs.")  # noqa: TRY004
    endpoints = []
    for value in values:
        if (
            not isinstance(value, str)
            or not value
            or any(char.isspace() or not char.isprintable() or char == "\\" for char in value)
        ):
            raise ValueError("ip-check.toml: each endpoint must be a domain or HTTPS URL.")
        url = urlsplit(value if "://" in value else f"https://{value}")
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username is not None
            or url.query
            or url.fragment
            or url.port == 0
        ):
            raise ValueError("ip-check.toml: use HTTPS endpoints without credentials, queries or fragments.")
        endpoints.append(url.geturl())
    return tuple(dict.fromkeys(endpoints))


def request(url, proxy, head=False):
    # With SOCKS, resolve locally so curl's --ipv4 also constrains the destination.
    # The HTTPS connection itself still goes through the candidate's SOCKS session.
    proxy = proxy.replace("socks5h://", "socks5://", 1)
    options = (
        ["--head", "--output", "/dev/null", "--write-out", "%{http_code}"]
        if head
        else ["--fail", "--max-filesize", "65536"]
    )
    try:
        result = subprocess.run(
            [
                "curl",
                "-q",
                "--ipv4",
                "--silent",
                "--noproxy",
                "",
                "--proxy",
                proxy,
                "--proto",
                "=https",
                "--connect-timeout",
                "4",
                "--max-time",
                "7",
                *options,
                "--",
                url,
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=9,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return b"", "timeout"
    if result.returncode:
        reason = {
            6: "DNS failed",
            7: "connection failed",
            28: "timeout",
            35: "TLS failed",
            60: "certificate check failed",
            97: "SOCKS connection failed",
        }
        return b"", reason.get(result.returncode, f"curl error {result.returncode}")
    return result.stdout, ""


def ipv4(value):
    try:
        return str(ipaddress.IPv4Address(value.strip())) if isinstance(value, str) else None
    except ipaddress.AddressValueError:
        return None


def observe(url, proxy):
    body, error = request(url, proxy)
    return ipv4(body.decode("ascii", errors="replace")), error


def field(value):
    if isinstance(value, str):
        return "".join(char for char in value if char.isprintable())[:100].strip()
    return ""


def lookup(url, proxy, expected):
    body, error = request(url, proxy)
    if error:
        return "", "", error
    try:
        data = json.loads(body)
    except ValueError:
        return "", "", "invalid response"
    if not isinstance(data, dict) or ipv4(data.get("ip")) != expected:
        return "", "", "response did not identify the requested IPv4"
    location = data.get("location")
    if not isinstance(location, dict):
        location = data
    country = field(location.get("country")) or field(location.get("country_code"))
    city = field(location.get("city"))
    return country, city, "" if country else "country unavailable"


def service_status(url, proxy):
    body, error = request(url, proxy, head=True)
    if error:
        return error
    if len(body) != 3 or not body.isdigit() or not 100 <= int(body) <= 599:
        return "no HTTP response"
    code = int(body)
    if 200 <= code < 300:
        return f"HTTP {code} · reachable"
    if 300 <= code < 400:
        return f"HTTP {code} · redirect"
    return f"HTTP {code} · endpoint responded"


def diagnose(target, route, proxy, endpoints=()):
    lines = [f"Target: {target}", f"Route: {route}", "", "IPv4 observations"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        observations = [pool.submit(observe, url, proxy) for _, url in OBSERVERS]
        services = [pool.submit(service_status, url, proxy) for url in endpoints]
        addresses = []
        for (name, _), observation in zip(OBSERVERS, observations, strict=True):
            address, error = observation.result()
            if address is not None:
                addresses.append(address)
            lines.append(f"  {name}: {address or error or 'invalid IPv4 response'}")
        distinct = len(set(addresses))
        if distinct > 1:
            lines.append(f"  Egress changed · {distinct} distinct IPv4 addresses")
        elif len(addresses) > 1:
            lines.append(f"  Same IPv4 in {len(addresses)} successful samples")
        else:
            lines.append("  Egress changes unknown · fewer than two successful samples")

        if addresses:
            selected = addresses[0]
            lines.extend(("", f"Geolocation of {selected}"))
            sources = (
                ("GeoJS", f"https://get.geojs.io/v1/ip/geo/{selected}.json"),
                ("ipapi.is", f"https://api.ipapi.is/?q={selected}"),
            )
            locations = [pool.submit(lookup, url, proxy, selected) for _, url in sources]
            countries = []
            for (name, _), location in zip(sources, locations, strict=True):
                country, city, error = location.result()
                if country:
                    countries.append(country.casefold())
                lines.append(f"  {name}: {', '.join(filter(None, (country, city))) or error}")
            if len(set(countries)) > 1:
                lines.append("  Country results differ")

        if endpoints:
            lines.extend(("", "HTTPS endpoints"))
            for url, service in zip(endpoints, services, strict=True):
                name = url.removeprefix("https://").removesuffix("/")
                lines.append(f"  {name}: {service.result()}")
    return Report(tuple(lines), bool(addresses))


def check(paths, identifier=None, profile=None):
    endpoints = load_endpoints(paths)
    if identifier is not None and profile is None:
        profile = paths.profile(identifier)
    route, relay = runtime.profile_route(paths, profile)
    if route in ROUTE_ERRORS:
        raise ValueError(ROUTE_ERRORS[route])
    target = identifier or "Current connection"
    if route == "socks":
        with runtime.socks_connection(profile, relay) as proxy:
            if proxy is None:
                raise ValueError("Could not start the temporary SOCKS client.")
            label = ROUTES[route] + (" via the direct probe relay" if relay else "")
            return diagnose(target, label, proxy, endpoints)
    return diagnose(target, ROUTES[route], "", endpoints)

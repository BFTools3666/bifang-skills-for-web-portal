"""规范化独立于运行时的分析与事件配置，拒绝直接注入任意脚本。"""

from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlsplit


LOAD_POLICIES = ("after-consent", "immediate-approved")
EVENT_CATALOG = {
    "page_view": {"page_path", "language", "content_type", "content_id"},
    "cta_click": {"cta_id", "placement", "destination_type", "page_id"},
    "form_start": {"form_id", "placement", "page_id"},
    "lead_accepted": {"form_id", "page_id"},
    "download_start": {"download_id", "file_type", "page_id"},
}
SENSITIVE_PARAMETERS = {
    "name", "full_name", "email", "phone", "telephone", "mobile", "address",
    "message", "free_text", "query_string", "full_url",
}
SPECIAL_USE_DNS_SUFFIXES = ("local", "localhost", "test", "invalid", "example")
RESERVED_EXAMPLE_DOMAINS = ("example.com", "example.net", "example.org")


def _identifier(value: object, field: str) -> str:
    """校验事件与适配器使用的稳定 ASCII 标识。"""
    if not isinstance(value, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", value):
        raise ValueError(f"{field} must use lowercase ASCII letters, numbers, underscore or hyphen")
    return value


def _https_origin(value: object) -> str:
    """规范化一个无路径的精确 HTTPS origin，并拒绝通配符或宽松主机名。"""
    if not isinstance(value, str):
        raise ValueError("each production origin must be an HTTPS origin")
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.path not in ("", "/") or parsed.query or parsed.fragment):
        raise ValueError("each production origin must be an exact HTTPS origin without path, query or credentials")
    try:
        parsed_port = parsed.port
    except ValueError as exc:
        raise ValueError("production origin has an invalid port") from exc
    if parsed_port == 0:
        raise ValueError("production origin has an invalid port")

    host = parsed.hostname
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        if (not host.isascii() or len(host) > 253 or host.endswith(".")
                or any(not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label)
                       for label in host.split("."))):
            raise ValueError("production origin host must be an exact ASCII DNS name or IP address")
        normalized_host = host.lower()
        if "." not in normalized_host:
            raise ValueError("production origin host must be a multi-label public DNS name")
        if any(normalized_host == suffix or normalized_host.endswith(f".{suffix}")
               for suffix in SPECIAL_USE_DNS_SUFFIXES):
            raise ValueError("production origin host must not use localhost or a special-use DNS suffix")
        if any(normalized_host == domain or normalized_host.endswith(f".{domain}")
               for domain in RESERVED_EXAMPLE_DOMAINS):
            raise ValueError("production origin host must not use a reserved example domain")
        if re.fullmatch(r"[0-9]+(?:\.[0-9]+){3}", normalized_host):
            raise ValueError("production origin host contains an invalid IP literal")
    else:
        if (not address.is_global or address.is_multicast or address.is_unspecified
                or getattr(address, "scope_id", None) is not None):
            raise ValueError("production origin IP address must be globally routable")
        normalized_host = f"[{address.compressed}]" if address.version == 6 else address.compressed
    port_suffix = "" if parsed_port in (None, 443) else f":{parsed_port}"
    return f"https://{normalized_host}{port_suffix}"


def normalize_analytics(value: object) -> dict:
    """返回完整分析配置；配置成功不代表运行时已经安装或收到数据。"""
    if not isinstance(value, dict):
        raise ValueError("analytics configuration must be a JSON object")
    allowed = {"schemaVersion", "enabled", "loadPolicy", "environments", "productionOrigins",
               "providers", "events"}
    if set(value) - allowed:
        raise ValueError("unknown analytics fields: " + ", ".join(sorted(set(value) - allowed)))
    if type(value.get("schemaVersion")) is not int or value["schemaVersion"] != 1:
        raise ValueError("analytics schemaVersion 1 required")
    enabled = value.get("enabled")
    if type(enabled) is not bool:
        raise ValueError("enabled must be a boolean")
    load_policy = value.get("loadPolicy")
    if load_policy not in LOAD_POLICIES:
        raise ValueError("loadPolicy must be after-consent or immediate-approved")
    environments = value.get("environments")
    if environments != ["production"]:
        raise ValueError("analytics environments must be exactly [production]")
    origins = value.get("productionOrigins")
    if not isinstance(origins, list):
        raise ValueError("productionOrigins must be a list")
    normalized_origins: list[str] = []
    for origin in origins:
        normalized_origins.append(_https_origin(origin))
    if len(normalized_origins) != len(set(normalized_origins)):
        raise ValueError("productionOrigins must not contain duplicates")
    if enabled and not normalized_origins:
        raise ValueError("enabled analytics requires at least one production origin")

    providers = value.get("providers")
    if not isinstance(providers, list):
        raise ValueError("providers must be a list")
    normalized_providers: list[dict] = []
    identities: set[str] = set()
    for provider in providers:
        if not isinstance(provider, dict) or not isinstance(provider.get("type"), str):
            raise ValueError("each provider must be an object with a type")
        provider_type = provider["type"]
        if provider_type == "google-analytics":
            if set(provider) != {"type", "measurementId"}:
                raise ValueError("google-analytics requires only type and measurementId")
            measurement_id = provider["measurementId"]
            if (not isinstance(measurement_id, str) or len(measurement_id) > 35
                    or not re.fullmatch(r"G-[A-Z0-9]+", measurement_id)):
                raise ValueError("Google Analytics measurementId must use the G- format")
            normalized = {"type": provider_type, "measurementId": measurement_id}
            identity = provider_type
        elif provider_type == "baidu-analytics":
            if set(provider) != {"type", "siteId"}:
                raise ValueError("baidu-analytics requires only type and siteId")
            site_id = provider["siteId"]
            if not isinstance(site_id, str) or not re.fullmatch(r"[A-Fa-f0-9]{32}", site_id):
                raise ValueError("Baidu Analytics siteId must be a 32-character hexadecimal tracking ID")
            normalized = {"type": provider_type, "siteId": site_id.lower()}
            identity = provider_type
        elif provider_type == "custom":
            if set(provider) != {"type", "adapterId"}:
                raise ValueError("custom provider requires only type and adapterId; raw scripts are not accepted")
            adapter_id = _identifier(provider["adapterId"], "adapterId")
            normalized = {"type": provider_type, "adapterId": adapter_id}
            identity = f"custom:{adapter_id}"
        else:
            raise ValueError("provider type must be google-analytics, baidu-analytics or custom")
        if identity in identities:
            if provider_type != "custom":
                raise ValueError(f"only one {provider_type} provider is supported per site")
            raise ValueError("analytics providers must not contain duplicates")
        identities.add(identity)
        normalized_providers.append(normalized)
    if enabled and not normalized_providers:
        raise ValueError("enabled analytics requires at least one provider")

    events = value.get("events")
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    normalized_events: list[dict] = []
    event_names: set[str] = set()
    for event in events:
        if not isinstance(event, dict) or set(event) != {"name", "parameters"}:
            raise ValueError("each event requires only name and parameters")
        name = _identifier(event["name"], "event name")
        if name not in EVENT_CATALOG:
            raise ValueError("event name is not in the supported event catalog")
        parameters = event["parameters"]
        if not isinstance(parameters, list):
            raise ValueError("event parameters must be a list")
        parameters = [_identifier(parameter, "event parameter") for parameter in parameters]
        if len(parameters) != len(set(parameters)):
            raise ValueError("event parameters must not contain duplicates")
        blocked = sorted(set(parameters) & SENSITIVE_PARAMETERS)
        if blocked:
            raise ValueError("common personal or free-text event parameters are not allowed: " + ", ".join(blocked))
        unknown = sorted(set(parameters) - EVENT_CATALOG[name])
        if unknown:
            raise ValueError(f"event parameters are not allowed for {name}: " + ", ".join(unknown))
        if name in event_names:
            raise ValueError("event names must not contain duplicates")
        event_names.add(name)
        normalized_events.append({"name": name, "parameters": parameters})

    if any(provider["type"] == "baidu-analytics" for provider in normalized_providers):
        for event in normalized_events:
            if event["name"] == "page_view" and "page_path" not in event["parameters"]:
                raise ValueError("Baidu page_view requires page_path in the event parameter allowlist")

    return {"schemaVersion": 1, "enabled": enabled, "loadPolicy": load_policy,
            "environments": environments, "productionOrigins": normalized_origins,
            "providers": normalized_providers,
            "events": normalized_events}


def initial_analytics() -> dict:
    """新项目不向任何第三方发请求，后续可在项目内快速配置。"""
    return normalize_analytics({"schemaVersion": 1, "enabled": False,
                                "loadPolicy": "after-consent", "environments": ["production"],
                                "productionOrigins": [],
                                "providers": [], "events": []})

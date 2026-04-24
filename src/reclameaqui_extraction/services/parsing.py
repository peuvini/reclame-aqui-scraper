import re
from pathlib import Path
from typing import Dict, List, Tuple
from urllib.parse import parse_qs, urlparse


def parse_key_value(items: List[str]) -> Dict[str, str]:
    params: Dict[str, str] = {}
    for item in items:
        if "=" not in item:
            raise ValueError(f"Parametro invalido: '{item}'. Use o formato chave=valor.")
        key, value = item.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"Chave vazia no parametro: '{item}'.")
        params[key] = value.strip()
    return params


def parse_curl_headers(curl_command: str) -> Dict[str, str]:
    headers: Dict[str, str] = {}
    header_matches = re.findall(
        r"(?:--header|-H)\s+([\"'])(.*?)\1",
        curl_command,
        flags=re.IGNORECASE,
    )
    for _, raw in header_matches:
        if ":" not in raw:
            continue
        key, value = raw.split(":", 1)
        key = key.strip()
        value = value.strip()
        if key:
            headers[key] = value
    return headers


def parse_curl_url(curl_command: str) -> str:
    for match in re.finditer(r'"(https?://[^\"]+)"', curl_command, flags=re.IGNORECASE):
        return match.group(1)

    for match in re.finditer(r"'(https?://[^']+)'", curl_command, flags=re.IGNORECASE):
        return match.group(1)

    for match in re.finditer(r"https?://[^\s\"']+", curl_command, flags=re.IGNORECASE):
        return match.group(0)

    return ""


def normalize_windows_curl(curl_command: str) -> str:
    normalized = curl_command
    normalized = normalized.replace("^\r\n", " ").replace("^\n", " ")
    normalized = normalized.replace('^"', '"')
    normalized = normalized.replace("^%", "%")
    normalized = normalized.replace("^$", "$")
    normalized = normalized.replace("^^", "^")
    return normalized


def sanitize_headers(headers: Dict[str, str]) -> Dict[str, str]:
    blocked = {
        "Connection",
        "Content-Length",
        "Host",
        "If-Modified-Since",
        "If-None-Match",
        "Proxy-Connection",
        "TE",
        "Transfer-Encoding",
    }
    sanitized: Dict[str, str] = {}
    for key, value in headers.items():
        if key.strip() in blocked:
            continue
        sanitized[key] = value
    return sanitized


def load_headers_from_curl_file(path: str) -> Tuple[Dict[str, str], str]:
    curl_text = Path(path).read_text(encoding="utf-8")
    curl_text = normalize_windows_curl(curl_text)
    headers = parse_curl_headers(curl_text)
    url = parse_curl_url(curl_text)
    return headers, url


def parse_company_complains_url(url: str) -> Tuple[int, int, Dict[str, str]]:
    if not url:
        return 0, 0, {}

    parsed = urlparse(url)
    match = re.search(r"/companyComplains/(\d+)/(\d+)", parsed.path)
    cursor = int(match.group(1)) if match else 0
    page_size = int(match.group(2)) if match else 0

    query_dict: Dict[str, str] = {}
    raw_qs = parse_qs(parsed.query, keep_blank_values=True)
    for key, values in raw_qs.items():
        if not values:
            continue
        query_dict[key] = values[0]

    return cursor, page_size, query_dict

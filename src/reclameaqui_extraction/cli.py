import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import random
import re
import subprocess
import threading
import time
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urlencode, urlparse
from urllib.parse import quote

import requests

from .services import parsing as parsing_service
from .services import storage as storage_service


BASE_API = (
    "https://iosearch.reclameaqui.com.br/raichu-io-site-search-v1/"
    "query/companyComplains/{page}/{page_size}"
)

BASE_MAIN_PROBLEMS_API = (
    "https://iosearch.reclameaqui.com.br/raichu-io-site-search-v1/"
    "query/companyMainProblems/{company_id}"
)

BASE_MAIN_SEARCH_API = (
    "https://iosearch.reclameaqui.com.br/raichu-io-site-search-v1/"
    "query/mainSearch/{query}/{page}/{page_size}"
)

ALIASES_FILE = Path("config/company_aliases.json")


def build_session(
    timeout: int,
    referer: str,
    accept_language: str,
    cookie: str,
    extra_headers: Dict[str, str],
) -> requests.Session:
    default_referer = "https://www.reclameaqui.com.br/"
    default_accept_language = "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7"

    session = requests.Session()
    session.headers.update(
        {
            "Accept": "application/json, text/plain, */*",
            "Referer": referer or default_referer,
            "Accept-Language": accept_language or default_accept_language,
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
        }
    )

    if cookie:
        session.headers["Cookie"] = cookie

    if extra_headers:
        session.headers.update(extra_headers)

    session.request_timeout = timeout
    return session


def wait_for_rate_limit_slot(session: requests.Session) -> None:
    min_interval = getattr(session, "request_min_interval", 0.0)
    limiter_lock = getattr(session, "request_limiter_lock", None)

    if not min_interval or limiter_lock is None:
        return

    while True:
        with limiter_lock:
            now = time.time()
            next_allowed = getattr(session, "request_next_allowed_ts", 0.0)
            wait_seconds = next_allowed - now
            if wait_seconds <= 0:
                session.request_next_allowed_ts = now + min_interval
                return
        time.sleep(wait_seconds)


def fetch_page(
    session: requests.Session,
    company_id: str,
    page: int,
    page_size: int,
    extra_params: Dict[str, str],
    retries: int,
    retry_wait: float,
    retry_wait_429: float,
    transport: str,
) -> Tuple[List[dict], dict]:
    url = BASE_API.format(page=page, page_size=page_size)
    params = {"company": company_id, **extra_params}

    for attempt in range(1, retries + 1):
        try:
            wait_for_rate_limit_slot(session)

            if transport == "curl":
                payload = fetch_page_with_curl(
                    url=url,
                    params=params,
                    headers=dict(session.headers),
                    timeout=session.request_timeout,
                )
            else:
                response = session.get(url, params=params, timeout=session.request_timeout)
                response.raise_for_status()
                payload = response.json()

            if isinstance(payload, list) and payload:
                root = payload[0]
            elif isinstance(payload, dict):
                root = payload
            else:
                return [], {}

            complain_result = root.get("complainResult", {}) or {}
            complains_block = complain_result.get("complains", {}) or {}
            items = complains_block.get("data", []) or []
            return items, root
        except requests.RequestException as exc:
            status_code = None
            if getattr(exc, "response", None) is not None:
                status_code = exc.response.status_code

            if status_code == 403 and attempt == retries:
                raise RuntimeError(
                    "A API retornou 403 (forbidden). Possivel protecao anti-bot. "
                    "Tente passar --cookie e --referer capturados do navegador."
                ) from exc

            if attempt == retries:
                raise RuntimeError(
                    f"Falha ao buscar pagina {page} apos {retries} tentativas"
                ) from exc
            base_wait = retry_wait_429 if status_code == 429 else retry_wait
            backoff = base_wait * (2 ** (attempt - 1)) + random.uniform(0, 0.5)
            print(
                f"[warn] pagina={page} tentativa={attempt}/{retries} erro={exc} "
                f"novo_retry_em={backoff:.2f}s"
            )
            time.sleep(backoff)
        except RuntimeError as exc:
            message = str(exc)
            is_403 = "HTTP 403" in message or "403" in message
            is_429 = "HTTP 429" in message or "429" in message

            if is_403 and attempt == retries:
                raise RuntimeError(
                    "A API retornou 403 (forbidden). Possivel protecao anti-bot. "
                    "Tente renovar o cURL/cookies e usar --transport curl."
                ) from exc

            if attempt == retries:
                raise RuntimeError(
                    f"Falha ao buscar pagina {page} apos {retries} tentativas"
                ) from exc

            base_wait = retry_wait_429 if is_429 else retry_wait
            backoff = base_wait * (2 ** (attempt - 1)) + random.uniform(0, 0.5)
            print(
                f"[warn] pagina={page} tentativa={attempt}/{retries} erro={message} "
                f"novo_retry_em={backoff:.2f}s"
            )
            time.sleep(backoff)

    return [], {}


def fetch_company_categories(
    session: requests.Session,
    company_id: str,
    retries: int,
    retry_wait: float,
    retry_wait_429: float,
    transport: str,
) -> List[dict]:
    url = BASE_MAIN_PROBLEMS_API.format(company_id=company_id)

    for attempt in range(1, retries + 1):
        try:
            wait_for_rate_limit_slot(session)

            if transport == "curl":
                payload = fetch_page_with_curl(
                    url=url,
                    params={},
                    headers=dict(session.headers),
                    timeout=session.request_timeout,
                )
            else:
                response = session.get(url, timeout=session.request_timeout)
                response.raise_for_status()
                payload = response.json()

            if isinstance(payload, list) and payload:
                root = payload[0]
            elif isinstance(payload, dict):
                root = payload
            else:
                return []

            complain_result = root.get("complainResult", {}) or {}
            complains_block = complain_result.get("complains", {}) or {}
            categories = complains_block.get("categories", []) or []
            return [cat for cat in categories if isinstance(cat, dict)]
        except requests.RequestException as exc:
            status_code = None
            if getattr(exc, "response", None) is not None:
                status_code = exc.response.status_code

            if attempt == retries:
                raise RuntimeError(
                    f"Falha ao buscar categorias da empresa {company_id}"
                ) from exc
            base_wait = retry_wait_429 if status_code == 429 else retry_wait
            backoff = base_wait * (2 ** (attempt - 1)) + random.uniform(0, 0.5)
            print(
                f"[warn] categorias tentativa={attempt}/{retries} erro={exc} "
                f"novo_retry_em={backoff:.2f}s"
            )
            time.sleep(backoff)
        except RuntimeError as exc:
            message = str(exc)
            is_429 = "HTTP 429" in message or "429" in message

            if attempt == retries:
                raise RuntimeError(
                    f"Falha ao buscar categorias da empresa {company_id}"
                ) from exc
            base_wait = retry_wait_429 if is_429 else retry_wait
            backoff = base_wait * (2 ** (attempt - 1)) + random.uniform(0, 0.5)
            print(
                f"[warn] categorias tentativa={attempt}/{retries} erro={exc} "
                f"novo_retry_em={backoff:.2f}s"
            )
            time.sleep(backoff)

    return []


def _build_id_name_map(items: List[dict]) -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        item_id = str(item.get("id") or "").strip()
        item_name = str(item.get("name") or "").strip()
        if item_id and item_name:
            mapping[item_id] = item_name
    return mapping


def fetch_company_taxonomy_maps(
    session: requests.Session,
    company_id: str,
    retries: int,
    retry_wait: float,
    retry_wait_429: float,
    transport: str,
) -> Dict[str, Dict[str, str]]:
    url = BASE_MAIN_PROBLEMS_API.format(company_id=company_id)

    for attempt in range(1, retries + 1):
        try:
            wait_for_rate_limit_slot(session)

            if transport == "curl":
                payload = fetch_page_with_curl(
                    url=url,
                    params={},
                    headers=dict(session.headers),
                    timeout=session.request_timeout,
                )
            else:
                response = session.get(url, timeout=session.request_timeout)
                response.raise_for_status()
                payload = response.json()

            if isinstance(payload, list) and payload:
                root = payload[0]
            elif isinstance(payload, dict):
                root = payload
            else:
                return {"category": {}, "problemType": {}, "productType": {}}

            complain_result = root.get("complainResult", {}) or {}
            complains_block = complain_result.get("complains", {}) or {}
            categories = complains_block.get("categories", []) or []
            problems = complains_block.get("problems", []) or []
            products = complains_block.get("products", []) or []

            return {
                "category": _build_id_name_map(categories),
                "problemType": _build_id_name_map(problems),
                "productType": _build_id_name_map(products),
            }
        except requests.RequestException as exc:
            status_code = None
            if getattr(exc, "response", None) is not None:
                status_code = exc.response.status_code

            if attempt == retries:
                return {"category": {}, "problemType": {}, "productType": {}}

            base_wait = retry_wait_429 if status_code == 429 else retry_wait
            backoff = base_wait * (2 ** (attempt - 1)) + random.uniform(0, 0.5)
            time.sleep(backoff)
        except RuntimeError as exc:
            message = str(exc)
            is_429 = "HTTP 429" in message or "429" in message
            if attempt == retries:
                return {"category": {}, "problemType": {}, "productType": {}}
            base_wait = retry_wait_429 if is_429 else retry_wait
            backoff = base_wait * (2 ** (attempt - 1)) + random.uniform(0, 0.5)
            time.sleep(backoff)

    return {"category": {}, "problemType": {}, "productType": {}}


def normalize_company_text(value: str) -> str:
    value = (value or "").strip().lower()
    value = unicodedata.normalize("NFKD", value)
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = re.sub(r"[^a-z0-9]+", "", value)
    return value


def load_company_aliases(path: Path = ALIASES_FILE) -> Dict[str, str]:
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(raw, dict):
        return {}
    aliases: Dict[str, str] = {}
    for key, value in raw.items():
        key_norm = normalize_company_text(str(key))
        value_str = str(value).strip()
        if key_norm and value_str:
            aliases[key_norm] = value_str
    return aliases


def search_company_id_by_name(
    session: requests.Session,
    company_query: str,
    retries: int,
    retry_wait: float,
    retry_wait_429: float,
    transport: str,
) -> str:
    encoded_query = quote(company_query.strip(), safe="")
    url = BASE_MAIN_SEARCH_API.format(query=encoded_query, page=1, page_size=25)

    for attempt in range(1, retries + 1):
        try:
            wait_for_rate_limit_slot(session)

            if transport == "curl":
                payload = fetch_page_with_curl(
                    url=url,
                    params={},
                    headers=dict(session.headers),
                    timeout=session.request_timeout,
                )
            else:
                response = session.get(url, timeout=session.request_timeout)
                response.raise_for_status()
                payload = response.json()

            if isinstance(payload, list) and payload:
                root = payload[0]
            elif isinstance(payload, dict):
                root = payload
            else:
                return ""

            complain_result = root.get("complainResult", {}) or {}
            complains_block = complain_result.get("complains", {}) or {}
            items = complains_block.get("data", []) or []

            candidates: List[Tuple[str, str, str]] = []
            for item in items:
                if not isinstance(item, dict):
                    continue
                company_id = str(item.get("company") or "").strip()
                if not company_id or not company_id.isdigit():
                    continue
                company_name = str(item.get("companyName") or "").strip()
                shortname = str(item.get("companyShortname") or "").strip()
                candidates.append((company_id, company_name, shortname))

            if not candidates:
                return ""

            query_norm = normalize_company_text(company_query)
            for company_id, company_name, shortname in candidates:
                if normalize_company_text(company_name) == query_norm:
                    return company_id
                if shortname and normalize_company_text(shortname) == query_norm:
                    return company_id

            most_common_id, _ = Counter([company_id for company_id, _, _ in candidates]).most_common(1)[0]
            return most_common_id
        except requests.RequestException as exc:
            status_code = None
            if getattr(exc, "response", None) is not None:
                status_code = exc.response.status_code

            if attempt == retries:
                return ""
            base_wait = retry_wait_429 if status_code == 429 else retry_wait
            backoff = base_wait * (2 ** (attempt - 1)) + random.uniform(0, 0.5)
            time.sleep(backoff)
        except RuntimeError as exc:
            message = str(exc)
            is_429 = "HTTP 429" in message or "429" in message

            if attempt == retries:
                return ""
            base_wait = retry_wait_429 if is_429 else retry_wait
            backoff = base_wait * (2 ** (attempt - 1)) + random.uniform(0, 0.5)
            time.sleep(backoff)

    return ""


def extract_company_id_from_root(root: Dict[str, Any]) -> str:
    if not root:
        return ""

    suggestion = root.get("suggestion") or {}
    suggestion_id = str(suggestion.get("id") or "").strip()
    if suggestion_id:
        return suggestion_id

    complain_result = root.get("complainResult", {}) or {}
    complains_block = complain_result.get("complains", {}) or {}

    companies = complains_block.get("companies", []) or []
    if companies and isinstance(companies[0], dict):
        company_id = str(companies[0].get("id") or "").strip()
        if company_id:
            return company_id

    data = complains_block.get("data", []) or []
    if data and isinstance(data[0], dict):
        company_id = str(data[0].get("company") or "").strip()
        if company_id:
            return company_id

    return ""


def resolve_company_id(
    session: requests.Session,
    company_input: str,
    args: argparse.Namespace,
    extra_params: Dict[str, str],
    transport: str,
    aliases: Optional[Dict[str, str]] = None,
) -> str:
    company_input = str(company_input or "").strip()
    if company_input.isdigit():
        return company_input

    if aliases is not None:
        alias_key = normalize_company_text(company_input)
        alias_id = aliases.get(alias_key)
        if alias_id:
            print(f"[info] company resolvida por alias: '{company_input}' -> {alias_id}")
            return alias_id

    probe_params = dict(extra_params)
    probe_params.pop("category", None)

    _, root = fetch_page(
        session=session,
        company_id=company_input,
        page=max(1, args.start_page),
        page_size=1,
        extra_params=probe_params,
        retries=args.retries,
        retry_wait=args.retry_wait,
        retry_wait_429=args.retry_wait_429,
        transport=transport,
    )

    resolved = extract_company_id_from_root(root)
    if resolved:
        print(f"[info] company resolvida: '{company_input}' -> {resolved}")
        return resolved

    resolved = search_company_id_by_name(
        session=session,
        company_query=company_input,
        retries=args.retries,
        retry_wait=args.retry_wait,
        retry_wait_429=args.retry_wait_429,
        transport=transport,
    )
    if resolved:
        print(f"[info] company resolvida por busca: '{company_input}' -> {resolved}")
        return resolved

    print(f"[warn] nao foi possivel resolver id para '{company_input}'. usando valor informado.")
    return company_input


def collect_company_complains(
    session: requests.Session,
    args: argparse.Namespace,
    company_id: str,
    extra_params: Dict[str, str],
    transport: str,
    output_dir: Path,
    base_name: str,
    merged_headers: Dict[str, str],
    cookie: str,
    category_context: Optional[Dict[str, Any]] = None,
    shared_csv_path: Optional[Path] = None,
    shared_csv_seen_keys: Optional[Set[str]] = None,
    shared_csv_lock: Optional[threading.Lock] = None,
    category_name_map: Optional[Dict[str, str]] = None,
    problem_name_map: Optional[Dict[str, str]] = None,
    product_name_map: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    jsonl_path = output_dir / f"{base_name}.jsonl"
    csv_path = shared_csv_path if shared_csv_path else (output_dir / f"{base_name}.csv")
    meta_path = output_dir / f"{base_name}.meta.json"

    pages_processed = 0
    total_items = 0
    first_csv_write = args.export_csv and (not csv_path.exists()) and (shared_csv_path is None)
    first_root = {}
    stop_reason = "max_pages"
    consecutive_empty_pages = 0
    csv_written_items = 0
    csv_skipped_existing_items = 0

    if args.cursor_step > 0:
        step = args.cursor_step
    else:
        step = args.page_size if args.cursor_mode == "offset" else 1

    category_label = ""
    if category_context:
        category_label = (
            f" category={category_context.get('id')}"
            f" name={category_context.get('name', '')}"
        )

    print(
        f"[info] iniciando coleta company={company_id} start={args.start_page} "
        f"max_pages={args.max_pages} page_size={args.page_size} "
        f"cursor_mode={args.cursor_mode} cursor_step={step}{category_label}"
    )

    for index in range(args.max_pages):
        page = args.start_page + (index * step)
        items, root = fetch_page(
            session=session,
            company_id=company_id,
            page=page,
            page_size=args.page_size,
            extra_params=extra_params,
            retries=args.retries,
            retry_wait=args.retry_wait,
            retry_wait_429=args.retry_wait_429,
            transport=transport,
        )

        if not first_root and root:
            first_root = root

        if not items:
            consecutive_empty_pages += 1
            print(
                f"[warn] pagina={page} sem registros. "
                f"vazias_consecutivas={consecutive_empty_pages}/{args.empty_tolerance}"
            )
            if consecutive_empty_pages >= args.empty_tolerance:
                stop_reason = "empty_page_tolerance"
                print("[info] limite de paginas vazias atingido. encerrando.")
                break
            time.sleep(args.sleep)
            continue

        consecutive_empty_pages = 0

        if args.save_jsonl:
            storage_service.write_jsonl(jsonl_path, items)
        if args.export_csv:
            written, skipped_existing = storage_service.write_csv(
                csv_path,
                items,
                first_write=first_csv_write,
                seen_keys=shared_csv_seen_keys,
                lock=shared_csv_lock,
                category_name_map=category_name_map,
                problem_name_map=problem_name_map,
                product_name_map=product_name_map,
            )
            first_csv_write = False
            csv_written_items += written
            csv_skipped_existing_items += skipped_existing

        pages_processed += 1
        total_items += len(items)
        print(
            f"[ok] pagina={page} coletados={len(items)} total={total_items}"
        )

        time.sleep(args.sleep)

    suggestion_block = (first_root.get("suggestion", {}) or {}) if first_root else {}
    complains_block = ((first_root.get("complainResult", {}) or {}).get("complains", {}) or {}) if first_root else {}
    first_data = (complains_block.get("data", []) or [{}])[0] if (complains_block.get("data") or []) else {}

    company_name_detected = (
        suggestion_block.get("fantasyName")
        or suggestion_block.get("companyName")
        or first_data.get("companyName")
    )
    company_shortname_detected = (
        suggestion_block.get("shortname")
        or first_data.get("companyShortname")
    )

    metadata: Dict[str, Any] = {
        "company": company_id,
        "start_page": args.start_page,
        "page_size": args.page_size,
        "cursor_mode": args.cursor_mode,
        "cursor_step": step,
        "max_pages": args.max_pages,
        "pages_processed": pages_processed,
        "total_items": total_items,
        "stop_reason": stop_reason,
        "extra_params": extra_params,
        "extra_headers": sorted(list(merged_headers.keys())),
        "used_cookie": bool(cookie),
        "transport": transport,
        "generated_at": datetime.now().isoformat(),
        "jsonl_file": str(jsonl_path) if args.save_jsonl else None,
        "csv_file": str(csv_path) if args.export_csv else None,
        "csv_written_items": csv_written_items if args.export_csv else None,
        "csv_skipped_existing_items": (
            csv_skipped_existing_items if args.export_csv else None
        ),
        "available_counts": (
            (first_root.get("complainResult", {}) or {}).get("count") if first_root else None
        ),
        "company_name_detected": company_name_detected,
        "company_shortname_detected": company_shortname_detected,
    }

    if category_context:
        metadata["category"] = {
            "id": category_context.get("id"),
            "name": category_context.get("name"),
            "count": category_context.get("count"),
            "recorrencyPercentual": category_context.get("recorrencyPercentual"),
        }

    if args.save_meta:
        meta_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")

    print("[done] coleta finalizada")
    if args.save_jsonl:
        print(f"[done] jsonl: {jsonl_path}")
    if args.export_csv:
        print(f"[done] csv:   {csv_path}")
    if args.save_meta:
        print(f"[done] meta:  {meta_path}")

    return metadata


def fetch_page_with_curl(
    url: str,
    params: Dict[str, str],
    headers: Dict[str, str],
    timeout: int,
) -> dict:
    full_url = f"{url}?{urlencode(params)}"
    command = [
        "curl.exe",
        "--silent",
        "--show-error",
        "--compressed",
        "--max-time",
        str(timeout),
        "--fail",
        full_url,
    ]

    for key, value in headers.items():
        if not value:
            continue
        command.extend(["-H", f"{key}: {value}"])

    process_timeout = max(int(timeout), 1) + 5
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=False,
            timeout=process_timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"curl excedeu o timeout ({process_timeout}s) para url={full_url}"
        ) from exc

    stderr_bytes = result.stderr or b""
    stdout_bytes = result.stdout or b""

    if result.returncode != 0:
        stderr = stderr_bytes.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"curl falhou (exit={result.returncode}): {stderr}")

    raw = stdout_bytes.decode("utf-8", errors="replace").strip()
    if not raw:
        return {}

    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        snippet = raw[:200].replace("\n", " ")
        raise RuntimeError(f"Resposta invalida da API via curl: {snippet}") from exc


def run(args: argparse.Namespace) -> None:
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if not args.curl_file:
        default_curl_file = Path("examples/curl.txt")
        if default_curl_file.exists():
            args.curl_file = str(default_curl_file)
            print(f"[info] usando curl-file padrao: {default_curl_file}")

    extra_params = parsing_service.parse_key_value(args.param)
    extra_headers = parsing_service.parse_key_value(args.header)
    transport = args.transport

    if args.scan:
        args.scan_categories = True

    if args.curl_file and args.transport == "requests":
        transport = "curl"
        print("[info] --curl-file detectado: trocando transporte para curl")

    curl_headers: Dict[str, str] = {}
    curl_url = ""
    if args.curl_file:
        curl_headers, curl_url = parsing_service.load_headers_from_curl_file(args.curl_file)

    curl_cursor, curl_page_size, curl_query = parsing_service.parse_company_complains_url(curl_url)
    if curl_page_size and args.page_size == 10 and curl_page_size != args.page_size:
        args.page_size = curl_page_size
        print(f"[info] page_size ajustado do cURL: {args.page_size}")

    if curl_cursor and args.use_curl_cursor and args.start_page == 1:
        args.start_page = curl_cursor
        print(f"[info] start_page ajustado do cURL: {args.start_page}")

    if curl_query:
        for key, value in curl_query.items():
            if key == "company":
                continue
            if key not in extra_params:
                extra_params[key] = value

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    merged_headers = parsing_service.sanitize_headers({**curl_headers, **extra_headers})

    cookie = args.cookie
    if not cookie and "Cookie" in merged_headers:
        cookie = merged_headers.pop("Cookie")

    referer = args.referer
    if not referer and "Referer" in merged_headers:
        referer = merged_headers.pop("Referer")

    accept_language = args.accept_language
    if not accept_language and "Accept-Language" in merged_headers:
        accept_language = merged_headers.pop("Accept-Language")

    if curl_url:
        try:
            host = urlparse(curl_url).netloc
            print(f"[info] headers carregados de curl-file para host={host}")
        except Exception:
            print("[info] headers carregados de curl-file")

    session = build_session(
        timeout=args.timeout,
        referer=referer,
        accept_language=accept_language,
        cookie=cookie,
        extra_headers=merged_headers,
    )
    session.request_min_interval = max(0.0, args.request_min_interval)
    session.request_limiter_lock = threading.Lock()
    session.request_next_allowed_ts = 0.0

    aliases = load_company_aliases()

    company_id = resolve_company_id(
        session=session,
        company_input=args.company,
        args=args,
        extra_params=extra_params,
        transport=transport,
        aliases=aliases,
    )

    taxonomy_maps = fetch_company_taxonomy_maps(
        session=session,
        company_id=company_id,
        retries=args.retries,
        retry_wait=args.retry_wait,
        retry_wait_429=args.retry_wait_429,
        transport=transport,
    )
    print(
        "[info] de-para carregado "
        f"categorias={len(taxonomy_maps.get('category', {}))} "
        f"problemas={len(taxonomy_maps.get('problemType', {}))} "
        f"produtos={len(taxonomy_maps.get('productType', {}))}"
    )

    if args.scan_categories:
        categories = fetch_company_categories(
            session=session,
            company_id=company_id,
            retries=args.retries,
            retry_wait=args.retry_wait,
            retry_wait_429=args.retry_wait_429,
            transport=transport,
        )

        if not categories:
            print("[warn] nenhuma categoria encontrada. executando coleta padrao.")
            args.scan_categories = False
        else:
            print(f"[info] categorias encontradas: {len(categories)}")
            shared_csv_path = output_dir / f"reclameaqui_company_{args.company}_categories.csv"
            shared_csv_seen_keys = storage_service.load_existing_csv_keys(shared_csv_path)
            shared_csv_lock = threading.Lock()
            if args.export_csv:
                storage_service.ensure_csv_with_header(shared_csv_path)
            print(
                f"[info] csv consolidado: {shared_csv_path} "
                f"registros_existentes={len(shared_csv_seen_keys)}"
            )
            run_summary: Dict[str, Any] = {
                "company": args.company,
                "resolved_company": company_id,
                "generated_at": datetime.now().isoformat(),
                "total_categories": len(categories),
                "shared_csv_file": str(shared_csv_path) if args.export_csv else None,
                "existing_records_before_scan": (
                    len(shared_csv_seen_keys) if args.export_csv else None
                ),
                "runs": [],
            }

            workers = max(1, args.category_workers)
            print(
                f"[info] scan de categorias com threads={workers} "
                f"request_min_interval={args.request_min_interval}s"
            )

            def process_category(index: int, category: Dict[str, Any]) -> Dict[str, Any]:
                category_id = str(category.get("id") or "").strip()
                if not category_id:
                    return {
                        "category": {"id": None, "name": category.get("name")},
                        "skipped": True,
                        "reason": "missing_category_id",
                    }

                category_params = dict(extra_params)
                category_params["category"] = category_id

                category_name = str(category.get("name") or "sem_nome")
                print(
                    f"[info] categoria {index}/{len(categories)} "
                    f"id={category_id} nome={category_name}"
                )

                base_name = (
                    f"reclameaqui_company_{args.company}_cat_{category_id}"
                    f"_p{args.start_page}_{ts}"
                )

                result = collect_company_complains(
                    session=session,
                    args=args,
                    company_id=company_id,
                    extra_params=category_params,
                    transport=transport,
                    output_dir=output_dir,
                    base_name=base_name,
                    merged_headers=merged_headers,
                    cookie=cookie,
                    category_context=category,
                    shared_csv_path=shared_csv_path if args.export_csv else None,
                    shared_csv_seen_keys=shared_csv_seen_keys if args.export_csv else None,
                    shared_csv_lock=shared_csv_lock if args.export_csv else None,
                    category_name_map=taxonomy_maps.get("category"),
                    problem_name_map=taxonomy_maps.get("problemType"),
                    product_name_map=taxonomy_maps.get("productType"),
                )

                return result

            futures = {}
            with ThreadPoolExecutor(max_workers=workers) as executor:
                for index, category in enumerate(categories, start=1):
                    future = executor.submit(process_category, index, category)
                    futures[future] = index

                for future in as_completed(futures):
                    index = futures[future]
                    try:
                        result = future.result()
                    except Exception as exc:
                        print(f"[warn] categoria index={index} falhou: {exc}")
                        run_summary["runs"].append(
                            {
                                "category_index": index,
                                "error": str(exc),
                            }
                        )
                        continue

                    run_summary["runs"].append(result)

            if args.export_csv:
                run_summary["records_after_scan"] = len(shared_csv_seen_keys)

            if args.save_meta:
                summary_path = output_dir / f"reclameaqui_company_{args.company}_categories_scan_{ts}.meta.json"
                summary_path.write_text(
                    json.dumps(run_summary, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                print(f"[done] resumo scan categorias: {summary_path}")
            return

    base_name = f"reclameaqui_company_{args.company}_p{args.start_page}_{ts}"
    collect_company_complains(
        session=session,
        args=args,
        company_id=company_id,
        extra_params=extra_params,
        transport=transport,
        output_dir=output_dir,
        base_name=base_name,
        merged_headers=merged_headers,
        cookie=cookie,
        category_name_map=taxonomy_maps.get("category"),
        problem_name_map=taxonomy_maps.get("problemType"),
        product_name_map=taxonomy_maps.get("productType"),
    )


def get_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="RPA de extracao do Reclame Aqui via endpoint HTTP (sem Selenium)."
    )
    parser.add_argument("--company", required=True, help="ID ou nome da empresa (ex: 928)")
    parser.add_argument("--start-page", type=int, default=1, help="Pagina inicial")
    parser.add_argument("--page-size", type=int, default=10, help="Itens por pagina")
    parser.add_argument("--max-pages", type=int, default=500, help="Limite de paginas")
    parser.add_argument("--sleep", type=float, default=0.6, help="Espera entre requisicoes")
    parser.add_argument("--timeout", type=int, default=30, help="Timeout por requisicao")
    parser.add_argument("--retries", type=int, default=4, help="Tentativas por pagina")
    parser.add_argument(
        "--retry-wait",
        type=float,
        default=1.0,
        help="Base do backoff exponencial em segundos",
    )
    parser.add_argument(
        "--retry-wait-429",
        type=float,
        default=4.0,
        help="Base do backoff exponencial para erro 429",
    )
    parser.add_argument(
        "--request-min-interval",
        type=float,
        default=0.25,
        help="Intervalo minimo global entre requests (segundos)",
    )
    parser.add_argument(
        "--output-dir",
        default="data",
        help="Pasta de saida (jsonl/csv/meta)",
    )
    parser.add_argument(
        "--referer",
        default="",
        help="Header Referer",
    )
    parser.add_argument(
        "--accept-language",
        default="",
        help="Header Accept-Language",
    )
    parser.add_argument(
        "--cookie",
        default="",
        help="Cookies do navegador para contornar bloqueio (opcional)",
    )
    parser.add_argument(
        "--export-csv",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Gera CSV resumido (padrao: ligado)",
    )
    parser.add_argument(
        "--save-jsonl",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Salva arquivo JSONL (padrao: desligado)",
    )
    parser.add_argument(
        "--save-meta",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Salva arquivo META JSON (padrao: desligado)",
    )
    parser.add_argument(
        "--param",
        action="append",
        default=[],
        metavar="CHAVE=VALOR",
        help="Parametro extra para query string. Pode repetir.",
    )
    parser.add_argument(
        "--header",
        action="append",
        default=[],
        metavar="CHAVE=VALOR",
        help="Header HTTP extra. Pode repetir.",
    )
    parser.add_argument(
        "--curl-file",
        default="",
        help=(
            "Arquivo com comando cURL copiado do navegador (Copy as cURL). "
            "Headers e cookie sao extraidos automaticamente."
        ),
    )
    parser.add_argument(
        "--transport",
        choices=["requests", "curl"],
        default="requests",
        help="Motor HTTP para coleta",
    )
    parser.add_argument(
        "--cursor-mode",
        choices=["offset", "page"],
        default="page",
        help="Interpretacao do primeiro parametro da URL (padrao: page)",
    )
    parser.add_argument(
        "--cursor-step",
        type=int,
        default=0,
        help=(
            "Incremento manual do primeiro parametro da URL a cada pagina. "
            "0 = automatico"
        ),
    )
    parser.add_argument(
        "--empty-tolerance",
        type=int,
        default=3,
        help="Quantidade de paginas vazias consecutivas antes de parar",
    )
    parser.add_argument(
        "--use-curl-cursor",
        action="store_true",
        help="Usa o cursor do cURL para ajustar automaticamente o --start-page",
    )
    parser.add_argument(
        "--scan-categories",
        action="store_true",
        help="Faz varredura em todas as categorias da empresa",
    )
    parser.add_argument(
        "--scan",
        action="store_true",
        help="Alias de --scan-categories",
    )
    parser.add_argument(
        "--category-workers",
        type=int,
        default=2,
        help="Numero de threads para varredura de categorias",
    )
    return parser


if __name__ == "__main__":
    arguments = get_parser().parse_args()
    run(arguments)

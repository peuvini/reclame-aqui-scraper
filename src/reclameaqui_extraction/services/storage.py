import csv
import json
from contextlib import nullcontext
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
import threading


CSV_FIELDNAMES = [
    "id",
    "legacyId",
    "created",
    "modified",
    "data",
    "company",
    "companyName",
    "status",
    "solved",
    "evaluated",
    "hasReply",
    "userCity",
    "userState",
    "title",
    "url",
    "category",
    "problemType",
    "productType",
]


def write_jsonl(path: Path, items: List[dict]) -> None:
    with path.open("a", encoding="utf-8") as fp:
        for item in items:
            fp.write(json.dumps(item, ensure_ascii=False) + "\n")


def get_item_unique_key(item: Dict[str, Any]) -> str:
    value = item.get("id") or item.get("legacyId") or item.get("url")
    if value is None:
        return ""
    return str(value).strip()


def load_existing_csv_keys(path: Path) -> Set[str]:
    keys: Set[str] = set()
    if not path.exists():
        return keys

    with path.open("r", encoding="utf-8", newline="") as fp:
        reader = csv.DictReader(fp)
        for row in reader:
            key = (
                str(row.get("id") or "").strip()
                or str(row.get("legacyId") or "").strip()
                or str(row.get("url") or "").strip()
            )
            if key:
                keys.add(key)

    return keys


def ensure_csv_with_header(path: Path) -> None:
    if path.exists():
        return
    with path.open("w", encoding="utf-8", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=CSV_FIELDNAMES)
        writer.writeheader()


def write_csv(
    path: Path,
    items: List[dict],
    first_write: bool,
    seen_keys: Optional[Set[str]] = None,
    lock: Optional[threading.Lock] = None,
) -> Tuple[int, int]:
    written = 0
    skipped_existing = 0

    lock_ctx = lock if lock is not None else nullcontext()
    with lock_ctx:
        mode = "w" if first_write else "a"
        with path.open(mode, encoding="utf-8", newline="") as fp:
            writer = csv.DictWriter(fp, fieldnames=CSV_FIELDNAMES)
            if first_write:
                writer.writeheader()

            for item in items:
                if seen_keys is not None:
                    key = get_item_unique_key(item)
                    if key and key in seen_keys:
                        skipped_existing += 1
                        continue
                    if key:
                        seen_keys.add(key)

                row = {k: item.get(k) for k in CSV_FIELDNAMES}
                row["data"] = item.get("descriptionMasked") or ""
                writer.writerow(row)
                written += 1

    return written, skipped_existing

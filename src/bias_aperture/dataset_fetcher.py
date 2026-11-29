"""Zero-sign-in public dataset fetcher for BiasAperture direct model auditing."""

from __future__ import annotations

import csv
import ipaddress
import json
import logging
import os
import re
import shutil
import socket
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from bias_aperture.schema import AGE_LABELS, GENDER_LABELS, RACE_LABELS


def _scan_fairface(custom_root: Path) -> dict[str, Any]:
    from bias_aperture.ui.dataset_scanner import scan_local_fairface

    return scan_local_fairface(custom_root=custom_root)


logger = logging.getLogger(__name__)

DEFAULT_FAIRFACE_TARGET_DIR = Path("data/raw/fairface")
HF_FAIRFACE_ROWS_URL = "https://datasets-server.huggingface.co/rows"
HF_FAIRFACE_DATASET = "HuggingFaceM4/FairFace"
HF_FAIRFACE_CONFIG = "0.25"
HF_FAIRFACE_SPLIT = "validation"
DEFAULT_MAX_ARCHIVE_BYTES = 3 * 1024 * 1024 * 1024  # 3 GiB safety cap
_RETRYABLE_HTTP_STATUSES = frozenset({429, 500, 502, 503, 504})

_DRIVE_FILE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"https?://drive\.google\.com/file/d/([A-Za-z0-9_-]+)"),
    re.compile(r"https?://drive\.google\.com/open\?[^#]*\bid=([A-Za-z0-9_-]+)"),
    re.compile(r"https?://drive\.google\.com/uc\?[^#]*\bid=([A-Za-z0-9_-]+)"),
    re.compile(
        r"https?://drive\.usercontent\.google\.com/download\?[^#]*\bid=([A-Za-z0-9_-]+)"
    ),
)

_AGE_ALIASES: dict[str, str] = {
    "more than 70": "70+",
    "70+": "70+",
}

ProgressCallback = Callable[[str, int, str], None]


class DirectAuditCancelledError(RuntimeError):
    """Raised when a user cancels an in-progress direct audit operation."""


def _check_cancelled(cancel_event: threading.Event | None) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise DirectAuditCancelledError("Operation cancelled by user.")


def _emit_progress(
    progress_cb: ProgressCallback | None,
    stage: str,
    pct: int,
    message: str,
) -> None:
    if progress_cb is not None:
        progress_cb(stage, max(0, min(100, int(pct))), message)


def validate_public_https_url(url: str) -> str:
    """Validate that ``url`` is an HTTPS URL pointing to a public host (SSRF guard)."""
    cleaned = (url or "").strip()
    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme.lower() != "https":
        raise ValueError(
            f"Only public https:// URLs are permitted (got scheme {parsed.scheme!r})."
        )
    hostname = parsed.hostname
    if not hostname:
        raise ValueError("URL must include a valid hostname.")

    if hostname.lower() == "localhost":
        raise ValueError("Loopback hostnames are not permitted.")

    try:
        addr_info = socket.getaddrinfo(
            hostname, parsed.port or 443, type=socket.SOCK_STREAM
        )
    except socket.gaierror as exc:
        raise ValueError(f"Could not resolve hostname '{hostname}': {exc}") from exc

    for _, _, _, _, sockaddr in addr_info:
        raw_ip = sockaddr[0]
        ip_obj = ipaddress.ip_address(raw_ip)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_reserved
            or ip_obj.is_multicast
            or ip_obj.is_unspecified
        ):
            raise ValueError(
                f"Refusing non-public target {raw_ip} resolved for '{hostname}'."
            )
    return cleaned


def rewrite_google_drive_url(url: str) -> tuple[str, str | None]:
    """Convert a public Google Drive share link to a direct-download URL if matched."""
    cleaned = validate_public_https_url(url)
    for pattern in _DRIVE_FILE_PATTERNS:
        match = pattern.search(cleaned)
        if match:
            file_id = match.group(1)
            direct_url = (
                f"https://drive.usercontent.google.com/download"
                f"?id={file_id}&export=download&confirm=t"
            )
            return direct_url, file_id
    return cleaned, None


def _decode_feature_maps(features: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Extract ClassLabel name lists from Hugging Face datasets-server features."""
    maps: dict[str, list[str]] = {}
    for feat in features:
        name = str(feat.get("name", ""))
        ftype = feat.get("type")
        if isinstance(ftype, dict) and isinstance(ftype.get("names"), list):
            maps[name] = [str(item) for item in ftype["names"]]
    return maps


def _normalize_label(
    value: Any, names: list[str] | None, *, is_age: bool = False
) -> str:
    """Resolve an integer ClassLabel or raw string into a canonical schema label."""
    if isinstance(value, int) and names and 0 <= value < len(names):
        text = names[value]
    else:
        text = str(value).strip()
    if is_age:
        text = _AGE_ALIASES.get(text.lower(), text)
    return text


def _urlopen_with_retry(
    req: urllib.request.Request,
    *,
    timeout: int = 30,
    max_attempts: int = 4,
    base_delay: float = 0.75,
    cancel_event: threading.Event | None = None,
) -> bytes:
    """Read an HTTP response body with exponential backoff on transient failures."""
    for attempt in range(1, max_attempts + 1):
        _check_cancelled(cancel_event)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code not in _RETRYABLE_HTTP_STATUSES or attempt == max_attempts:
                raise
            retry_after_raw = exc.headers.get("Retry-After") if exc.headers else None
            delay: float | None = None
            if retry_after_raw is not None:
                try:
                    parsed_delay = float(retry_after_raw.strip())
                    if parsed_delay >= 0:
                        delay = min(15.0, parsed_delay)
                except ValueError:
                    delay = None
            if delay is None:
                delay = min(15.0, base_delay * (2 ** (attempt - 1)))
        except (urllib.error.URLError, TimeoutError):
            if attempt == max_attempts:
                raise
            delay = min(15.0, base_delay * (2 ** (attempt - 1)))

        if cancel_event is not None:
            if cancel_event.wait(delay):
                raise DirectAuditCancelledError("Operation cancelled by user.")
        else:
            time.sleep(delay)

    raise RuntimeError("Unreachable retry loop exit.")


def _http_get_json(
    url: str,
    timeout: int = 30,
    *,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "BiasAperture/1.0 (+https://github.com/fuseai-fellowship)"
        },
    )
    payload = _urlopen_with_retry(req, timeout=timeout, cancel_event=cancel_event)
    return json.loads(payload.decode("utf-8"))


def _http_download_bytes(
    url: str,
    timeout: int = 30,
    *,
    cancel_event: threading.Event | None = None,
) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "BiasAperture/1.0 (+https://github.com/fuseai-fellowship)"
        },
    )
    return _urlopen_with_retry(req, timeout=timeout, cancel_event=cancel_event)


def _select_stratified_rows(
    rows: list[dict[str, Any]],
    sample_size: int | None,
) -> list[dict[str, Any]]:
    """Select either all rows or a balanced per-race subset up to ``sample_size``."""
    if sample_size is None or sample_size >= len(rows):
        return list(rows)

    buckets: dict[str, list[dict[str, Any]]] = {race: [] for race in RACE_LABELS}
    for row in rows:
        race = row["race"]
        if race in buckets:
            buckets[race].append(row)

    selected: list[dict[str, Any]] = []
    cursors = dict.fromkeys(RACE_LABELS, 0)
    while len(selected) < sample_size:
        progressed = False
        for race in RACE_LABELS:
            if len(selected) >= sample_size:
                break
            idx = cursors[race]
            if idx < len(buckets[race]):
                selected.append(buckets[race][idx])
                cursors[race] = idx + 1
                progressed = True
        if not progressed:
            break
    return selected


def fetch_fairface_from_hf(
    target_dir: Path | str = DEFAULT_FAIRFACE_TARGET_DIR,
    *,
    sample_size: int | None = 700,
    force: bool = False,
    progress_cb: ProgressCallback | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    """Fetch FairFace validation images and labels from Hugging Face with zero sign-in.

    Writes ``faces/val/*.jpg`` and ``fairface_label_val.csv`` in the exact schema
    expected by :func:`bias_aperture.ui.dataset_scanner.scan_local_fairface`.
    """
    resolved_target = Path(target_dir).resolve()
    required_count = sample_size if sample_size is not None else 10954

    if not force:
        existing = _scan_fairface(resolved_target)
        if (
            existing.get("available")
            and existing.get("image_count", 0) >= required_count
        ):
            _emit_progress(
                progress_cb,
                "fetch",
                100,
                f"Using cached FairFace dataset ({existing['image_count']:,} images).",
            )
            return {**existing, "cache_hit": True, "source": "local_cache"}

    _check_cancelled(cancel_event)
    _emit_progress(
        progress_cb,
        "fetch",
        5,
        "Querying Hugging Face FairFace validation metadata (no sign-in required)...",
    )

    # Probe first page to inspect features & total row count
    page_size = 100
    encoded_ds = urllib.parse.quote(HF_FAIRFACE_DATASET, safe="")
    first_url = (
        f"{HF_FAIRFACE_ROWS_URL}?dataset={encoded_ds}"
        f"&config={HF_FAIRFACE_CONFIG}&split={HF_FAIRFACE_SPLIT}"
        f"&offset=0&length={page_size}"
    )
    first_payload = _http_get_json(first_url, cancel_event=cancel_event)
    feature_maps = _decode_feature_maps(first_payload.get("features", []))
    total_available = int(first_payload.get("num_rows_total") or 10954)

    target_per_race = (
        (sample_size // len(RACE_LABELS)) + 1
        if sample_size is not None and sample_size < total_available
        else None
    )

    collected_rows: list[dict[str, Any]] = []
    race_counts: dict[str, int] = dict.fromkeys(RACE_LABELS, 0)

    def _ingest_page(payload: dict[str, Any]) -> None:
        for item in payload.get("rows", []):
            row_idx = int(item.get("row_idx", len(collected_rows)))
            raw = item.get("row", {})
            race = _normalize_label(raw.get("race"), feature_maps.get("race"))
            gender = _normalize_label(raw.get("gender"), feature_maps.get("gender"))
            age = _normalize_label(raw.get("age"), feature_maps.get("age"), is_age=True)
            img_info = raw.get("image") or {}
            img_src = img_info.get("src") if isinstance(img_info, dict) else None
            if (
                race not in RACE_LABELS
                or gender not in GENDER_LABELS
                or age not in AGE_LABELS
                or not img_src
            ):
                continue
            collected_rows.append(
                {
                    "row_idx": row_idx,
                    "filename": f"{row_idx + 1}.jpg",
                    "race": race,
                    "gender": gender,
                    "age": age,
                    "image_url": str(img_src),
                }
            )
            race_counts[race] += 1

    _ingest_page(first_payload)

    offset = page_size
    while offset < total_available:
        _check_cancelled(cancel_event)
        if target_per_race is not None and all(
            count >= target_per_race for count in race_counts.values()
        ):
            break

        page_url = (
            f"{HF_FAIRFACE_ROWS_URL}?dataset={encoded_ds}"
            f"&config={HF_FAIRFACE_CONFIG}&split={HF_FAIRFACE_SPLIT}"
            f"&offset={offset}&length={page_size}"
        )
        payload = _http_get_json(page_url, cancel_event=cancel_event)
        if not payload.get("rows"):
            break
        _ingest_page(payload)
        offset += page_size

        meta_pct = 5 + int(25 * min(1.0, offset / max(1, total_available)))
        _emit_progress(
            progress_cb,
            "fetch",
            meta_pct,
            f"Indexed {len(collected_rows):,} FairFace validation entries...",
        )

    selected = _select_stratified_rows(collected_rows, sample_size)
    if not selected:
        raise RuntimeError(
            "No valid FairFace validation rows were retrieved from Hugging Face."
        )

    images_dir = resolved_target / "faces" / "val"
    images_dir.mkdir(parents=True, exist_ok=True)
    labels_csv_path = resolved_target / "fairface_label_val.csv"

    def _download_one(row: dict[str, Any]) -> dict[str, Any]:
        _check_cancelled(cancel_event)
        dest = images_dir / row["filename"]
        if not dest.is_file() or dest.stat().st_size == 0:
            img_bytes = _http_download_bytes(
                row["image_url"], cancel_event=cancel_event
            )
            tmp_dest = dest.with_suffix(".tmp")
            tmp_dest.write_bytes(img_bytes)
            os.replace(tmp_dest, dest)
        return row

    total_dl = len(selected)
    completed = 0
    _emit_progress(
        progress_cb,
        "fetch",
        30,
        f"Downloading {total_dl:,} FairFace images into {resolved_target}...",
    )

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(_download_one, row) for row in selected]
        for fut in as_completed(futures):
            _check_cancelled(cancel_event)
            fut.result()
            completed += 1
            if completed % 25 == 0 or completed == total_dl:
                pct = 30 + int(65 * (completed / max(1, total_dl)))
                _emit_progress(
                    progress_cb,
                    "fetch",
                    pct,
                    f"Downloaded {completed:,}/{total_dl:,} FairFace images...",
                )

    # Write CSV deterministically ordered by row_idx
    selected_sorted = sorted(selected, key=lambda r: r["row_idx"])
    tmp_csv = labels_csv_path.with_suffix(".tmp")
    with tmp_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["file", "age", "gender", "race"])
        for row in selected_sorted:
            writer.writerow(
                [f"val/{row['filename']}", row["age"], row["gender"], row["race"]]
            )
    os.replace(tmp_csv, labels_csv_path)

    status = _scan_fairface(resolved_target)
    if not status.get("available"):
        reason = status.get("reason", "unknown error")
        raise RuntimeError(
            f"FairFace fetch completed to '{resolved_target}', "
            f"but validation scan failed: {reason}"
        )
    _emit_progress(
        progress_cb,
        "fetch",
        100,
        (
            f"FairFace ready ({status['image_count']:,} images, "
            f"{status['label_count']:,} labels)."
        ),
    )
    return {**status, "cache_hit": False, "source": "hf_fairface"}


def _safe_extract_zip(
    zip_path: Path,
    target_dir: Path,
    *,
    cancel_event: threading.Event | None = None,
) -> int:
    """Extract a zip archive into ``target_dir`` while blocking Zip-Slip traversal."""
    resolved_target = target_dir.resolve()
    extracted = 0
    with zipfile.ZipFile(zip_path, "r") as zf:
        members = zf.infolist()
        for member in members:
            _check_cancelled(cancel_event)
            if member.is_dir():
                continue
            dest = (resolved_target / member.filename).resolve()
            if not dest.is_relative_to(resolved_target):
                raise ValueError(
                    f"Blocked unsafe zip entry '{member.filename}' "
                    "escaping target directory."
                )
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(member, "r") as src, dest.open("wb") as dst:
                shutil.copyfileobj(src, dst)
            extracted += 1
    return extracted


def _normalize_extracted_layout(target_dir: Path) -> None:
    """Flatten one nested folder if a zip wrapped FairFace in a single directory."""
    if _scan_fairface(target_dir).get("available"):
        return
    children = [p for p in target_dir.iterdir() if p.is_dir()]
    if len(children) == 1:
        nested = children[0]
        if _scan_fairface(nested).get("available"):
            for item in nested.iterdir():
                dest = target_dir / item.name
                if not dest.exists():
                    shutil.move(str(item), str(dest))


def fetch_dataset_from_public_url(
    url: str,
    target_dir: Path | str = DEFAULT_FAIRFACE_TARGET_DIR,
    *,
    max_bytes: int = DEFAULT_MAX_ARCHIVE_BYTES,
    force: bool = False,
    progress_cb: ProgressCallback | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    """Download and safely extract a public HTTPS ZIP or Google Drive link."""
    resolved_target = Path(target_dir).resolve()
    if not force:
        existing = _scan_fairface(resolved_target)
        if existing.get("available"):
            _emit_progress(
                progress_cb,
                "fetch",
                100,
                f"Using existing local dataset ({existing['image_count']:,} images).",
            )
            return {**existing, "cache_hit": True, "source": "local_cache"}

    _check_cancelled(cancel_event)
    download_url, drive_id = rewrite_google_drive_url(url)
    validate_public_https_url(download_url)

    resolved_target.mkdir(parents=True, exist_ok=True)
    _emit_progress(
        progress_cb,
        "fetch",
        10,
        f"Downloading public dataset archive{' (Google Drive)' if drive_id else ''}...",
    )

    with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp_file:
        tmp_zip = Path(tmp_file.name)

    try:
        req = urllib.request.Request(
            download_url,
            headers={
                "User-Agent": "BiasAperture/1.0 (+https://github.com/fuseai-fellowship)"
            },
        )
        downloaded = 0
        with urllib.request.urlopen(req, timeout=60) as resp, tmp_zip.open("wb") as out:
            total_header = resp.headers.get("Content-Length")
            total_bytes = (
                int(total_header) if total_header and total_header.isdigit() else 0
            )
            chunk_size = 1024 * 256
            while True:
                _check_cancelled(cancel_event)
                chunk = resp.read(chunk_size)
                if not chunk:
                    break
                downloaded += len(chunk)
                if downloaded > max_bytes:
                    raise ValueError(
                        f"Archive exceeds maximum allowed size ({max_bytes} bytes)."
                    )
                out.write(chunk)
                if total_bytes > 0:
                    pct = 10 + int(65 * min(1.0, downloaded / total_bytes))
                    _emit_progress(
                        progress_cb,
                        "fetch",
                        pct,
                        f"Downloaded {downloaded / (1024 * 1024):.1f} MB...",
                    )

        # Detect HTML interstitial returned instead of ZIP (private/rate-limited Drive)
        with tmp_zip.open("rb") as head_f:
            magic = head_f.read(4)
        if magic[:2] != b"PK":
            raise RuntimeError(
                "Downloaded payload is not a valid ZIP archive. If using Google Drive, "
                "ensure sharing is set to 'Anyone with the link' for a .zip file."
            )

        _emit_progress(progress_cb, "fetch", 80, "Extracting archive safely...")
        _safe_extract_zip(tmp_zip, resolved_target, cancel_event=cancel_event)
        _normalize_extracted_layout(resolved_target)
    finally:
        tmp_zip.unlink(missing_ok=True)

    status = _scan_fairface(resolved_target)
    if not status.get("available"):
        raise RuntimeError(
            "Dataset archive extracted, but did not match expected FairFace structure "
            "(fairface_label_val.csv + val/ images)."
        )
    _emit_progress(
        progress_cb,
        "fetch",
        100,
        (
            f"Dataset ready ({status['image_count']:,} images, "
            f"{status['label_count']:,} labels)."
        ),
    )
    return {**status, "cache_hit": False, "source": "public_url"}

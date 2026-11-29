"""Offline unit tests for zero-sign-in dataset_fetcher security and behavior."""

from __future__ import annotations

import io
import json
import threading
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image

from bias_aperture.dataset_fetcher import (
    DirectAuditCancelledError,
    fetch_dataset_from_public_url,
    fetch_fairface_from_hf,
    rewrite_google_drive_url,
    validate_public_https_url,
)


def _make_jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), color=(120, 80, 60)).save(buf, format="JPEG")
    return buf.getvalue()


def test_validate_public_https_url_blocks_non_https_and_private_ips() -> None:
    with pytest.raises(ValueError, match="https://"):
        validate_public_https_url("http://example.com/data.zip")

    with pytest.raises(ValueError, match="Loopback"):
        validate_public_https_url("https://localhost/data.zip")

    with patch(
        "bias_aperture.dataset_fetcher.socket.getaddrinfo",
        return_value=[(2, 1, 6, "", ("127.0.0.1", 443))],
    ):
        with pytest.raises(ValueError, match="non-public"):
            validate_public_https_url("https://internal.example.com/data.zip")

    with patch(
        "bias_aperture.dataset_fetcher.socket.getaddrinfo",
        return_value=[(2, 1, 6, "", ("10.0.0.5", 443))],
    ):
        with pytest.raises(ValueError, match="non-public"):
            validate_public_https_url("https://private.example.com/data.zip")


def test_rewrite_google_drive_url() -> None:
    with patch(
        "bias_aperture.dataset_fetcher.socket.getaddrinfo",
        return_value=[(2, 1, 6, "", ("142.250.190.14", 443))],
    ):
        direct, file_id = rewrite_google_drive_url(
            "https://drive.google.com/file/d/1Z1RqRo0_JiavaZw2yzZG6WETdZQ8qX86/view?usp=sharing"
        )
    assert file_id == "1Z1RqRo0_JiavaZw2yzZG6WETdZQ8qX86"
    assert "drive.usercontent.google.com/download" in direct
    assert "confirm=t" in direct


def test_fetch_fairface_from_hf_stratified_mock(tmp_path: Path) -> None:
    races = [
        "East Asian",
        "Indian",
        "Black",
        "White",
        "Middle Eastern",
        "Latino_Hispanic",
        "Southeast Asian",
    ]
    rows = []
    for idx in range(21):
        rows.append(
            {
                "row_idx": idx,
                "row": {
                    "image": {"src": f"https://cdn.example.org/img_{idx}.jpg"},
                    "age": 8 if idx == 0 else 3,  # index 8 -> 'more than 70' -> '70+'
                    "gender": idx % 2,
                    "race": idx % 7,
                },
            }
        )
    payload = {
        "features": [
            {
                "name": "age",
                "type": {
                    "names": [
                        "0-2",
                        "3-9",
                        "10-19",
                        "20-29",
                        "30-39",
                        "40-49",
                        "50-59",
                        "60-69",
                        "more than 70",
                    ]
                },
            },
            {"name": "gender", "type": {"names": ["Male", "Female"]}},
            {"name": "race", "type": {"names": races}},
        ],
        "num_rows_total": 21,
        "rows": rows,
    }
    jpg_bytes = _make_jpeg_bytes()

    with (
        patch("bias_aperture.dataset_fetcher._http_get_json", return_value=payload),
        patch(
            "bias_aperture.dataset_fetcher._http_download_bytes", return_value=jpg_bytes
        ),
    ):
        result = fetch_fairface_from_hf(tmp_path, sample_size=14)

    assert result["available"] is True
    assert result["image_count"] == 14
    assert result["label_count"] == 14
    assert result["cache_hit"] is False
    csv_text = (tmp_path / "fairface_label_val.csv").read_text(encoding="utf-8")
    assert "70+" in csv_text
    assert "more than 70" not in csv_text

    # Second call hits local cache without HTTP
    cached = fetch_fairface_from_hf(tmp_path, sample_size=14)
    assert cached["cache_hit"] is True
    assert cached["source"] == "local_cache"


def test_fetch_fairface_from_hf_cancellation(tmp_path: Path) -> None:
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(DirectAuditCancelledError):
        fetch_fairface_from_hf(tmp_path, sample_size=7, cancel_event=cancel)


def test_fetch_dataset_from_public_url_blocks_zip_slip(tmp_path: Path) -> None:
    evil_zip = io.BytesIO()
    with zipfile.ZipFile(evil_zip, "w") as zf:
        zf.writestr("../../outside.txt", "pwned")
    evil_bytes = evil_zip.getvalue()

    class _FakeResp:
        headers = {"Content-Length": str(len(evil_bytes))}

        def __init__(self) -> None:
            self._stream = io.BytesIO(evil_bytes)

        def read(self, n: int = -1) -> bytes:
            return self._stream.read(n)

        def __enter__(self) -> _FakeResp:
            return self

        def __exit__(self, *args: object) -> None:
            return None

    with (
        patch(
            "bias_aperture.dataset_fetcher.socket.getaddrinfo",
            return_value=[(2, 1, 6, "", ("93.184.216.34", 443))],
        ),
        patch(
            "bias_aperture.dataset_fetcher.urllib.request.urlopen",
            return_value=_FakeResp(),
        ),
    ):
        with pytest.raises(ValueError, match="escaping target directory"):
            fetch_dataset_from_public_url("https://example.org/evil.zip", tmp_path)

    assert not (tmp_path.parent / "outside.txt").exists()


def test_fetch_dataset_from_public_url_valid_zip(tmp_path: Path) -> None:
    buf = io.BytesIO()
    jpg_bytes = _make_jpeg_bytes()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "bundle/fairface_label_val.csv",
            "file,age,gender,race\nval/1.jpg,20-29,Male,White\n",
        )
        zf.writestr("bundle/faces/val/1.jpg", jpg_bytes)
    zip_bytes = buf.getvalue()

    class _FakeResp:
        headers = {"Content-Length": str(len(zip_bytes))}

        def __init__(self) -> None:
            self._stream = io.BytesIO(zip_bytes)

        def read(self, n: int = -1) -> bytes:
            return self._stream.read(n)

        def __enter__(self) -> _FakeResp:
            return self

        def __exit__(self, *args: object) -> None:
            return None

    with (
        patch(
            "bias_aperture.dataset_fetcher.socket.getaddrinfo",
            return_value=[(2, 1, 6, "", ("93.184.216.34", 443))],
        ),
        patch(
            "bias_aperture.dataset_fetcher.urllib.request.urlopen",
            return_value=_FakeResp(),
        ),
    ):
        res = fetch_dataset_from_public_url(
            "https://example.org/fairface.zip", tmp_path
        )

    assert res["available"] is True
    assert res["image_count"] == 1
    assert json.dumps(res)  # JSON-serializable

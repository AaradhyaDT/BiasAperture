"""Local FairFace dataset scanner and compute capability detector for Audit Studio."""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path
from typing import Any

DEFAULT_FAIRFACE_CANDIDATES: tuple[str, ...] = (
    "data/fairface-img-margin025-trainval",
    "data/raw/fairface",
    "data/fairface",
)

_LABEL_CSV_CANDIDATES: tuple[str, ...] = (
    "data/fairface_label_val.csv",
    "fairface_label_val.csv",
)

_VAL_IMAGE_DIR_CANDIDATES: tuple[str, ...] = (
    "val",
    "faces/val",
    "face_images/val",
    "detected_faces/val",
)

_IMAGE_EXTENSIONS: frozenset[str] = frozenset({".jpg", ".jpeg", ".png"})

SETUP_GUIDE_PATH = "scripts/FAIRFACE_IMAGES_SETUP.md"


def detect_compute_capabilities() -> dict[str, Any]:
    """Detect PyTorch, Transformers, and GPU/CPU availability without heavy imports.

    Returns
    -------
    dict[str, Any]
        Dictionary describing ``torch_available``, ``transformers_available``,
        ``device`` (``"cuda"`` or ``"cpu"``), and ``hf_inference_ready``.
    """
    torch_available = importlib.util.find_spec("torch") is not None
    transformers_available = importlib.util.find_spec("transformers") is not None
    device = "cpu"

    if torch_available:
        try:
            import torch

            if torch.cuda.is_available():
                device = "cuda"
            elif hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
                device = "mps"
        except Exception:
            device = "cpu"

    return {
        "torch_available": torch_available,
        "transformers_available": transformers_available,
        "device": device,
        "hf_inference_ready": torch_available and transformers_available,
    }


def _display_path(path: Path, repo_root: Path) -> str:
    """Return a repo-relative POSIX path when inside ``repo_root``, else folder name."""
    try:
        return path.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        return path.name


def _count_csv_rows(csv_path: Path) -> int:
    """Count non-empty data rows in a CSV file excluding the header."""
    with csv_path.open("r", encoding="utf-8", errors="replace") as handle:
        header = handle.readline()
        if not header:
            return 0
        return sum(1 for line in handle if line.strip())


def _count_images(images_dir: Path) -> int:
    """Count image files directly inside ``images_dir``."""
    count = 0
    with os.scandir(images_dir) as entries:
        for entry in entries:
            if not entry.is_file():
                continue
            if os.path.splitext(entry.name)[1].lower() in _IMAGE_EXTENSIONS:
                count += 1
    return count


def scan_local_fairface(
    repo_root: Path | None = None,
    custom_root: Path | None = None,
) -> dict[str, Any]:
    """Scan local directories for the FairFace validation split.

    Parameters
    ----------
    repo_root : Path | None
        Repository root directory used to resolve default ``data/`` candidates.
        Defaults to the project root inferred from this module's path, then
        the working directory, where direct audits save downloaded images.
    custom_root : Path | None
        Optional explicit directory to inspect instead of default candidates.

    Returns
    -------
    dict[str, Any]
        Structured dataset availability payload containing ``available``,
        ``dataset_root``, ``labels_csv``, ``images_dir``, ``label_count``,
        ``image_count``, compute capabilities, ``setup_guide``, and
        human-readable status/reason fields.
    """
    resolved_root = (repo_root or Path(__file__).resolve().parents[3]).resolve()
    capabilities = detect_compute_capabilities()

    candidates: list[Path] = []
    if custom_root is not None:
        candidates.append(custom_root.resolve())
    else:
        env_root = os.environ.get("BIAS_APERTURE_FAIRFACE_ROOT", "").strip()
        if env_root:
            candidates.append(Path(env_root).expanduser().resolve())
        for rel in DEFAULT_FAIRFACE_CANDIDATES:
            candidates.append((resolved_root / rel).resolve())
        if repo_root is None:
            # An installed package has no data/ beside it; downloads go to the cwd.
            candidates.extend(
                Path(rel).resolve() for rel in DEFAULT_FAIRFACE_CANDIDATES
            )

    for root_dir in candidates:
        if not root_dir.is_dir():
            continue

        labels_csv = next(
            (
                root_dir / rel
                for rel in _LABEL_CSV_CANDIDATES
                if (root_dir / rel).is_file()
            ),
            None,
        )
        images_dir = next(
            (
                root_dir / rel
                for rel in _VAL_IMAGE_DIR_CANDIDATES
                if (root_dir / rel).is_dir()
            ),
            None,
        )

        if labels_csv is None or images_dir is None:
            continue

        label_count = _count_csv_rows(labels_csv)
        image_count = _count_images(images_dir)
        if label_count > 0 and image_count > 0:
            if repo_root is None and not root_dir.is_relative_to(resolved_root):
                resolved_root = Path.cwd()
            display_root = _display_path(root_dir, resolved_root)
            return {
                "available": True,
                "dataset_root": display_root,
                "resolved_dataset_root": str(root_dir),
                "labels_csv": _display_path(labels_csv, resolved_root),
                "images_dir": _display_path(images_dir, resolved_root),
                "label_count": label_count,
                "image_count": image_count,
                "setup_guide": SETUP_GUIDE_PATH,
                "expected_paths": list(DEFAULT_FAIRFACE_CANDIDATES),
                "status_message": (
                    f"Local FairFace validation split detected "
                    f"({image_count:,} images, {label_count:,} labels)."
                ),
                **capabilities,
            }

    return {
        "available": False,
        "dataset_root": None,
        "labels_csv": None,
        "images_dir": None,
        "label_count": 0,
        "image_count": 0,
        "setup_guide": SETUP_GUIDE_PATH,
        "expected_paths": list(DEFAULT_FAIRFACE_CANDIDATES),
        "reason": (
            "FairFace validation labels (fairface_label_val.csv) and val/ images "
            "were not found in standard local data/ folders. Follow "
            f"{SETUP_GUIDE_PATH} or use Predictions CSV."
        ),
        **capabilities,
    }

"""Version-specific Marker adapter; no model/network imports at module import."""

from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
import os

MODEL_REPO = "datalab-to/surya_layout2"
MODEL_REVISION = "0aee81d5fd9275c0582e545bf3a56944b1e75679"
MODEL_FILES = ("config.json", "rfdetr_layout.pth", "order/config.json", "order/order_ar.pt")
FONT_URL = "https://github.com/satbyy/go-noto-universal/releases/download/v7.0/GoNotoCurrent-Regular.ttf"
FONT_SHA256 = "882afbab965608c2d2bc627fd8016b962aa5a6be2d358f9de24a7b5967c5632e"
MARKER_CONFIG = {
    "mode": "fast",
    "disable_ocr": True,
    "use_llm": False,
    "extract_images": True,
    "paginate_output": True,
    "html_tables_in_markdown": True,
    "keep_pageheader_in_output": True,
    "keep_pagefooter_in_output": True,
    "pdftext_workers": 1,
}


def prepare_model(destination: Path) -> Path:
    """Explicit setup-only model download at an immutable upstream revision."""
    from huggingface_hub import snapshot_download
    from .storage import atomic_bytes, atomic_json, sha256
    from urllib.request import urlopen

    destination = destination.resolve()
    snapshot_download(
        repo_id=MODEL_REPO, revision=MODEL_REVISION,
        allow_patterns=[*MODEL_FILES, "LICENSE", "README.md"],
        local_dir=destination,
    )
    font_path = destination / "GoNotoCurrent-Regular.ttf"
    if not font_path.exists():
        with urlopen(FONT_URL, timeout=60) as response:
            atomic_bytes(font_path, response.read())
    if sha256(font_path) != FONT_SHA256:
        raise ValueError("Downloaded font differs from the tested v7.0 checksum")
    atomic_json(destination / "identity.json", {
        "repo": MODEL_REPO, "revision": MODEL_REVISION,
        "files": {name: sha256(destination / name) for name in MODEL_FILES},
        "font": {"filename": font_path.name, "url": FONT_URL, "sha256": sha256(font_path)},
    })
    return destination


def verify_model(directory: Path) -> dict:
    import json
    from .storage import sha256

    identity = json.loads((directory / "identity.json").read_text(encoding="utf-8"))
    if identity["repo"] != MODEL_REPO or identity["revision"] != MODEL_REVISION:
        raise ValueError("Layout model identity differs from the pinned profile")
    if set(identity["files"]) != set(MODEL_FILES):
        raise ValueError("Layout model file inventory differs from the pinned profile")
    for name, digest in identity["files"].items():
        if sha256(directory / name) != digest:
            raise ValueError(f"Layout model checksum mismatch: {name}")
    if identity["font"]["filename"] != "GoNotoCurrent-Regular.ttf":
        raise ValueError("Unexpected font identity")
    if identity["font"]["sha256"] != FONT_SHA256 or sha256(directory / identity["font"]["filename"]) != FONT_SHA256:
        raise ValueError("Font checksum mismatch")
    return identity


class _LocalFastLayout:
    """Use Surya's own detector/postprocessing in-process for one sequential core.

    Surya 0.22.1's public FastLayoutPredictor otherwise spawns a persistent HTTP
    helper. This version-pinned bridge calls the same load_detector/detect and
    build_layout_result primitives, avoiding a service lifecycle and uploads.
    Learned order runs only when Marker requests it (e.g. textless pages).
    """

    def __init__(self, directory: Path):
        from surya.common.rfdetr_torch import load_detector
        self.model = load_detector(str(directory), num_threads=2, device="cpu")
        self.directory = directory
        self.order_model = None

    def __call__(self, images, threshold=None, batch_size=None, use_order=None):
        from surya.fast_layout import build_layout_result
        if use_order and self.order_model is None:
            from surya.common.order.predictor import OrderPredictor
            self.order_model = OrderPredictor(str(self.directory / "order"), device="cpu")
        detections = self.model.detect(
            images, threshold=0.4 if threshold is None else threshold,
            batch_size=batch_size or 2, return_features=bool(use_order),
        )
        return [build_layout_result(image, detection, self.order_model if use_order else None)
                for image, detection in zip(images, detections, strict=True)]


_LOADED: dict = {}


@dataclass
class MarkerEvidence:
    raw: dict
    markdown: str
    images: dict[str, bytes]


def load_runtime(model_dir: Path) -> dict:
    """Verify pins/model, set the safe environment, import and load models once.

    Callers can run this before any document attempt so native-library, policy
    or model-load failures surface as run-level problems.
    """
    for package, expected in (("marker-pdf", "2.0.0"), ("surya-ocr", "0.22.1")):
        if version(package) != expected:
            raise RuntimeError(f"Adapter requires {package}=={expected}")
    verify_model(model_dir)
    # Set before importing Surya/settings. Fail closed even if a notebook has
    # already imported them: below we also inspect the resulting settings.
    os.environ.update({
        "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
        "SURYA_INFERENCE_AUTOSTART": "false",
        "FAST_LAYOUT_SERVER_AUTOSTART": "false",
        "OCR_ERROR_SERVER_AUTOSTART": "false",
        "DETECTOR_SERVER_AUTOSTART": "false",
        "FONT_PATH": str(model_dir / "GoNotoCurrent-Regular.ttf"),
        "OUTPUT_IMAGE_FORMAT": "PNG",
    })
    from marker.models import create_model_dict
    from marker.settings import settings as marker_settings
    from surya.settings import settings

    if (marker_settings.FONT_PATH != os.environ["FONT_PATH"] or
            marker_settings.OUTPUT_IMAGE_FORMAT != "PNG"):
        raise RuntimeError("Restart the kernel: Marker was imported before safe setup")

    if any(getattr(settings, field) for field in (
        "SURYA_INFERENCE_URL", "FAST_LAYOUT_SERVER_URL",
        "OCR_ERROR_SERVER_URL", "DETECTOR_SERVER_URL",
    )):
        raise RuntimeError("External inference endpoints are forbidden in this profile")
    if any(getattr(settings, field) for field in (
        "SURYA_INFERENCE_AUTOSTART", "FAST_LAYOUT_SERVER_AUTOSTART",
        "OCR_ERROR_SERVER_AUTOSTART", "DETECTOR_SERVER_AUTOSTART",
    )):
        raise RuntimeError("Restart the kernel: Surya was imported before safe setup")
    key = str(Path(model_dir).resolve())
    if key not in _LOADED:
        # Load once per process; Marker's own multi-file CLI reuses one model
        # dict across documents. A sequential batch must not reload per PDF.
        artifacts = create_model_dict()
        artifacts["fast_layout_model"] = _LocalFastLayout(model_dir)
        _LOADED.clear()
        _LOADED[key] = artifacts
    return _LOADED[key]


def extract(pdf: Path, model_dir: Path) -> MarkerEvidence:
    """One extraction, two upstream renderers, local CPU, no OCR/LLM service."""
    import io

    artifacts = load_runtime(model_dir)
    from marker.converters.pdf import PdfConverter
    from marker.renderers.json import JSONRenderer
    from marker.renderers.markdown import MarkdownRenderer
    config = dict(MARKER_CONFIG)
    converter = PdfConverter(artifact_dict=artifacts, config=config, llm_service=None)
    if converter.llm_service is not None:
        raise RuntimeError("An LLM service was unexpectedly initialized")
    document = converter.build_document(str(pdf))
    raw = JSONRenderer(config)(document).model_dump(mode="json")
    rendered = MarkdownRenderer(config)(document)
    images = {}
    for name, image in rendered.images.items():
        stream = io.BytesIO()
        image.save(stream, format="PNG")
        images[name] = stream.getvalue()
    return MarkerEvidence(raw, rendered.markdown, images)

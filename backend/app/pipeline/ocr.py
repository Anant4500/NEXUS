"""
OCR ingestion for scanned FIRs and station-diary pages.

A great deal of the record an investigator actually holds is paper: a scanned
FIR, a photographed diary page, a fax of a seizure memo. None of it is
machine-readable until it goes through OCR, so the pipeline treats a scan as a
first-class source rather than assuming clean digital text.

Capability detection is deliberate. Tesseract and its language packs may or may
not be installed on any given machine, and a demo must not die because they are
absent. `capabilities()` reports exactly what is available, `ocr_document()`
degrades gracefully, and the console surfaces the result either way.

Installing Hindi, Marathi and Urdu support:
    Windows  run the Tesseract installer again and tick these languages under
             "Additional language data"
    macOS    brew install tesseract tesseract-lang
    Debian   apt-get install tesseract-ocr tesseract-ocr-hin tesseract-ocr-mar
             tesseract-ocr-urd
    Python   pip install pytesseract pillow
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass, asdict
from functools import lru_cache


@dataclass
class OcrResult:
    path: str
    text: str
    mean_confidence: float
    languages: str
    engine: str
    ok: bool
    error: str = ""

    def dict(self):
        return asdict(self)


# Languages NEXUS reads, in Tesseract's names.
LANGUAGES = ("eng", "hin", "mar", "urd")
PAGE_TIMEOUT = 120  # seconds; a page that takes longer is reported as failed


def tesseract_path() -> str | None:
    """Where the tesseract program is. Its Windows installer does not put it
    on the PATH, so the folders it installs to are checked as well."""
    from ..core.config import get_settings

    configured = get_settings().tesseract_cmd
    if configured:
        return configured if os.path.isfile(configured) else None
    found = shutil.which("tesseract")
    if found or os.name != "nt":
        return found
    for base, *rest in (("ProgramFiles",), ("ProgramFiles(x86)",), ("LOCALAPPDATA", "Programs")):
        folder = os.environ.get(base)
        path = os.path.join(folder, *rest, "Tesseract-OCR", "tesseract.exe") if folder else ""
        if path and os.path.isfile(path):
            return path
    return None


@lru_cache(maxsize=1)
def capabilities() -> dict:
    """What OCR support exists on this machine (checked once per start)."""
    binary = tesseract_path()
    langs: list[str] = []
    version = ""
    if binary:
        try:
            langs = [l.strip() for l in subprocess.run(
                [binary, "--list-langs"], capture_output=True, text=True, timeout=20
            ).stdout.splitlines()[1:] if l.strip()]
            version = subprocess.run(
                [binary, "--version"], capture_output=True, text=True, timeout=20
            ).stdout.splitlines()[0]
        except Exception:
            pass
    try:
        import pytesseract
        if binary:
            pytesseract.pytesseract.tesseract_cmd = binary
        has_py = True
    except Exception:
        has_py = False
    try:
        import PIL  # noqa: F401
        has_pil = True
    except Exception:
        has_pil = False
    return {
        "tesseract": bool(binary), "tesseract_version": version,
        "languages": langs, "hindi_available": "hin" in langs,
        "pytesseract": has_py, "pillow": has_pil,
        "available": bool(binary) and has_pil and has_py,
        "note": ("Devanagari OCR needs the 'hin' language pack; without it "
                 "scanned Hindi pages are skipped rather than mis-read.")
        if "hin" not in langs else "",
    }


def preferred_languages() -> str:
    """All installed languages that NEXUS reads, e.g. ``eng+hin``."""
    installed = capabilities().get("languages") or []
    return "+".join(l for l in LANGUAGES if l in installed) or "eng"


# A page of A3 at 600 dpi has 70 million dots. A picture can claim far more in
# a file of a few kilobytes, and unpacked it would fill the memory.
MAX_DOTS = 80_000_000
FORMATS = ("PNG", "JPEG", "TIFF")  # Pillow opens dozens more, with faults of their own


def _ocr_image(img, langs: str, label: str) -> OcrResult:
    """Shared OCR core for an already-opened PIL image."""
    import pytesseract
    from PIL import Image  # for Image.LANCZOS below
    # modest preprocessing: greyscale and upscale small scans, which is where
    # most of the accuracy on a phone photo of a page comes from
    img = img.convert("L")
    if min(img.size) < 1200 and img.width * img.height * 4 <= MAX_DOTS:
        img = img.resize((img.width * 2, img.height * 2), Image.LANCZOS)
    text = pytesseract.image_to_string(img, lang=langs, timeout=PAGE_TIMEOUT)
    data = pytesseract.image_to_data(img, lang=langs, timeout=PAGE_TIMEOUT,
                                     output_type=pytesseract.Output.DICT)
    confs = [int(c) for c in data.get("conf", []) if str(c).lstrip("-").isdigit()
             and int(c) >= 0]
    mean = round(sum(confs) / len(confs) / 100, 3) if confs else 0.0
    # Urdu text comes with invisible left/right marks that would hide numbers
    # and dates from every search.
    text = re.sub("[\u200e\u200f\u202a-\u202e\u2066-\u2069]", "", text)
    return OcrResult(label, text.strip(), mean, langs, "tesseract", True)


def ocr_bytes(data: bytes, label: str = "memory",
              languages: str | None = None) -> OcrResult:
    """OCR an in-memory image (PNG/JPEG/TIFF bytes). Used for scanned PDF
    pages (rendered by the PDF rasterizer) and image uploads."""
    caps = capabilities()
    langs = languages or preferred_languages()
    if not caps["available"]:
        return OcrResult(label, "", 0.0, langs, "none", False,
                         "Tesseract or Pillow not installed on this machine")
    try:
        from PIL import Image
        import io
        img = Image.open(io.BytesIO(data), formats=FORMATS)
        if img.width * img.height > MAX_DOTS:
            return OcrResult(label, "", 0.0, langs, "tesseract", False,
                             f"the picture is too large ({img.width} x {img.height} dots). Save it smaller and upload it again.")
        return _ocr_image(img, langs, label)
    except Exception as e:                                 # pragma: no cover
        return OcrResult(label, "", 0.0, langs, "tesseract", False, str(e))


def ocr_document(path: str, languages: str | None = None) -> OcrResult:
    caps = capabilities()
    langs = languages or preferred_languages()
    if not caps["available"]:
        return OcrResult(path, "", 0.0, langs, "none", False,
                         "Tesseract or Pillow not installed on this machine")
    try:
        from PIL import Image
        return _ocr_image(Image.open(path), langs, path)
    except Exception as e:                                 # pragma: no cover
        return OcrResult(path, "", 0.0, langs, "tesseract", False, str(e))


def ocr_folder(folder: str) -> list[OcrResult]:
    if not os.path.isdir(folder):
        return []
    out = []
    for name in sorted(os.listdir(folder)):
        if name.lower().endswith((".png", ".jpg", ".jpeg", ".tif", ".tiff")):
            out.append(ocr_document(os.path.join(folder, name)))
    return out

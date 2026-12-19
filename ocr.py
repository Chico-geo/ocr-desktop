"""Tesseract discovery, image recognition and UTF-8 export."""

from io import BytesIO
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import NamedTemporaryFile

from PIL import Image, ImageOps, UnidentifiedImageError


class OcrError(Exception):
    """A problem the user can resolve from the desktop interface."""


def run_tesseract(arguments, *, timeout, image=None):
    override = os.environ.get("TESSERACT_CMD", "").strip()
    executable = shutil.which(override or "tesseract")
    if not executable:
        raise OcrError("Install Tesseract and add it to PATH, or set TESSERACT_CMD to its executable.")
    try:
        result = subprocess.run(
            [executable, *arguments],
            input=image,
            capture_output=True,
            timeout=timeout,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as exc:
        raise OcrError("Tesseract timed out. Try a smaller image or reload the language packs.") from exc
    except OSError as exc:
        raise OcrError(f"Could not start Tesseract: {exc}") from exc
    if result.returncode:
        details = result.stderr.decode("utf-8", errors="replace").strip()
        raise OcrError(details or f"Tesseract exited with code {result.returncode}.")
    return result.stdout.decode("utf-8", errors="replace")


def installed_languages():
    lines = run_tesseract(["--list-langs"], timeout=10).splitlines()
    languages = sorted(
        line for line in map(str.strip, lines[1:]) if line and line != "osd"
    )
    if not languages:
        raise OcrError("No OCR language packs were found. Install at least one Tesseract language pack.")
    return languages


def recognize_image(image_path, language, *, preprocess=None, options=()):
    try:
        with Image.open(image_path) as source, BytesIO() as data:
            with ImageOps.exif_transpose(source) as oriented:
                with oriented.convert("RGB") as image:
                    if preprocess is None:
                        image.save(data, format="PNG", dpi=(300, 300))
                    else:
                        with preprocess(image) as processed:
                            processed.save(data, format="PNG", dpi=(300, 300))
            image_bytes = data.getvalue()
    except FileNotFoundError as exc:
        raise OcrError("The image was not found. Choose it again.") from exc
    except (UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise OcrError("Pillow could not open this image. Try a valid PNG, JPEG, BMP or TIFF.") from exc
    except OSError as exc:
        raise OcrError(f"Could not read the image: {exc}") from exc

    return run_tesseract(["stdin", "stdout", "-l", language, *options], image=image_bytes, timeout=60)


def extract_text(image_path, language):
    return recognize_image(image_path, language).strip()


def save_text(path, text, *, overwrite=False):
    """Write UTF-8, preserving an existing file unless the user confirms replacement."""
    path = Path(path)
    if not overwrite:
        with path.open("x", encoding="utf-8") as output:
            output.write(text)
        return

    temporary_path = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as output:
            temporary_path = Path(output.name)
            output.write(text)
        temporary_path.replace(path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)

"""Recover source code from a screenshot and suggest an export format."""

import ast
import json
from pathlib import Path
import re
from statistics import median
from xml.etree import ElementTree

from PIL import ImageChops, ImageDraw, ImageOps

from ocr import OcrError, recognize_image


EXTENSIONS = {
    "Python": ".py", "HTML": ".html", "JavaScript": ".js", "TypeScript": ".ts",
    "CSS": ".css", "JSON": ".json", "SQL": ".sql", "C": ".c", "C++": ".cpp",
    "Java": ".java", "Plain text": ".txt",
}

SIGNATURES = (
    ("HTML", r"(?im)<!doctype\s+html\b|</?(?:html|head|body|div|main|section|p|span|form|h[1-6])\b[^>]*>|</[a-z][\w-]*\s*>"),
    ("Java", r"(?m)\bpublic\s+static\s+void\s+main\s*\(|^\s*(?:package\s+[\w.]+;|import\s+java\.)"),
    ("C++", r"(?m)\bstd::|^\s*#\s*include\s*<(?:iostream|vector|string)>"),
    ("C", r"(?m)^\s*#\s*include\b|\bint\s+main\s*\("),
    ("TypeScript", r"(?m)^\s*(?:export\s+)?(?:interface\s+\w+\s*\{|type\s+\w+\s*=)|\b(?:const|let|var)\s+\w+\s*:\s*[\w<>\[\]|]+\s*="),
    ("JavaScript", r"(?m)\b(?:const|let|var)\s+\w+\s*=|\bfunction\s+\w*\s*\(|=>|\bconsole\.log\s*\("),
    ("Python", r"(?m)^\s*(?:async\s+)?def\s+\w+\s*\(|^\s*from\s+[\w.]+\s+import\b|^\s*import\s+[\w.]+\s*$|^\s*(?:if|for|while|class|with)\b[^\n]*:\s*$"),
    ("SQL", r"(?im)^\s*(?:select\b[\s\S]*?\bfrom\b|create\s+table\b|insert\s+into\b|update\b[^\n]*\bset\b|delete\s+from\b)"),
    ("CSS", r"(?m)(?:^|})[ \t]*[.#:\w][^{;\n]*\{\s*[-\w]+\s*:\s*[^;{}]+[;}]"),
)
FILENAME_COMMENT = re.compile(
    r"(?:#|//|<!--|/\*|--)\s*([\w-][\w.-]*\.[a-zA-Z0-9]+)\s*(?:-->|\*/)?"
)


def filename_hint(text, language):
    first_line = next((line.strip() for line in text.splitlines() if line.strip()), "")
    match = FILENAME_COMMENT.fullmatch(first_line)
    if match and Path(match[1]).suffix.lower() == EXTENSIONS[language]:
        return match[1]
    return None


def detect_language(text):
    for language in EXTENSIONS:
        if language != "Plain text" and filename_hint(text, language):
            return language
    if text.lstrip().startswith(("{", "[")):
        try:
            json.loads(text)
            return "JSON"
        except ValueError:
            pass
    for language, pattern in SIGNATURES:
        if re.search(pattern, text):
            return language
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return "Plain text"
    if any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in {"print", "range", "len"}
        for node in ast.walk(tree)
    ):
        return "Python"
    return "Plain text"


def window_controls_bottom(editor):
    """Find the row of three colored window controls above a framed editor."""
    width, height = editor.size
    last_control_row = -1
    with editor.crop((0, 0, width // 5, height // 8)) as corner:
        colors = corner.load()
        for y in range(corner.height):
            runs = []
            start = None
            for x in range(corner.width):
                red, green, blue = colors[x, y]
                saturated = max(red, green, blue) - min(red, green, blue) > 105
                if saturated and start is None:
                    start = x
                if not saturated and start is not None:
                    if x - start >= 8:
                        runs.append((start, x))
                    start = None
            if len(runs) == 3:
                widths = [right - left for left, right in runs]
                gaps = [runs[1][0] - runs[0][1], runs[2][0] - runs[1][1]]
                if max(widths) - min(widths) <= 5 and abs(gaps[0] - gaps[1]) <= 5:
                    last_control_row = y
    return min(height // 8, last_control_row + 8) if last_control_row >= 0 else 0


def prepare_code_image(image):
    """Normalize code colors and isolate a dark editor from a light frame."""
    gray = image.convert("L")
    width, height = gray.size
    with gray.crop((width // 4, height // 4, 3 * width // 4, 3 * height // 4)) as center:
        histogram = center.histogram()
    common = max(range(256), key=histogram.__getitem__)
    if common >= 96:
        return ImageOps.expand(ImageOps.autocontrast(gray), border=12, fill=255)

    with gray.point(lambda value: 0 if value <= common + 18 else 255) as background:
        seed = next(
            ((x, height // 2) for x in range(width // 2, width // 4, -1)
             if background.getpixel((x, height // 2)) == 0),
            None,
        )
        bounds = None
        if seed:
            ImageDraw.floodfill(background, seed, 128)
            with background.point(lambda value: 255 if value == 128 else 0) as panel:
                bounds = panel.getbbox()
    if bounds and (bounds[2] - bounds[0] < width // 2 or bounds[3] - bounds[1] < height // 2):
        bounds = None

    # Using the brightest channel retains contrast in saturated syntax colors.
    with image.crop(bounds or (0, 0, width, height)) as editor:
        top = window_controls_bottom(editor) if bounds and bounds != (0, 0, width, height) else 0
        with editor.crop((0, top, editor.width, editor.height)) as content:
            red, green, blue = content.split()
        brightest = ImageChops.lighter(ImageChops.lighter(red, green), blue)
        gray = ImageOps.invert(ImageOps.autocontrast(brightest, cutoff=(0, 0.1)))
    return gray if top else ImageOps.expand(gray, border=12, fill=255)


def restore_layout(hocr):
    """Use character centers to recover monospaced indentation and spaces."""
    lines = []
    advances = []
    for line in ElementTree.fromstring(hocr).iter():
        if line.get("class") != "ocr_line":
            continue
        glyphs = []
        for word in line:
            centers = []
            for glyph in word:
                box = re.search(r"\bx_bboxes (\d+) (\d+) (\d+) (\d+)", glyph.get("title", ""))
                if box and glyph.text:
                    left, _, right, _ = map(int, box.groups())
                    centers.append((left + right) / 2)
                    glyphs.append((left, right, glyph.text))
            advances.extend(right - left for left, right in zip(centers, centers[1:]) if right > left)
        if glyphs:
            top = int(line.get("title").split()[2])
            lines.append((top, glyphs))
    if not lines:
        return ""

    lines.sort(key=lambda line: line[0])
    row_steps = [current[0] - previous[0] for previous, current in zip(lines, lines[1:])]
    usual_step = median([step for step in row_steps if step > 0] or [1])
    pitch = max(1, median(advances)) if advances else max(1, usual_step / 2)
    first_left = min(glyphs[0][0] for _, glyphs in lines)
    origin = median(
        left + min(right - left, pitch) / 2
        for _, glyphs in lines
        for left, right, _ in glyphs[:1]
        if left <= first_left + pitch / 2
    )
    output = []
    for index, (top, glyphs) in enumerate(lines):
        if index:
            blank_lines = max(0, round((top - lines[index - 1][0]) / usual_step) - 1)
            output.extend([""] * blank_lines)
        parts = []
        next_column = 0
        for left, right, character in glyphs:
            center = left + min(right - left, pitch) / 2
            column = round((center - origin) / pitch)
            parts.extend((" " * max(0, column - next_column), character))
            next_column = max(column, next_column) + len(character)
        output.append("".join(parts))
    return "\n".join(output) + "\n"


def extract_code(image_path, language):
    hocr = recognize_image(
        image_path,
        language,
        preprocess=prepare_code_image,
        options=(
            "--psm", "6",
            "-c", "tessedit_create_hocr=1",
            "-c", "hocr_char_boxes=1",
            "-c", "load_system_dawg=0",
            "-c", "load_freq_dawg=0",
        ),
    )
    try:
        return restore_layout(hocr)
    except ElementTree.ParseError as exc:
        raise OcrError("Tesseract could not return character positions for this image.") from exc

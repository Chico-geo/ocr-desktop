import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from ocr import OcrError, extract_text, installed_languages, save_text


class OcrTests(unittest.TestCase):
    def test_missing_engine(self):
        with patch("ocr.shutil.which", return_value=None):
            with self.assertRaisesRegex(OcrError, "Install Tesseract"):
                installed_languages()

    def test_custom_executable_and_pack_discovery(self):
        reply = subprocess.CompletedProcess([], 0, b"List of languages:\nosd\nfra\neng\n", b"")
        with patch.dict(os.environ, {"TESSERACT_CMD": "custom-tesseract"}), \
             patch("ocr.shutil.which", return_value="resolved-tesseract") as which, \
             patch("ocr.subprocess.run", return_value=reply) as run:
            self.assertEqual(installed_languages(), ["eng", "fra"])
            which.assert_called_once_with("custom-tesseract")
            self.assertEqual(run.call_args.args[0], ["resolved-tesseract", "--list-langs"])

    def test_missing_language_packs(self):
        with patch("ocr.run_tesseract", return_value="List of languages:\nosd\n"):
            with self.assertRaisesRegex(OcrError, "No OCR language packs"):
                installed_languages()

    def test_missing_and_corrupt_images(self):
        with tempfile.TemporaryDirectory() as folder:
            bad_image = Path(folder) / "corrupt.png"
            with self.assertRaisesRegex(OcrError, "not found"):
                extract_text(bad_image, "eng")
            bad_image.write_bytes(b"not an image")
            with self.assertRaisesRegex(OcrError, "could not open"):
                extract_text(bad_image, "eng")

    def test_language_and_timeout_reach_tesseract(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.png"
            with Image.new("RGB", (40, 40), "white") as image:
                image.save(path)
            with patch("ocr.run_tesseract", return_value="  École\n") as run:
                self.assertEqual(extract_text(path, "fra"), "École")
                self.assertEqual(run.call_args.args[0], ["stdin", "stdout", "-l", "fra"])
                self.assertEqual(run.call_args.kwargs["timeout"], 60)
                self.assertTrue(run.call_args.kwargs["image"].startswith(b"\x89PNG"))
        with patch("ocr.shutil.which", return_value="tesseract"), \
             patch("ocr.subprocess.run", side_effect=subprocess.TimeoutExpired("tesseract", 60)):
            with self.assertRaisesRegex(OcrError, "timed out"):
                installed_languages()

    def test_engine_error(self):
        reply = subprocess.CompletedProcess([], 1, b"", b"Error opening data file")
        with patch("ocr.shutil.which", return_value="tesseract"), \
             patch("ocr.subprocess.run", return_value=reply):
            with self.assertRaisesRegex(OcrError, "Error opening data file"):
                installed_languages()

    def test_utf8_and_overwrite_protection(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "example.txt"
            save_text(path, "École, mécanique")
            self.assertEqual(path.read_bytes(), "École, mécanique".encode("utf-8"))
            with self.assertRaises(FileExistsError):
                save_text(path, "replacement")
            self.assertEqual(path.read_text(encoding="utf-8"), "École, mécanique")
            save_text(path, "replacement", overwrite=True)
            self.assertEqual(path.read_text(encoding="utf-8"), "replacement")

    def test_missing_output_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(OSError):
                save_text(Path(folder) / "missing" / "output.txt", "content")


@unittest.skipUnless(os.getenv("OCR_INTEGRATION") == "1", "requires Tesseract and a GUI")
class IntegrationTests(unittest.TestCase):
    def test_english_and_french_engine(self):
        examples = Path(__file__).resolve().parents[1] / "examples"
        self.assertTrue({"eng", "fra"} <= set(installed_languages()))
        self.assertIn("LOCAL IMAGE RECOGNITION", extract_text(examples / "english.png", "eng"))
        self.assertIn("École de mécanique", extract_text(examples / "french.png", "fra"))

    def test_desktop_workflow(self):
        import tkinter as tk
        import time

        from main import OcrApp

        def settle(root, app):
            deadline = time.monotonic() + 25
            while app.job is not None and time.monotonic() < deadline:
                root.update()
                time.sleep(0.02)
            self.assertIsNone(app.job, "OCR worker did not finish")

        examples = Path(__file__).resolve().parents[1] / "examples"
        english = str(examples / "english.png")
        french = str(examples / "french.png")
        root = tk.Tk()
        root.report_callback_exception = lambda *_: self.fail("Unhandled Tk callback exception")
        app = OcrApp(root)

        try:
            settle(root, app)
            with patch("main.filedialog.askopenfilename", side_effect=[english, french, ""]):
                app.choose_image()
                app.choose_image()
                app.choose_image()
            self.assertEqual(app.image_path.get(), french)
            app.language.set("French (fra)")
            app.extract()
            settle(root, app)
            self.assertIn("École de mécanique", app.preview.get("1.0", "end"))
            with tempfile.TemporaryDirectory() as folder:
                destination = Path(folder) / "ocr.txt"
                with patch("main.filedialog.asksaveasfilename", side_effect=["", str(destination)]):
                    app.save()
                    self.assertFalse(destination.exists())
                    app.save()
                self.assertIn("École de mécanique", destination.read_text(encoding="utf-8"))
                destination.write_text("preserve", encoding="utf-8")
                with patch("main.filedialog.asksaveasfilename", return_value=str(destination)), \
                     patch("main.messagebox.askyesno", return_value=False):
                    app.save()
                self.assertEqual(destination.read_text(encoding="utf-8"), "preserve")
        finally:
            app.close()

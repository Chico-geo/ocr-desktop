import unittest
from xml.etree.ElementTree import Element, SubElement, tostring

from code_ocr import detect_language, filename_hint, restore_layout


class CodeOcrTests(unittest.TestCase):
    def test_layout_preserves_nested_indentation_and_string_spacing(self):
        source = (
            "def greet():",
            "    for item in items:",
            '        print("a  b")',
            "",
            "greet()",
        )
        page = Element("div")
        for row, text in enumerate(source):
            if not text:
                continue
            top = 20 * row
            line = SubElement(page, "span", {"class": "ocr_line", "title": f"bbox 0 {top} 200 {top + 12}"})
            word = SubElement(line, "span")
            for column, character in enumerate(text):
                if character == " ":
                    continue
                left = 10 * column
                SubElement(word, "span", {"title": f"x_bboxes {left} {top} {left + 8} {top + 12}"}).text = character
        self.assertEqual(restore_layout(tostring(page)), "\n".join(source) + "\n")

    def test_language_detection_and_filename_hint(self):
        python = "# text_colors.py\n\ndef greet():\n    print('Hello')\n"
        self.assertEqual(detect_language(python), "Python")
        self.assertEqual(filename_hint(python, "Python"), "text_colors.py")
        self.assertEqual(detect_language("<!doctype html>\n<p>Hello</p>"), "HTML")
        self.assertEqual(detect_language("const answer = 42;"), "JavaScript")
        self.assertEqual(detect_language("A line of ordinary prose."), "Plain text")
        self.assertIsNone(filename_hint(python, "HTML"))
        self.assertIsNone(filename_hint("# ../outside.py", "Python"))

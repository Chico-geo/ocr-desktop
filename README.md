# OCR Desktop

Extract source code or text from an image with Tesseract. Review and edit the result, then save it as a UTF-8 file. OCR Desktop processes one image at a time locally.

![OCR Desktop displaying extracted Python code and confirming a saved Python file](docs/screenshot.png)

## Demo

[Watch the 31-second OCR Desktop demo](docs/OCR_Desktop_Demo.mp4). It shows a code screenshot being extracted, reviewed as editable Python, and saved as a `.py` file.

## Windows setup

1. Install [Python 3.12](https://www.python.org/downloads/) with Tcl/Tk support. Run `python -m tkinter` to check the graphical toolkit.
2. Install [Tesseract 5](https://tesseract-ocr.github.io/tessdoc/Installation.html). Select English and French trained data for the included examples. In PowerShell, run `tesseract --version` and `tesseract --list-langs`.
3. From the repository directory, install the Python dependencies and start the app.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

If Tesseract is outside PATH, set `$env:TESSERACT_CMD` to the full path of `tesseract.exe` before launching. If you add a language pack after launch, click **Reload languages**.

## Try it

### Source code

1. Open a screenshot and click **Extract code**. For best results, crop it to the code and use a monospaced font.
2. Check the editable result, especially indentation, quotes, and punctuation. For detected Python, the app checks the extracted syntax without running the code.
3. Confirm or change **Save as**, then click **Save file**. The app suggests an extension such as `.py`, `.html`, `.js`, `.ts`, `.css`, `.json`, `.sql`, `.c`, `.cpp`, or `.java`. If detection is unclear, choose the file type yourself.

### Plain text

1. Open [the English sample](examples/english.png) or [the French sample](examples/french.png).
2. Choose **English (eng)** or **French (fra)**, then click **Extract text**.
3. Review the result and click **Save file** to choose a destination. The app asks before replacing an existing file.

The file picker lists PNG, JPEG, WebP, BMP and TIFF. Recognition quality depends on image quality and the selected trained data. The app reads the first frame of a multi-frame image.

## Verification

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
$env:OCR_INTEGRATION = '1'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The second run requires Tesseract and both example language packs. It checks actual English and French recognition, displays a Tk window to exercise the app workflow, and checks the saved text.

## License

MIT. See [LICENSE](LICENSE).

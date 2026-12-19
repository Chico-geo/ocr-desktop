# OCR Desktop

Extract text from an image with Tesseract, preview it, and save a UTF-8 text file. The application processes images locally. It supports one image at a time.

![OCR Desktop recognizing a French example](docs/screenshot.png)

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

1. Open [the English sample](examples/english.png) or [the French sample](examples/french.png).
2. Choose **English (eng)** or **French (fra)**, then click **Extract text**.
3. Read the preview and click **Save text** to choose a destination. The app asks before replacing an existing file.

The file picker lists PNG, JPEG, BMP and TIFF. Recognition quality depends on image quality and the selected trained data. The app reads the first frame of a multi-frame image.

## Verification

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
$env:OCR_INTEGRATION = '1'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The second run requires Tesseract and both example language packs. It checks actual English and French recognition, displays a Tk window to exercise the app workflow, and checks the saved text.

## License

MIT. See [LICENSE](LICENSE).

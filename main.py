"""Tkinter interface for the OCR desktop app."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from code_ocr import EXTENSIONS, detect_language, extract_code, filename_hint
from ocr import OcrError, extract_text, installed_languages, save_text


LANGUAGE_NAMES = {"eng": "English", "fra": "French", "ara": "Arabic"}


class OcrApp:
    def __init__(self, root):
        self.root = root
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.job = None
        self.has_preview = False
        self.file_type = tk.StringVar(value="Plain text")
        self.image_path = tk.StringVar()
        self.language = tk.StringVar()
        self.status = tk.StringVar(value="Select an image to get started.")
        self.languages = {}

        root.title("OCR Desktop")
        root.minsize(500, 360)
        root.geometry("720x480")
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)

        pane = ttk.Frame(root, padding=16)
        pane.grid(sticky="nsew")
        pane.columnconfigure(1, weight=1)
        pane.rowconfigure(3, weight=1)

        ttk.Label(pane, text="Image").grid(row=0, column=0, sticky="w", padx=(0, 12))
        ttk.Entry(pane, textvariable=self.image_path, state="readonly").grid(
            row=0, column=1, sticky="ew"
        )
        self.browse_button = ttk.Button(pane, text="Browse.", command=self.choose_image)
        self.browse_button.grid(row=0, column=2, padx=(8, 0), sticky="ew")

        ttk.Label(pane, text="OCR language").grid(row=1, column=0, sticky="w")
        self.language_box = ttk.Combobox(pane, textvariable=self.language, state="disabled")
        self.language_box.grid(row=1, column=1, sticky="ew", pady=8)
        self.language_box.bind("<<ComboboxSelected>>", lambda _event: self.clear_result())
        self.reload_button = ttk.Button(pane, text="Reload languages", command=self.reload)
        self.reload_button.grid(row=1, column=2, padx=(8, 0), sticky="ew")

        ttk.Label(pane, text="Extracted content").grid(row=2, column=0, columnspan=3, sticky="w")
        self.preview = ScrolledText(pane, wrap="word", font="TkFixedFont", undo=True, height=12, state="disabled")
        self.preview.grid(row=3, column=0, columnspan=3, sticky="nsew", pady=(4, 8))

        horizontal = ttk.Scrollbar(pane, orient="horizontal", command=self.preview.xview)
        horizontal.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(0, 8))
        self.preview.configure(xscrollcommand=horizontal.set)
        self.preview.bind("<<Modified>>", self.preview_changed)

        ttk.Label(pane, textvariable=self.status).grid(
            row=5, column=0, columnspan=3, sticky="ew", pady=(0, 8)
        )
        actions = ttk.Frame(pane)
        actions.grid(row=6, column=0, columnspan=3, sticky="e")
        self.extract_button = ttk.Button(actions, text="Extract text", command=self.extract)
        self.extract_button.pack(side="left", padx=(0, 8))
        self.code_button = ttk.Button(actions, text="Extract code", command=lambda: self.extract(code=True))
        self.code_button.pack(side="left", padx=(0, 8))
        ttk.Label(actions, text="Save as").pack(side="left", padx=(8, 4))
        self.file_type_box = ttk.Combobox(
            actions, textvariable=self.file_type, values=list(EXTENSIONS), width=12
        )
        self.file_type_box.pack(side="left", padx=(0, 8))
        self.save_button = ttk.Button(actions, text="Save file...", command=self.save)
        self.save_button.pack(side="left")
        self.reload()

    def sync_controls(self):
        busy = self.job is not None
        self.browse_button.configure(state="disabled" if busy else "normal")
        self.reload_button.configure(state="disabled" if busy else "normal")
        self.language_box.configure(state="readonly" if self.languages and not busy else "disabled")
        ready = not busy and self.image_path.get() and self.language.get() in self.languages
        self.extract_button.configure(state="normal" if ready else "disabled")
        self.code_button.configure(state="normal" if ready else "disabled")
        editing = self.has_preview and not busy
        self.file_type_box.configure(state="readonly" if editing else "disabled")
        self.preview.configure(state="normal" if editing else "disabled")
        has_text = bool(self.preview.get("1.0", "end-1c").strip())
        self.save_button.configure(state="normal" if editing and has_text else "disabled")

    def preview_changed(self, _event):
        if self.preview.edit_modified():
            self.preview.edit_modified(False)
            self.sync_controls()

    def start_job(self, action, done, status):
        self.status.set(status)
        self.job = self.executor.submit(action)
        self.sync_controls()
        self.root.after(80, self.check_job, done)

    def check_job(self, done):
        if not self.job.done():
            self.root.after(80, self.check_job, done)
            return
        job, self.job = self.job, None
        try:
            done(job.result())
        except OcrError as exc:
            self.status.set("Check the OCR setup or input, then try again.")
            messagebox.showerror("OCR Desktop", str(exc), parent=self.root)
        finally:
            self.sync_controls()

    def reload(self):
        self.languages = {}
        self.language.set("")
        self.start_job(installed_languages, self.show_languages, "Checking Tesseract language packs.")

    def show_languages(self, codes):
        self.languages = {
            f"{LANGUAGE_NAMES[code]} ({code})" if code in LANGUAGE_NAMES else code: code
            for code in codes
        }
        self.language_box.configure(values=list(self.languages))
        self.language.set(next((label for label, code in self.languages.items() if code == "eng"),
                               next(iter(self.languages))))
        self.status.set("Select an image, then extract code or text.")

    def choose_image(self):
        filename = filedialog.askopenfilename(
            parent=self.root,
            title="Choose an image",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff"), ("All files", "*.*")],
        )
        if filename:
            self.image_path.set(filename)
            self.clear_result()
            self.status.set("Image selected. Choose Extract code or Extract text.")

    def clear_result(self):
        self.show_result("")
        self.status.set("Ready to extract.")

    def extract(self, *, code=False):
        path = self.image_path.get()
        language = self.languages[self.language.get()]
        self.clear_result()
        recognize = extract_code if code else extract_text
        self.start_job(
            lambda: recognize(path, language),
            lambda result: self.show_result(result, code=code),
            "Extracting code..." if code else "Extracting text...",
        )

    def show_result(self, text, *, code=False):
        self.has_preview = bool(text.strip())
        language = detect_language(text) if code and self.has_preview else "Plain text"
        self.file_type.set(language)
        self.preview.configure(state="normal", wrap="none" if code else "word")
        self.preview.delete("1.0", "end")
        self.preview.insert("1.0", text)
        self.preview.edit_reset()
        self.preview.edit_modified(False)
        if not self.has_preview:
            self.status.set("No text recognized.")
        elif language == "Python":
            try:
                compile(text, "<screenshot>", "exec")
            except SyntaxError as exc:
                self.status.set(f"Python detected. Check line {exc.lineno}: {exc.msg}")
            else:
                self.status.set("Python detected. Extracted code passed the syntax check.")
        elif code and language == "Plain text":
            self.status.set("Language unclear. Review the code and choose a file type.")
        else:
            self.status.set(f"{language} detected. Review before saving." if code else "Text extracted.")
        self.sync_controls()

    def save(self):
        text = self.preview.get("1.0", "end-1c")
        language = self.file_type.get()
        extension = EXTENSIONS[language]
        initial_name = filename_hint(text, language) or f"{Path(self.image_path.get()).stem}{extension}"
        filename = filedialog.asksaveasfilename(
            parent=self.root,
            title="Save extracted file",
            defaultextension=extension,
            initialfile=initial_name,
            filetypes=[(f"{language} files", f"*{extension}"), ("All files", "*.*")],
            confirmoverwrite=False,
        )
        if not filename:
            return
        try:
            if Path(filename).resolve() == Path(self.image_path.get()).resolve():
                messagebox.showerror("Could not save file", "Choose a file other than the source image.", parent=self.root)
                return
            try:
                save_text(filename, text)
            except FileExistsError:
                if not messagebox.askyesno(
                    "Replace file?", f"Replace {Path(filename).name}?", parent=self.root
                ):
                    return
                save_text(filename, text, overwrite=True)
        except OSError as exc:
            messagebox.showerror("Could not save file", str(exc), parent=self.root)
            return
        self.status.set(f"Saved {Path(filename).name}")

    def close(self):
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.root.destroy()


def main():
    root = tk.Tk()
    OcrApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()

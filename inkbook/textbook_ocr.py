"""On-device page OCR, used when a textbook has no searchable text layer."""
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from .store import atomic


def clean_line(text):
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"(?<=[\u3400-\u9fff]) (?=[\u3400-\u9fff])", "", text)


def cached_lines(page, cache, engine):
    target = cache / f"{page.number + 1}.json"
    if target.is_file():
        return json.loads(target.read_bytes())
    if not engine.engine:
        return []
    rows = engine.lines(page)
    atomic(target, json.dumps(rows, ensure_ascii=False).encode())
    return rows


class PageOCR:
    def __init__(self):
        self.process = None
        self.directory = None
        self.engine = ""
        if os.name == "nt":
            try:
                self.directory = tempfile.TemporaryDirectory()
                program = windows_reader(Path(self.directory.name))
                self.process = subprocess.Popen(
                    [str(program)],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    text=True, encoding="utf-8", creationflags=subprocess.CREATE_NO_WINDOW)
                language = json.loads(self.process.stdout.readline())["language"]
                self.engine = "Windows OCR " + language
                return
            except (OSError, ValueError, KeyError, StopIteration, subprocess.SubprocessError):
                self.close()
        import pymupdf
        try:
            data = pymupdf.get_tessdata()
        except (RuntimeError, OSError):
            data = None
        if data:
            languages = [code for code in ("chi_sim", "eng") if (Path(data) / (code + ".traineddata")).is_file()]
            if languages:
                self.tessdata, self.languages = str(data), "+".join(languages)
                self.engine = "Tesseract " + self.languages

    def lines(self, page):
        if not self.engine:
            return []
        if self.process is None:
            tp = page.get_textpage_ocr(language=self.languages, dpi=170, full=True, tessdata=self.tessdata)
            rows = page.get_text("blocks", textpage=tp, sort=True)
            return [{"t": clean_line(t), "x": r[0]/page.rect.width, "y": r[1]/page.rect.height}
                    for r in rows for t in r[4].splitlines() if t.strip()]
        import pymupdf
        target = Path(self.directory.name) / "page.png"
        scale = min(2.5, 2200 / max(page.rect.width, page.rect.height))
        page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).save(target)
        self.process.stdin.write(str(target) + "\n")
        self.process.stdin.flush()
        response = json.loads(self.process.stdout.readline())
        if "error" in response:
            raise ValueError("本机 OCR 未能识别该页：" + response["error"])
        return [{**r, "t": clean_line(r["t"])} for r in response["lines"]]

    def close(self):
        if self.process:
            try:
                self.process.stdin.close()
                self.process.wait(timeout=4)
            except (OSError, subprocess.TimeoutExpired):
                self.process.kill()
                self.process.wait()
            self.process.stdout.close()
            self.process = None
        if self.directory:
            self.directory.cleanup()
            self.directory = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def windows_reader(directory):
    windows = Path(os.environ.get("SystemRoot", "C:/Windows"))
    framework = windows / "Microsoft.NET"
    compiler = next(p for family in ("Framework64", "Framework")
                    if (p := framework / family / "v4.0.30319/csc.exe").is_file())
    winmd = windows / "System32/WinMetadata"
    refs = [winmd / ("Windows." + name + ".winmd") for name in
            ("Foundation", "Globalization", "Graphics", "Storage", "Media")]
    for dll in ("System.Runtime", "System.Runtime.WindowsRuntime", "System.Runtime.InteropServices.WindowsRuntime"):
        refs.append(next((framework / "assembly/GAC_MSIL" / dll).glob("*/" + dll + ".dll")))
    output = directory / "TextbookOcr.exe"
    subprocess.run([str(compiler), "/nologo", "/target:exe", "/out:" + str(output),
                    "/reference:System.Web.Extensions.dll", *["/reference:" + str(p) for p in refs],
                    str(Path(__file__).with_name("WindowsOcr.cs"))], check=True, capture_output=True,
                   timeout=25, creationflags=subprocess.CREATE_NO_WINDOW)
    return output

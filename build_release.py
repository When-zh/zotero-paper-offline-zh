"""Rebuild the 3.2.2 XPI using the verified Windows runtime from 3.1.1."""
from pathlib import Path
from zipfile import ZipFile, ZipInfo
import hashlib
import json
import sys
from copy import copy

BASE_SHA = "9707d7bc240ba1fdf585c05a8fa78f0c47f88cb6fce547305bdc894e2f9830c2"
ROOT = Path(__file__).resolve().parent
FILES = ("bootstrap.js", "view.js", "manifest.json", "runtime/academic.py",
         "runtime/semantic_layout.py", "runtime/document_formats.py")


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def build(base, output):
    if digest(base) != BASE_SHA:
        raise ValueError("Unexpected base release")
    output.mkdir(exist_ok=True, parents=True)
    target = output / "paper-zh-offline-3.2.2.xpi"
    with ZipFile(base) as old, ZipFile(target, "w") as new:
        entries = old.infolist()
        if not set(FILES).issubset(old.namelist()):
            raise ValueError("Missing source entry")
        # Copy each unchanged compressed record verbatim, including its local header.
        for index, entry in enumerate(entries):
            if entry.filename in FILES:
                continue
            end = entries[index+1].header_offset if index+1 < len(entries) else old.start_dir
            old.fp.seek(entry.header_offset)
            item = copy(entry)
            item.header_offset = new.fp.tell()
            new.fp.write(old.fp.read(end - entry.header_offset))
            new.filelist.append(item)
            new.NameToInfo[item.filename] = item
            new.start_dir = new.fp.tell()
        for name in FILES:
            item = ZipInfo(name, (2026, 12, 24, 0, 0, 0))
            item.create_system = 3
            data = (ROOT / Path(name).name).read_text(encoding="utf-8-sig").encode("utf-8")
            new.writestr(item, data)
        for size in (48,96):
            icon = ZipInfo(f"icon-{size}.png", (2026, 12, 24, 0, 0, 0))
            icon.create_system = 3
            new.writestr(icon, (ROOT / icon.filename).read_bytes())
    with ZipFile(target) as app:
        if app.testzip() or json.loads(app.read("manifest.json"))["version"] != "3.2.2":
            raise ValueError("Invalid XPI")
    print(digest(target), target.name)


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))

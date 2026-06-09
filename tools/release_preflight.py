#!/usr/bin/env python3

import argparse
import pathlib
import sys
import zipfile


ROOT_DEFAULT = pathlib.Path(__file__).resolve().parents[1]
REQUIRED_FILES = [
    "deploy.sh",
    "upgrade_from_zip.sh",
    "app/main.py",
    "app/handlers/ai_ask_handlers.py",
    "tools/check_mojibake_guard.py",
    "templates/index.html",
    "static/js/app.js",
    ".gitattributes",
]


def read_text(path):
    return path.read_text(encoding="utf-8", errors="strict")


def check_file_exists(root, rel):
    p = root / rel
    if not p.exists():
        return [f"missing: {rel}"]
    return []


def check_lf_only(path):
    text = read_text(path)
    if "\r\n" in text:
        return [f"CRLF: {path.relative_to(ROOT_DEFAULT).as_posix()}"]
    return []


def check_bom(path):
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        return [f"BOM: {path.relative_to(ROOT_DEFAULT).as_posix()}"]
    return []


def check_shebang(path):
    text = read_text(path)
    if not text.startswith("#!/usr/bin/env bash\n"):
        return [f"bad shebang: {path.relative_to(ROOT_DEFAULT).as_posix()}"]
    return []


def check_required_text(path, needles):
    text = read_text(path)
    missing = [n for n in needles if n not in text]
    return [f"{path.relative_to(ROOT_DEFAULT).as_posix()} missing: {n}" for n in missing]


def check_zip(zip_path):
    errs = []
    with zipfile.ZipFile(str(zip_path), "r") as zf:
        names = set(zf.namelist())
    for rel in REQUIRED_FILES:
        if rel not in names and f"02_DataDetection/{rel}" not in names:
            errs.append(f"zip missing: {rel}")
    if "upgrade_from_zip.sh" in names:
        data = zf.read("upgrade_from_zip.sh")
        if b"\r\n" in data or data.startswith(b"\xef\xbb\xbf"):
            errs.append("zip upgrade_from_zip.sh has bad line endings or BOM")
    return errs


def main():
    parser = argparse.ArgumentParser(description="Release preflight checks.")
    parser.add_argument("--root", default=str(ROOT_DEFAULT), help="repo root")
    parser.add_argument("--zip", dest="zip_path", default="", help="optional release zip path")
    args = parser.parse_args()

    root = pathlib.Path(args.root).resolve()
    errs = []
    for rel in REQUIRED_FILES:
        errs.extend(check_file_exists(root, rel))

    for rel in ["deploy.sh", "upgrade_from_zip.sh", "tools/check_mojibake_guard.py"]:
        p = root / rel
        if p.exists():
            errs.extend(check_bom(p))
            errs.extend(check_lf_only(p))

    for rel in ["deploy.sh", "upgrade_from_zip.sh"]:
        p = root / rel
        if p.exists():
            errs.extend(check_shebang(p))

    p = root / "deploy.sh"
    if p.exists():
        errs.extend(check_required_text(p, ["tools/check_mojibake_guard.py", "node --check static/js/app.js"]))

    if args.zip_path:
        zp = pathlib.Path(args.zip_path).resolve()
        if not zp.exists():
            errs.append(f"zip not found: {zp}")
        else:
            errs.extend(check_zip(zp))

    if errs:
        print("FAILED")
        for e in errs:
            print(e)
        return 2

    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())

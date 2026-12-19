"""Check tracked source text and portable Git paths."""

import subprocess
import sys
import unicodedata
from pathlib import Path, PurePosixPath


TEXT_SUFFIXES = {
    ".css", ".html", ".in", ".ini", ".js", ".json", ".labs", ".md",
    ".py", ".sh", ".svg", ".toml", ".txt", ".yaml", ".yml",
}
TEXT_NAMES = {".gitignore", ".gitattributes", ".editorconfig"}


def check_paths(paths):
    errors = []
    seen = {}
    for name in paths:
        if not name.isascii():
            errors.append(f"{name!r}: non-ASCII path")
        if any(character.isspace() for character in name):
            errors.append(f"{name!r}: whitespace in path")
        # Check every parent as well as the file so case-only directory
        # differences are caught even when the contained filenames differ.
        parts = PurePosixPath(name).parts
        for index in range(1, len(parts) + 1):
            prefix = "/".join(parts[:index])
            previous = seen.setdefault(prefix.casefold(), prefix)
            if previous != prefix:
                errors.append(f"{prefix!r}: case-insensitive collision with {previous!r}")
    return sorted(set(errors))


def is_text(name):
    path = PurePosixPath(name)
    return path.suffix.lower() in TEXT_SUFFIXES or path.name in TEXT_NAMES


def check_text(name, content):
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        return [f"{name!r}: invalid UTF-8"]
    errors = []
    if text.startswith("\ufeff"):
        errors.append(f"{name!r}: UTF-8 BOM")
    if unicodedata.normalize("NFC", text) != text:
        errors.append(f"{name!r}: text is not NFC-normalized")
    return errors


def main():
    root = Path(__file__).resolve().parents[1]
    output = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
    paths = [name.decode("utf-8", errors="surrogateescape")
             for name in output.split(b"\0") if name]
    errors = check_paths(paths)
    for name in paths:
        path = root / name
        if is_text(name) and not path.is_symlink():
            try:
                errors.extend(check_text(name, path.read_bytes()))
            except OSError as exc:
                errors.append(f"{name!r}: cannot read: {exc}")
    for error in errors:
        print(error, file=sys.stderr)
    if not errors:
        print(f"Repository checks passed ({len(paths)} tracked paths)")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())

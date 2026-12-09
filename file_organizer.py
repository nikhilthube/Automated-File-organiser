"""Preview or safely copy a folder into categories. Originals stay put."""

import argparse
import os
from pathlib import Path
import shutil
import stat
import sys

EXTENSIONS = {
    "images": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic"},
    "documents": {".pdf", ".docx", ".txt", ".xlsx", ".pptx", ".csv"},
    "videos": {".mp4", ".avi", ".mkv", ".mov", ".webm"},
    "audio": {".mp3", ".wav", ".m4a", ".flac", ".ogg"},
    "archives": {".zip", ".7z", ".rar", ".tar", ".gz"},
    "apps": {".exe", ".msi", ".dmg", ".apk"},
}
CATEGORY_BY_EXTENSION = {
    extension: category
    for category, extensions in EXTENSIONS.items()
    for extension in extensions
}


def categorize_file(path):
    return CATEGORY_BY_EXTENSION.get(Path(path).suffix.lower(), "other")


def is_link(path):
    return path.is_symlink() or getattr(path, "is_junction", lambda: False)()


def validate_roots(source, destination):
    source, destination = source.resolve(strict=True), destination.resolve()
    if not source.is_dir():
        raise ValueError("Source must be a folder.")
    if destination.exists() and not destination.is_dir():
        raise ValueError("Destination must be a folder.")
    if source.is_relative_to(destination) or destination.is_relative_to(source):
        raise ValueError("Source and destination must be separate, non-nested folders.")
    return source, destination


def equal_content(first, second):
    if is_link(second) or not second.is_file():
        return False
    if first.stat().st_size != second.stat().st_size:
        return False
    with first.open("rb") as left, second.open("rb") as right:
        while True:
            a, b = left.read(256 * 1024), right.read(256 * 1024)
            if a != b:
                return False
            if not a:
                return True


def output_folder(destination, relative, apply):
    if apply:
        destination.mkdir(parents=True, exist_ok=True)
    folder = destination
    for part in relative.parts:
        folder /= part
        if is_link(folder) or not folder.resolve().is_relative_to(destination):
            raise ValueError(f"Destination subfolder points elsewhere: {folder}")
        if folder.exists() and not folder.is_dir():
            raise ValueError(f"Destination folder is occupied by a file: {folder}")
        if apply:
            folder.mkdir(exist_ok=True)
    return folder


def copy_exclusive(source, target):
    # Create exclusively: a file appearing after preview is never overwritten.
    with source.open("rb") as original:
        output = target.open("xb")
        try:
            with output:
                shutil.copyfileobj(original, output)
            shutil.copystat(source, target)
        except BaseException:
            target.unlink(missing_ok=True)
            raise


def organize(source, destination, apply=False, emit=print):
    source, destination = validate_roots(Path(source), Path(destination))
    counts = {"copied": 0, "planned": 0, "unchanged": 0, "skipped": 0, "errors": 0}

    planned = set()

    def walk_error(error):
        counts["errors"] += 1
        emit(f"Error scanning: {error}")

    for directory, children, files in os.walk(source, onerror=walk_error):
        parent = Path(directory)
        for name in sorted(children):
            if is_link(parent / name) or (parent / name).resolve().parent != parent:
                children.remove(name)
                counts["skipped"] += 1
                emit(f"Skipped linked folder: {parent / name}")
        children.sort()
        for name in sorted(files):
            original = parent / name
            try:
                if is_link(original) or not stat.S_ISREG(original.stat().st_mode):
                    counts["skipped"] += 1
                    emit(f"Skipped link or special file: {original}")
                    continue
                relative = Path(categorize_file(original)) / parent.relative_to(source)
                folder = output_folder(destination, relative, apply)
                target = folder / original.name
                suffix = 1
                while True:
                    if target in planned:
                        pass
                    elif is_link(target) or target.exists():
                        if equal_content(original, target):
                            counts["unchanged"] += 1
                            emit(f"Already copied: {target}")
                            break
                    elif not apply:
                        planned.add(target)
                        counts["planned"] += 1
                        emit(f"Would copy: {original} -> {target}")
                        break
                    else:
                        try:
                            copy_exclusive(original, target)
                        except FileExistsError:
                            pass  # Another process just used the name.
                        else:
                            counts["copied"] += 1
                            emit(f"Copied: {original} -> {target}")
                            break
                    suffix += 1
                    target = folder / f"{original.stem} ({suffix}){original.suffix}"
            except (OSError, ValueError) as error:
                counts["errors"] += 1
                emit(f"Error processing {original}: {error}")
    return counts


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path)
    parser.add_argument("destination", nargs="?", type=Path)
    parser.add_argument("--apply", action="store_true", help="Copy files (default: preview only).")
    args = parser.parse_args(argv)
    if (args.source is None) != (args.destination is None):
        parser.error("Provide both source and destination, or neither for prompts.")
    try:
        source = args.source if args.source is not None else input("Source folder: ").strip()
        destination = args.destination if args.destination is not None else input("Destination folder: ").strip()
        if not source or not destination:
            raise ValueError("Both folders are required.")
        counts = organize(source, destination, args.apply)
    except (OSError, ValueError, EOFError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(", ".join(f"{value} {key}" for key, value in counts.items()))
    if not args.apply:
        print("Preview only. Re-run with --apply to copy.")
    return int(counts["errors"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())

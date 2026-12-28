"""FileGuard - compare folder contents with a trusted SHA-256 snapshot."""
import integrity
import hashlib
import json
import os
import re
import stat
from datetime import datetime, timezone
from pathlib import Path


def scan(root):
    root = Path(root).resolve(strict=True)
    files = {}

    def visit(folder):
        with os.scandir(folder) as entries:
            for entry in entries:
                path = Path(entry.path)
                info = entry.stat(follow_symlinks=False)
                if entry.is_symlink() or getattr(info, "st_file_attributes", 0) & 1024:
                    continue  # Skip Windows reparse points, including junctions.
                if stat.S_ISDIR(info.st_mode):
                    visit(path)
                elif stat.S_ISREG(info.st_mode):
                    with path.open("rb") as stream:
                        digest = hashlib.file_digest(stream, "sha256").hexdigest()
                    after = path.stat()
                    if (info.st_size, info.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                        raise ValueError(f"File changed during scan. Retry after closing {path}")
                    files[path.relative_to(root).as_posix()] = digest

    visit(root)
    return dict(sorted(files.items()))


def load_baseline(root, target):
    data = json.loads(target.read_text(encoding="utf8"), object_pairs_hook=integrity.unique)
    if not isinstance(data, dict) or data.get("root") != str(root):
        raise ValueError("Baseline is invalid or belongs to another folder.")
    if "mac" not in data:
        raise ValueError("Unsigned baseline. Review the folder and create a new authenticated baseline.")
    integrity.verify(integrity.get_key(), "baseline-v3", data)
    old = data.get("files")
    if (data.get("algorithm") != "SHA-256" or not isinstance(old, dict)
            or any(not isinstance(v, str) or not re.fullmatch("[a-f0-9]{64}", v)
                   for v in old.values())):
        raise ValueError("Invalid SHA-256 baseline.")
    return old


def compare(old, new):
    rows = []
    for name in sorted(old.keys() | new.keys()):
        if old.get(name) != new.get(name):
            kind = "Added" if name not in old else "Deleted" if name not in new else "Modified"
            rows.append((kind, name, old.get(name, ""), new.get(name, "")))
    return rows


def run(folder, baseline, create=False):
    root = Path(folder).resolve(strict=True)
    target = Path(baseline).resolve()
    if target.is_relative_to(root):
        raise ValueError("Choose a baseline outside the monitored folder.")
    if create:
        key = integrity.get_key(create=True)
        files = scan(root)
        data = dict(root=str(root), created=datetime.now(timezone.utc).isoformat(),
                    algorithm="SHA-256", files=files)
        data["mac"] = integrity.tag(key, "baseline-v3", data)
        with target.open("x", encoding="utf8") as out:
            json.dump(data, out, indent=2)
        return f"Baseline saved  |  {len(files)} files", []
    old = load_baseline(root, target)
    new = scan(root)
    rows = compare(old, new)
    return f"{len(rows)} changes  |  {len(new)} files present", rows


if __name__ == "__main__":
    import sys
    if len(sys.argv) == 1:
        from dashboard import gui
        gui()
    else:
        import argparse
        parser = argparse.ArgumentParser()
        parser.add_argument("action", choices=["create", "verify"])
        parser.add_argument("folder")
        parser.add_argument("baseline")
        args = parser.parse_args()
        try:
            summary, rows = run(args.folder, args.baseline, args.action == "create")
        except (OSError, ValueError, RuntimeError) as error:
            parser.error(str(error))
        print(summary)
        for row in rows:
            print(json.dumps(row))
        sys.exit(int(bool(rows)))

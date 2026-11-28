"""Find engine files only in explicitly configured roots; never execute a scan."""
import os
from pathlib import Path


def resolve_engine_path(value, app_root):
    if not value:
        return None
    value = os.path.expandvars(os.path.expanduser(str(value).strip().strip('"')))
    path = Path(value)
    return (path if path.is_absolute() else Path(app_root) / path).resolve()


def engine_reference(path, app_root):
    path, root = Path(path).resolve(), Path(app_root).resolve()
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def discover_engines(roots, exclude=(), max_depth=5, limit=200):
    """Return candidate EXEs in selected roots, without following linked folders."""
    excluded = {Path(p).resolve() for p in exclude}
    found = set()
    for folder in roots:
        root = Path(folder).resolve()
        if not root.is_dir():
            continue
        for directory, dirs, files in os.walk(root, followlinks=False):
            current = Path(directory)
            depth = len(current.relative_to(root).parts)
            dirs[:] = sorted(d for d in dirs if depth < max_depth and
                             not (current / d).is_symlink() and
                             not (hasattr(Path, "is_junction") and (current / d).is_junction()))
            for filename in sorted(files):
                path = current / filename
                if path.suffix.casefold() != ".exe" or path.is_symlink():
                    continue
                if filename.casefold().startswith(("unins", "setup", "install", "crashpad")):
                    continue
                resolved = path.resolve()
                if resolved not in excluded:
                    found.add(resolved)
                    if len(found) >= limit:
                        break
            if len(found) >= limit:
                break
        if len(found) >= limit:
            break
    return sorted(found, key=lambda p: (len(p.parts), p.name.casefold(), str(p).casefold()))


def picker_location(app_root, active=None, remembered=None, candidates=()):
    for value in (active, remembered):
        path = resolve_engine_path(value, app_root)
        if path and path.is_file() and path.suffix.casefold() == ".exe":
            return str(path.parent), path.name
        if path and path.is_dir():
            candidates = discover_engines([path])
            if candidates:
                return str(candidates[0].parent), candidates[0].name
            return str(path), ""
    for path in candidates:
        path = Path(path)
        if path.is_file():
            return str(path.parent), path.name
    folder = Path(app_root) / "engines"
    return str(folder if folder.is_dir() else Path(app_root)), ""

"""Shared, tested Windows runtime selection; never reads user preferences/engines."""
import hashlib
from pathlib import Path

APP_EXE = "The Ascension Advanced Chess.exe"
WINDOWS_DOCUMENTS = (
    "README.md", "COPYRIGHT.txt", "LICENSE", "THIRD_PARTY_NOTICES.md",
    "ENGINE_GUIDE.md", "DISTRIBUTING.md", "BUILDING.md", "START HERE.txt", "SOURCE.txt",
)


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def checked_file(root, relative):
    root = Path(root).resolve()
    relative = Path(relative)
    if relative.is_absolute() or ".." in relative.parts or not relative.parts:
        raise ValueError(f"Unsafe package path: {relative}")
    path = root / relative
    if not path.resolve().is_relative_to(root):
        raise ValueError(f"Package path escapes root: {relative}")
    for part in (path, *path.parents):
        if part == root.parent:
            break
        if part.is_symlink() or (hasattr(part, "is_junction") and part.is_junction()):
            raise ValueError(f"Linked package path: {relative}")
    return path


def excluded_runtime(relative):
    """Known non-runtime additions from PyInstaller/pygame's data hooks."""
    path = Path(relative)
    name = path.name.casefold()
    parts = tuple(p.casefold() for p in path.parts)
    if parts[0] != "_internal":
        return True
    if name.startswith("api-ms-win-") or name in ("ucrtbase.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
        return True  # Microsoft runtime is a documented system prerequisite.
    if name == "py.typed" or path.suffix.casefold() in (".pyi", ".pyc", ".pyo") or "__pycache__" in parts:
        return True
    if parts[:3] in (("_internal", "pygame", "docs"), ("_internal", "pygame", "examples"), ("_internal", "pygame", "tests")):
        return True
    # Native ports bundle fallback fonts; Windows continues to use system fonts.
    if parts[:3] == ("_internal", "data", "fonts"):
        return True
    # No app feature uses Tcl named-zone conversions; native picker/local time
    # and Python's monotonic chess clocks are checked without this database.
    return parts[:3] == ("_internal", "_tcl_data", "tzdata")


def runtime_files(root):
    """Keep all runtime files except verified unused data and identical DLLs."""
    root = Path(root).resolve()
    for path in sorted((root / "_internal").rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(root)
        checked_file(root, relative)
        if excluded_runtime(relative):
            continue
        if len(relative.parts) == 2 and path.suffix.casefold() == ".dll":
            canonical = checked_file(root, Path("_internal/pygame") / path.name)
            if canonical.is_file():
                if digest(path) != digest(canonical):
                    raise ValueError(f"Conflicting duplicate DLLs require review: {path.name}")
                continue  # pygame adds its own DLL directory before loading extensions.
        yield relative


def trim_generated_runtime(app, expected_parent):
    """Prune only one explicitly identified generated build, never an install."""
    app = Path(app).resolve()
    parent = Path(expected_parent).resolve()
    if app.parent != parent or app.name != "The Ascension Advanced Chess":
        raise ValueError("Refusing to prune outside the expected generated app")
    checked_file(parent, app.name)
    keep = set(runtime_files(app))
    removed = []
    directories = set()
    for path in sorted((app / "_internal").rglob("*")):
        if path.is_file() and path.relative_to(app) not in keep:
            checked_file(app, path.relative_to(app))
            removed.append(path.relative_to(app).as_posix())
            path.unlink()
            for directory in path.parents:
                if directory == app / "_internal":
                    break
                directories.add(directory)
    for directory in sorted(directories, key=lambda p: len(p.parts), reverse=True):
        try:
            directory.rmdir()  # Empty directories only; no recursive deletion.
        except OSError:
            pass
    return removed


def windows_files(root):
    """An allowlist keeps settings, engines, prototypes and tests out by design."""
    root = Path(root).resolve()
    for relative in [Path(APP_EXE), *(Path(n) for n in WINDOWS_DOCUMENTS), Path("engines/README.txt")]:
        if not checked_file(root, relative).is_file():
            raise FileNotFoundError(root / relative)
        yield relative
    yield from runtime_files(root)
    for path in sorted((root / "LICENSES").rglob("*")):
        if path.is_file():
            relative = path.relative_to(root)
            # These notices cover libraries/fonts used only by the native ports.
            # Their complete notices remain in the source and native packages.
            category = relative.parts[1]
            if category.startswith(("native-", "macos-")) or category == "DejaVu-2.37":
                continue
            checked_file(root, relative)
            yield relative

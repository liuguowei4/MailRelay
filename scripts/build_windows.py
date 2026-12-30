"""Build and smoke-test the Windows x64 executable, then write a release checksum."""
from __future__ import annotations

import hashlib
import os
from importlib.metadata import distribution
from pathlib import Path
import platform
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
NAME = "MailRelay-Windows-x64"
DIST = ROOT / "dist"
BUILD = ROOT / "build"
# Data files are always enumerated. Never ship a working profile, .env or a database.
STATIC = (
    "app.css", "app.js", "backups.js", "cooldown.js", "editor.css", "editor.js", "icons.svg",
    "i18n.js", "server-messages.js", "inbox.svg", "index.html", "logo.svg", "tailwind.css",
    "templates.css", "templates.js", "protection.css", "protection.js", "schedule.js",
    "logs.css", "logs.js", "reports.css", "reports.js", "retention.js",
    "failures.css", "failures.js", "conflicts.js", "updates.js",
    "LICENSE-lucide.txt", "LICENSE-tailwindcss.txt",
)


def notices() -> Path:
    result = BUILD / "THIRD-PARTY-NOTICES.txt"
    parts = [(ROOT / "LICENSE").read_text(encoding="utf-8")]
    for label, path in (
        ("Python", Path(sys.base_prefix) / "LICENSE.txt"),
        ("Tcl/Tk", Path(os.environ.get("TK_LIBRARY", Path(sys.base_prefix) / "tcl" / "tk8.6")) / "license.terms"),
        ("Tailwind CSS", ROOT / "static" / "LICENSE-tailwindcss.txt"),
        ("Lucide", ROOT / "static" / "LICENSE-lucide.txt"),
    ):
        parts.extend([label, path.read_text(encoding="utf-8", errors="replace")])
    for name in (
        "annotated-doc", "annotated-types", "anyio", "cffi", "click", "cryptography",
        "fastapi", "h11", "idna", "opentelemetry-api", "packaging", "pycparser",
        "pydantic", "pydantic-core", "PyInstaller", "python-dotenv", "regex",
        "starlette", "typing-extensions", "typing-inspection", "tzdata", "uvicorn",
    ):
        pkg = distribution(name)
        parts.append(f"{name} {pkg.version}")
        for entry in pkg.files or ():
            if ".dist-info/" in str(entry) and entry.name.upper().startswith(("COPYING", "LICENSE")):
                parts.append(entry.locate().read_text(encoding="utf-8", errors="replace"))
    result.write_text("\n\n".join(parts), encoding="utf-8")
    return result


def main() -> None:
    if sys.platform != "win32" or platform.machine().lower() not in {"amd64", "x86_64"} or sys.maxsize < 2**32:
        raise SystemExit("Build on Windows with a 64-bit x86 CPython installation.")
    os.chdir(ROOT)
    BUILD.mkdir(exist_ok=True)
    DIST.mkdir(exist_ok=True)
    args = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile",
        "--windowed", "--noupx", "--name", NAME, "--icon", str(ROOT / "scripts/MailRelay.ico"),
        "--specpath", str(BUILD), "--distpath", str(DIST), "--workpath", str(BUILD / "work"),
        "--collect-data", "tzdata", "--collect-submodules", "encodings",
        "--hidden-import", "uvicorn.loops.asyncio",
        "--hidden-import", "uvicorn.protocols.http.h11_impl",
        "--hidden-import", "uvicorn.lifespan.on",
        "--hidden-import", "uvicorn.logging",
        "--hidden-import", "uvicorn.protocols.websockets.auto",
        "--hidden-import", "tkinter.messagebox",
    ]
    assets = [(ROOT / "static" / name, "static") for name in STATIC]
    assets += [(ROOT / "storage/schema.sql", "storage"), (notices(), "static"), (ROOT / "LICENSE", ".")]
    for path, folder in assets:
        args.extend(["--add-data", f"{path}{os.pathsep}{folder}"])
    subprocess.run([*args, str(ROOT / "desktop.py")], check=True)
    exe = DIST / f"{NAME}.exe"
    subprocess.run([str(exe), "--smoke-test"], timeout=120, check=True)
    checksum = hashlib.sha256(exe.read_bytes()).hexdigest()
    (DIST / "SHA256SUMS.txt").write_text(f"{checksum}  {exe.name}\n", encoding="ascii")
    print(f"Verified {exe.name} ({exe.stat().st_size:,} bytes) SHA-256 {checksum}")


if __name__ == "__main__":
    main()

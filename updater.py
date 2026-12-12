"""Stable Windows releases, independent of the website's Git checkout."""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from urllib.request import Request, urlopen

REPOSITORY = "https://github.com/thibaup/website-editor"
PRE_RENAME_REPOSITORY = "https://github.com/thibaup/thiberta-studio"
ASSET = "ThibertaWebsiteEditor.exe"
MANIFEST = f"{REPOSITORY}/releases/latest/download/update.json"
MAX_SIZE = 200 * 1024 * 1024


def version_key(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,5}(\.[0-9]{1,5}){3}", value):
        raise ValueError("Ongeldig versienummer.")
    return tuple(map(int, value.split(".")))


def tag(version):
    version_key(version)
    return "v" + version.removesuffix(".0")


def asset_url(version):
    return f"{REPOSITORY}/releases/download/{tag(version)}/{ASSET}"


def legacy_asset_url(version):
    # Version 2.0.1 requires this exact URL, which GitHub redirects after the rename.
    return asset_url(version).replace(REPOSITORY, PRE_RENAME_REPOSITORY, 1)


@dataclass(frozen=True)
class Release:
    version: str
    exe_url: str
    size: int
    sha256: str
    notes: str = ""

    def __post_init__(self):
        if (self.exe_url != asset_url(self.version)
                or type(self.size) is not int or not 0 < self.size <= MAX_SIZE
                or not isinstance(self.sha256, str) or not re.fullmatch("[0-9a-f]{64}", self.sha256)
                or not isinstance(self.notes, str) or len(self.notes) > 800):
            raise ValueError("Ongeldige releasegegevens voor Thiberta Studio.")


def latest_release(current):
    request = Request(MANIFEST, headers={"User-Agent": "Thiberta-Studio/" + current})
    with urlopen(request, timeout=10) as response:
        raw = response.read(16385)
    if len(raw) > 16384:
        raise ValueError("Het updatebestand is te groot.")
    info = json.loads(raw)
    if not isinstance(info, dict):
        raise ValueError("Ongeldig updatebestand.")
    version = info.get("version")
    url = info.get("download_url", info.get("exe_url"))
    if url == legacy_asset_url(version):
        url = asset_url(version)
    release = Release(version, url, info.get("size"), info.get("sha256"), info.get("notes", ""))
    return release if version_key(release.version) > version_key(current) else None


def install_update(release, executable, current):
    """Only replace the current program after complete download and verification.

    Windows allows renaming a running executable on local NTFS. Keep the previous
    build alongside it. The running process continues until the user closes it.
    """
    if version_key(release.version) <= version_key(current):
        raise ValueError("Deze versie is al geïnstalleerd of ouder.")
    target = Path(executable).resolve(strict=True)
    backup = target.with_name(f"{target.stem}.{current}.previous.exe")
    if target.suffix.lower() != ".exe" or target.name.lower().endswith(".previous.exe"):
        raise ValueError("Open het gewone programmabestand om bij te werken.")
    handle = tempfile.NamedTemporaryFile(dir=target.parent, prefix=".studio-", suffix=".tmp", delete=False)
    staged = Path(handle.name)
    try:
        digest = hashlib.sha256()
        size = 0
        request = Request(release.exe_url, headers={"User-Agent": "Thiberta-Studio/" + current})
        with handle, urlopen(request, timeout=30) as response:
            while chunk := response.read(256 * 1024):
                size += len(chunk)
                if size > release.size:
                    raise ValueError("Het gedownloade bestand is te groot.")
                digest.update(chunk)
                handle.write(chunk)
            handle.flush()
            os.fsync(handle.fileno())
        if size != release.size or digest.hexdigest() != release.sha256:
            raise ValueError("De download is onvolledig of beschadigd.")
        # Preserve any existing backup, including files left by a manual rollback.
        if backup.exists():
            raise FileExistsError(f"Bewaar de vorige reservekopie eerst op een andere plek.\n{backup}")
        target.rename(backup)
        try:
            staged.rename(target)
        except OSError:
            backup.rename(target)
            raise
        return release.version
    finally:
        staged.unlink(missing_ok=True)

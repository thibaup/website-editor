"""Build, test and prepare the two GitHub release assets on Windows."""
import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import config
from updater import ASSET, Release, asset_url, legacy_asset_url, tag


def manifest_data(release):
    # Keep exe_url readable by installed 2.0.1 clients. New builds use download_url.
    return {**asdict(release), "download_url": release.exe_url,
            "exe_url": legacy_asset_url(release.version)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--notes", required=True, help="Korte Nederlandstalige releasenotities")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    output = root / "dist"
    program = output / ASSET
    version = config.APP_VERSION
    manifest = output / "update.json"
    manifest.unlink(missing_ok=True)
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "ThibertaWebsiteEditor.spec"],
                   cwd=root, check=True)
    with tempfile.TemporaryDirectory() as temp:
        result = Path(temp) / "smoke.json"
        subprocess.run([str(program), "--website", config.APP_BASE_DIR, "--smoke-test-output", str(result)],
                       cwd=root, check=True, timeout=100)
        details = json.loads(result.read_text(encoding="utf-8"))
        if not details["ok"] or details["version"] != version or details["executable_version"] != version:
            raise RuntimeError(f"Versiecontrole mislukt. {details}")
        print(details)
    with program.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    release = Release(version, asset_url(version), program.stat().st_size, checksum, args.notes.strip())
    manifest.write_text(json.dumps(manifest_data(release), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{tag(version)}  {program}  {manifest}")


if __name__ == "__main__":
    main()

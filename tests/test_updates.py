"""Offline release checks, update recovery and old/new website layouts."""
from dataclasses import asdict, replace
import hashlib
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import config
import updater
import website
from app import WebsiteEditorApp
from build_release import manifest_data


class UpdateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.exe = self.root / "Thiberta Studio.exe"
        self.exe.write_bytes(b"old")
        self.data = b"new version"
        self.current = "2.0.1.0"
        self.release = updater.Release("2.0.10.0", updater.asset_url("2.0.10.0"), len(self.data),
                                       hashlib.sha256(self.data).hexdigest(), "Nieuwe functies")
        self.response = json.dumps(asdict(self.release)).encode()

    def test_release_and_website_have_independent_destinations(self):
        self.assertEqual(config.REPO_URL, "https://github.com/thibaup/sparta-bornem")
        self.assertEqual(updater.MANIFEST,
                         "https://github.com/thibaup/website-editor/releases/latest/download/update.json")
        with patch("updater.urlopen", return_value=BytesIO(self.response)) as request:
            self.assertEqual(updater.latest_release(self.current), self.release)
            self.assertEqual(request.call_args.args[0].full_url, updater.MANIFEST)

    def test_existing_release_is_readable_after_rename(self):
        info = asdict(self.release)
        info["exe_url"] = updater.legacy_asset_url(self.release.version)
        with patch("updater.urlopen", return_value=BytesIO(json.dumps(info).encode())):
            self.assertEqual(updater.latest_release(self.current), self.release)

    def test_future_release_supports_installed_and_new_clients(self):
        info = manifest_data(self.release)
        self.assertEqual(info["exe_url"],
                         "https://github.com/thibaup/thiberta-studio/releases/download/v2.0.10/ThibertaWebsiteEditor.exe")
        self.assertEqual(info["download_url"],
                         "https://github.com/thibaup/website-editor/releases/download/v2.0.10/ThibertaWebsiteEditor.exe")
        with patch("updater.urlopen", return_value=BytesIO(json.dumps(info).encode())):
            self.assertEqual(updater.latest_release(self.current), self.release)
        info["download_url"] = "https://example.org/other.exe"
        with patch("updater.urlopen", return_value=BytesIO(json.dumps(info).encode())), self.assertRaises(ValueError):
            updater.latest_release(self.current)

    def test_no_downgrades_or_repeat_downloads(self):
        for version in (self.release.version, "2.1.0.0"):
            with patch("updater.urlopen", return_value=BytesIO(self.response)):
                self.assertIsNone(updater.latest_release(version))
            with self.assertRaises(ValueError):
                updater.install_update(self.release, self.exe, version)

    def test_rejects_bad_metadata(self):
        for change in (dict(version="test"), dict(exe_url="https://example.org/other.exe"),
                       dict(size=-1), dict(sha256=""), dict(size=True), dict(notes=1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                replace(self.release, **change)

    def test_network_failure_does_not_change_program(self):
        with patch("updater.urlopen", side_effect=TimeoutError), self.assertRaises(TimeoutError):
            updater.install_update(self.release, self.exe, self.current)
        self.assertEqual(self.exe.read_bytes(), b"old")
        self.assertEqual(list(self.root.iterdir()), [self.exe])

    def test_bad_checksum_or_incomplete_download_never_renames(self):
        for data in (b"partial", self.data + b"extra", b"x" * len(self.data)):
            with patch("updater.urlopen", return_value=BytesIO(data)), self.assertRaises(ValueError):
                updater.install_update(self.release, self.exe, self.current)
            self.assertEqual(self.exe.read_bytes(), b"old")
            self.assertEqual(list(self.root.iterdir()), [self.exe])

    def test_installs_exact_release_and_retains_backup(self):
        with patch("updater.urlopen", return_value=BytesIO(self.data)) as request:
            result = updater.install_update(self.release, self.exe, self.current)
            self.assertEqual(request.call_args.args[0].full_url, self.release.exe_url)
        self.assertEqual(result, self.release.version)
        self.assertEqual(self.exe.read_bytes(), self.data)
        self.assertEqual(next(self.root.glob("*.previous.exe")).read_bytes(), b"old")
        self.assertFalse(list(self.root.glob("*.tmp")))

    def test_existing_backup_is_never_overwritten(self):
        backup = self.root / f"Thiberta Studio.{self.current}.previous.exe"
        backup.write_bytes(b"saved")
        with patch("updater.urlopen", return_value=BytesIO(self.data)), self.assertRaises(FileExistsError):
            updater.install_update(self.release, self.exe, self.current)
        self.assertEqual(backup.read_bytes(), b"saved")
        self.assertEqual(self.exe.read_bytes(), b"old")

    def test_install_failure_restores_old_program(self):
        original = Path.rename

        def rename(source, dest):
            if source.suffix == ".tmp":
                raise PermissionError("locked")
            return original(source, dest)

        with patch("updater.urlopen", return_value=BytesIO(self.data)), \
             patch.object(Path, "rename", rename), self.assertRaises(PermissionError):
            updater.install_update(self.release, self.exe, self.current)
        self.assertEqual(self.exe.read_bytes(), b"old")
        self.assertEqual(list(self.root.iterdir()), [self.exe])

    def test_automatic_check_can_be_declined_without_download(self):
        app = WebsiteEditorApp.__new__(WebsiteEditorApp)
        app._closing = app._busy = app._manual_update = False
        app.root = Mock()
        app.root.grab_current.return_value = None
        app._run_async_task = Mock()
        with patch("app.sys.frozen", True, create=True), patch("app.messagebox.askyesno", return_value=False) as dialog:
            app._offer_update(self.release)
            dialog.assert_called_once()
            app._run_async_task.assert_not_called()

    def test_silent_offline_startup_manual_check_explains_failure(self):
        app = WebsiteEditorApp.__new__(WebsiteEditorApp)
        app._closing = app._busy = app._manual_update = False
        app.root = Mock()
        app.root.grab_current.return_value = None
        with patch("app.messagebox.showwarning") as warn:
            app._offer_update(TimeoutError())
            warn.assert_not_called()
            app._manual_update = True
            app._offer_update(TimeoutError())
            warn.assert_called_once()

    def test_manual_check_shares_pending_request(self):
        app = WebsiteEditorApp.__new__(WebsiteEditorApp)
        app._closing = app._checking_update = False
        app._installed_update = None
        app._run_async_task = Mock()
        app._check_for_app_update()
        app._check_for_app_update(manual=True)
        self.assertTrue(app._manual_update)
        app._run_async_task.assert_called_once()

    def site(self, folder):
        for name in ("index.html", "_header.html", "html/nieuws/nieuws-data.json",
                     "html/wedstrijden/json/kalender.json"):
            file = folder / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.touch()

    def test_portable_and_original_site_layouts(self):
        self.assertIsNone(website.discover(self.root))
        self.site(self.root)
        self.assertEqual(website.discover(self.root), self.root)
        self.site(self.root / "Website")
        self.assertEqual(website.discover(self.root), self.root / "Website")

    def test_remembered_location_and_missing_files(self):
        saved = self.root / "folder.txt"
        site = self.root / "club site"
        saved.write_text(str(site), encoding="utf-8")
        self.assertIsNone(website.discover(self.root, saved))
        self.site(site)
        self.assertEqual(website.discover(self.root, saved), site)
        (site / "_header.html").unlink()
        self.assertIsNone(website.discover(self.root, saved))

    def test_clone_will_not_reuse_existing_folder(self):
        with patch("website.subprocess.run") as run, self.assertRaises(FileExistsError):
            website.clone_site(self.root)
        run.assert_not_called()

    def test_clone_requests_only_website(self):
        with patch("website.subprocess.run", return_value=Mock(returncode=0)) as run:
            website.clone_site(self.root / "Website")
        self.assertIn(config.REPO_URL + ".git", run.call_args.args[0])
        self.assertNotIn(updater.REPOSITORY, run.call_args.args[0])

    def test_pull_rejects_the_editor_repository(self):
        app = WebsiteEditorApp.__new__(WebsiteEditorApp)
        app._run_git_command = Mock(return_value=Mock(returncode=0, stdout=updater.REPOSITORY))
        self.assertNotEqual(app._perform_git_pull_logic().returncode, 0)
        app._run_git_command.assert_called_once()

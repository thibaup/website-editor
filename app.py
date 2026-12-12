import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, Toplevel
from tkinter import font as tkFont
import os
import sys
import subprocess
import time
import json
import urllib.request
import random
import re
import webbrowser
from urllib.error import HTTPError, URLError
import threading
import queue
import http.server
import socketserver
import stat
import utils
import updater
try:
    from PIL import Image
except ImportError:
    Image = None
import warnings

# Prevent DecompressionBombError for large images
if Image is not None:
    Image.MAX_IMAGE_PIXELS = None
warnings.filterwarnings("ignore", category=UserWarning, module="PIL.Image")

# --- Config Loading with GUI Error Handling ---
try:
    import config
except ImportError:
    # Create a temporary root just to show the error
    temp_root = tk.Tk()
    temp_root.withdraw()
    messagebox.showerror("Fatal App Error", "config.py not found.\nPlease ensure the configuration file is present.")
    temp_root.destroy()
    sys.exit(1)

# --- Tab Imports ---
try:
    from tabs.news_tab import create_news_tab
    from tabs.records_tab import create_records_tab
    from tabs.calendar_tab import create_calendar_tab
    from tabs.documents_tab import create_documents_tab
    from tabs.trainers_tab import create_trainers_tab
    from tabs.sponsors_tab import create_sponsors_tab
    from tabs.bestuur_tab import create_people_tab
    from tabs.ages_tab import create_ages_tab
    from tabs.faq_tab import create_faq_tab
    from tabs.text_editor_tab import create_text_editor_tab
    from tabs.media_manager_tab import create_media_manager_tab
    from tabs.images_tab import create_images_tab
except ImportError as e:
    temp_root = tk.Tk()
    temp_root.withdraw()
    messagebox.showerror("Fatal App Error", f"Failed to load tab modules:\n{e}")
    temp_root.destroy()
    sys.exit(1)


from studio import Studio
from studio_style import BRAND, MUTED
from publish import review_changes, review_dialog


class WebsiteEditorApp(Studio):
    def __init__(self, root):
        self.root = root
        if not os.path.isfile(os.path.join(config.APP_BASE_DIR, "index.html")):
            raise FileNotFoundError("De gekozen websitemap ontbreekt of is onvolledig.")
        utils.recover_editor_transactions()
        self.root.title("Website-editor   ·   Sparta Bornem")
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        width, height = min(1380, sw-36), min(886, sh-95)
        self.root.geometry(f"{width}x{height}+{max(0,(sw-width)//2)}+{max(0,(sh-height)//2-28)}")
        self.root.minsize(min(970, width), min(590, height))
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self.text_editor_parsed_soups = {}
        self.tab_managers = {}
        self._busy = False
        self._checking_update = False
        self._installed_update = None
        self._closing = False
        self._discarding_changes = False
        self._async_results = queue.SimpleQueue()

        self._setup_styles()
        self._create_widgets()
        self._create_tabs()
        self._finish_shell()
        self.root.after(50, self._drain_async_results)
        self.root.after_idle(self._perform_initial_load)

    def _create_tabs(self):
        editors = dict(news=create_news_tab, records=create_records_tab, calendar=create_calendar_tab,
                       documents=create_documents_tab, trainers=create_trainers_tab,
                       bestuur_jury=create_people_tab, ages=create_ages_tab, faq=create_faq_tab,
                       sponsors=create_sponsors_tab, images=create_images_tab, media=create_media_manager_tab,
                       text_editor=create_text_editor_tab)
        for key in self.labels:
            frame = ttk.Frame(self.notebook,padding=8 if key in ("news","ages","sponsors","trainers","records") else 16)
            self.pages[key] = frame
            self.tab_managers[key] = editors[key](frame,self)
        self.tab_managers["calendar"]._calendar_load_from_json()
        self.tab_managers["preview"] = PreviewManager(None, self)

    def toggle_interaction(self, enable=True, task="Bezig met de website…"):
        """Disables/Enables tabs and buttons during heavy operations."""
        self._busy = not enable
        state = "normal" if enable else "disabled"
        self.git_publish_button.config(state=state)
        self.menu_button.config(state=state)
        self.preview_button.config(state=state)
        self.drafts_btn.config(state=state)
        if not enable:
            self._focus_before_busy = self.root.focus_get()
            self._busy_overlay = ttk.Frame(self.content, padding=30, takefocus=True)
            ttk.Label(self._busy_overlay, text=task).pack(expand=True)
            self._busy_overlay.place(relx=0, rely=0, relwidth=1, relheight=1)
            self._busy_overlay.lift()
            self._busy_overlay.bind('<KeyPress>', lambda event: 'break')
            self._busy_overlay.focus_set()
            self.root.config(cursor="watch")
            self.progress_bar.grid(row=0,column=2,padx=10)
            self.progress_bar.start(10)
        else:
            if getattr(self, '_busy_overlay', None):
                self._busy_overlay.destroy()
                self._busy_overlay = None
            focused = getattr(self, '_focus_before_busy', None)
            if focused and focused.winfo_exists():
                focused.focus_set()
            self.root.config(cursor="")
            self.progress_bar.stop()
            self.progress_bar.grid_remove()

    # --- Async Helper ---
    def _run_async_task(self, target_func, callback_func, *args):
        """Runs target_func in a thread, then calls callback_func on main thread with result."""
        def wrapper():
            try:
                result = target_func(*args)
            except Exception as e:
                result = e
            self._async_results.put((callback_func, result))

        thread = threading.Thread(target=wrapper, daemon=True)
        thread.start()

    def _drain_async_results(self):
        if self._closing:
            return
        try:
            while not self._async_results.empty():
                callback, result = self._async_results.get_nowait()
                try:
                    callback(result)
                except Exception as error:
                    self.toggle_interaction(True)
                    self.set_status(f"Bewerking mislukt: {error}", is_error=True)
                if self._closing:
                    return
        finally:
            if not self._closing:
                self.root.after(50, self._drain_async_results)

    # --- Startup Logic ---
    def _perform_initial_load(self):
        # Only check the application release. Website pulls remain manual.
        self._clear_status()
        if getattr(sys, "frozen", False):
            self.root.after(1200, self._check_for_app_update)

    def _start_pull(self):
        if self._closing:
            return
        if self._busy:
            return
        self.set_status("Website bijwerken…")
        self.toggle_interaction(False)
        self._run_async_task(self._perform_git_pull_logic, self._on_pull_complete)

    def _perform_git_pull_logic(self):
        target_branch = getattr(config, "GIT_TARGET_BRANCH", "main")
        remote = self._run_git_command(["git", "remote", "get-url", "origin"], "check website")
        if remote.returncode != 0 or remote.stdout.strip().removesuffix(".git") != config.REPO_URL:
            return subprocess.CompletedProcess([], 1, stdout="", stderr="Deze map is geen Git-kopie van de website van Sparta Bornem.")
        branch = self._run_git_command(["git", "symbolic-ref", "--quiet", "--short", "HEAD"], "check startup branch")
        if branch.returncode != 0 or branch.stdout.strip() != target_branch:
            return subprocess.CompletedProcess([], 1, stdout="", stderr=f"Huidige branch is niet '{target_branch}'; automatisch herladen overgeslagen.")
        return self._run_git_command(["git", "pull", "--ff-only", "origin", target_branch], "git pull (startup)")

    def _on_pull_complete(self, result):
        self.toggle_interaction(True)
        if isinstance(result, Exception) or result.returncode:
            detail = str(result) if isinstance(result,Exception) else result.stderr or result.stdout
            messagebox.showerror("Ophalen mislukt",detail,parent=self.root)
            self.set_status("Website bijwerken mislukt.",is_error=True)
        elif self._reload_all_tabs(automatic=True) is not False:
            self.set_status("Je lokale website is bijgewerkt.",duration_ms=4500)

    def set_status(self, message, is_error=False, duration_ms=0):
        if not hasattr(self, "status_var"): return
        self.status_var.set(message)
        self.status_label.config(foreground="#ae3345" if is_error else MUTED)
        self.status_icon.configure(image=self.theme.icon("info" if is_error else "check","#ae3345" if is_error else BRAND,14))

        if hasattr(self, "_status_clear_timer") and self._status_clear_timer:
            self.root.after_cancel(self._status_clear_timer)
            self._status_clear_timer = None

        if duration_ms > 0:
            self._status_clear_timer = self.root.after(duration_ms, self._clear_status)

    def _clear_status(self):
        timer = getattr(self,"_status_clear_timer",None)
        if timer:
            self.root.after_cancel(timer)
        if hasattr(self, "status_var"):
            self.status_var.set("Lokaal   ·   "+self.tips[self.section])
            self.status_label.config(foreground=MUTED)
            self.status_icon.config(image=self.theme.icon("check",BRAND,14))
        self._status_clear_timer = None

    def _unsaved_tab_keys(self):
        return [key for key, manager in self.tab_managers.items()
                if hasattr(manager, 'has_unsaved_changes') and manager.has_unsaved_changes()]

    def _reload_all_tabs(self, automatic=False):
        dirty = self._unsaved_tab_keys()
        if dirty and not automatic and not messagebox.askyesno(
                "Niet opgeslagen", "Er zijn niet-opgeslagen wijzigingen in: " + ', '.join(self.labels.get(k,k) for k in dirty) +
                ".\nToch alles herladen en die wijzigingen verwijderen?", icon='warning', parent=self.root):
            return
        self.set_status("Data herladen in tabs...", duration_ms=4000)

        reload_map = {
            "news": "_news_load_and_populate_treeview",
            "records": "_records_discover_and_populate_categories",
            "calendar": "_calendar_load_from_json",
            "documents": ["_rep_load", "_dl_load"],
            "trainers": "_trainers_load",
            "bestuur_jury": "reload",
            "ages": "_load_ages",
            "faq": "reload_data",
            "sponsors": "_load_sponsors",
            "images": "reload_data",
            "media": "reload_data",
            "text_editor": "_scan_and_populate_files",
        }

        failures = []
        self._discarding_changes = True
        try:
            for key, methods in reload_map.items():
                if automatic and key in dirty:
                    continue
                manager = self.tab_managers.get(key)
                if not manager: continue
                method_list = methods if isinstance(methods, (list, tuple)) else [methods]
                for method_name in method_list:
                    if hasattr(manager, method_name):
                        try:
                            if getattr(manager, method_name)() is False:
                                failures.append(key)
                        except Exception as e:
                            failures.append(key)
                            print(f"Error reloading tab '{key}' via '{method_name}': {e}")

        finally:
            self._discarding_changes = False
        self.root.update_idletasks()
        utils.cleanup_pending_assets(self)
        if failures:
            self.set_status("Herladen mislukt voor: " + ', '.join(self.labels.get(k,k) for k in sorted(set(failures))), is_error=True)
            return False
        self.set_status("Lokale bestanden opnieuw geladen. Je openstaande wijzigingen blijven behouden." if automatic and dirty
                        else "Lokale bestanden opnieuw geladen.", duration_ms=3000)

    def _git_paths(self):
        base = getattr(config, "APP_BASE_DIR", "")
        g = os.path.join(base, ".git")
        return g, os.path.join(g, "index"), os.path.join(g, "index.lock")

    def _ensure_git_configs(self):
        self._run_git_command(["git", "config", "core.quotepath", "false"], "config")
        self._run_git_command(["git", "config", "core.longpaths", "true"], "config")

    def _clear_stale_git_lock(self, stale_after_seconds=15 * 60):
        _, _, lock = self._git_paths()
        try:
            if not os.path.exists(lock):
                return True
            age_seconds = time.time() - os.path.getmtime(lock)
            if age_seconds < stale_after_seconds:
                return False
            os.remove(lock)
            return True
        except Exception:
            return False

    def _ensure_git_index_writable(self):
        _, idx, _ = self._git_paths()
        try:
            if os.path.exists(idx):
                os.chmod(idx, stat.S_IWRITE)
        except Exception:
            pass

    def _recover_git_index(self, rebuild=False):
        # Never delete the index or reset staging to recover a write error.
        self._ensure_git_index_writable()
        _, _, lock = self._git_paths()
        return not os.path.exists(lock)

    def _is_index_write_error(self, result):
        s = (result.stderr or "") + (result.stdout or "")
        s = s.lower()
        return ("could not write index" in s) or ("index.lock" in s) or ("invalid write operation detected" in s)

    def _run_git_index_safe(self, cmd, desc):
        res = self._run_git_command(cmd, desc)
        if res.returncode != 0 and self._is_index_write_error(res):
            if self._recover_git_index(rebuild=False):
                res = self._run_git_command(cmd, desc + " (retry)")
        return res

    def _run_git_command(self, command_list, description):
        # Note: This is called from background threads now.
        # Do not touch GUI widgets directly here (except thread-safe ones or via queue, but set_status uses var.set which is mostly safe in Tkinter, though better to be careful)

        self._ensure_git_index_writable()
        # self.set_status(f"Uitvoeren {description}...") # Avoid GUI updates from thread if possible

        if not os.path.isdir(config.APP_BASE_DIR):
            return subprocess.CompletedProcess(command_list, -1, stdout="", stderr="Base directory not found.")

        startupinfo = None
        if sys.platform == "win32":
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = subprocess.SW_HIDE

        try:
            return subprocess.run(
                command_list,
                cwd=config.APP_BASE_DIR,
                capture_output=True,
                text=True,
                check=False,
                encoding="utf-8",
                errors="replace",
                startupinfo=startupinfo,
                timeout=60,
            )
        except (OSError, subprocess.SubprocessError) as e:
            return subprocess.CompletedProcess(command_list, -1, stdout="", stderr=str(e))

    # --- Git Publish Workflow (Async) ---
    def _git_publish_click(self):
        if self._busy:
            return
        dirty = self._unsaved_tab_keys()
        if dirty:
            messagebox.showwarning("Eerst opslaan", "Sla eerst de wijzigingen op in " + ', '.join(self.labels.get(k,k) for k in dirty), parent=self.root)
            return
        cleanup_errors = utils.cleanup_pending_assets(self)
        if cleanup_errors:
            messagebox.showerror("Bestanden opruimen mislukt", '\n'.join(cleanup_errors), parent=self.root)
            return
        self.set_status("Wijzigingen controleren…")
        self.toggle_interaction(False)
        self._run_async_task(review_changes,self._on_review_ready,self._run_git_command)

    def _on_review_ready(self,result):
        self.toggle_interaction(True)
        if isinstance(result,Exception):
            messagebox.showerror("Controle mislukt",str(result),parent=self.root)
            self.set_status("Controle mislukt. Er is niets gepubliceerd.",is_error=True)
            return
        rows, ahead = result
        if not rows and not ahead:
            self.set_status("Er is niets om te publiceren.",duration_ms=5000)
            return
        commit_msg = review_dialog(self,rows,ahead)
        if not commit_msg:
            self.set_status("Publicatie geannuleerd.",duration_ms=3000)
            return
        self.set_status("Publiceren…")
        self.toggle_interaction(False)
        self._run_async_task(self._publish_reviewed,self._on_publish_complete,commit_msg,result)

    def _publish_reviewed(self,commit_msg,reviewed):
        if review_changes(self._run_git_command)!=reviewed:
            return False, "De bestandslijst is intussen gewijzigd. Controleer de publicatie opnieuw."
        return self._publication_workflow(commit_msg, reviewed)

    def _on_publish_complete(self, result):
        self.toggle_interaction(True)

        if isinstance(result, Exception):
            messagebox.showerror("Systeemfout", f"Er is een fout opgetreden:\n{result}", parent=self.root)
            self.set_status("Publicatie gecrasht.", is_error=True)
            return

        success, message = result
        if success:
            refreshed = self._reload_all_tabs(automatic=True)
            messagebox.showinfo("Publicatie voltooid", message, parent=self.root)
            if refreshed is False:
                return
            self.set_status("Publicatie voltooid.", duration_ms=5000)
        else:
            messagebox.showerror("Publicatie Mislukt", message, parent=self.root)
            self.set_status("Publicatie mislukt.", is_error=True)

    def _publication_workflow(self, commit_msg, reviewed=None):
        self._ensure_git_configs()
        target_branch = getattr(config, "GIT_TARGET_BRANCH", "main")
        branch = self._run_git_command(["git", "symbolic-ref", "--quiet", "--short", "HEAD"], "check branch")
        if branch.returncode != 0 or branch.stdout.strip() != target_branch:
            return False, f"Publiceren vereist de lokale branch '{target_branch}'. Huidige branch: {branch.stdout.strip() or 'onbekend'}."
        status = self._run_git_command(["git", "status", "--porcelain"], "check status")
        if status.returncode != 0:
            return False, f"Kon status niet controleren:\n{status.stderr}"
        conflicts = self._run_git_command(["git", "diff", "--name-only", "--diff-filter=U"], "check conflicts")
        if conflicts.returncode != 0 or conflicts.stdout.strip():
            return False, "Los eerst bestaande Git-conflicten op voordat je publiceert."

        stash_id = None

        def stash_head():
            result = self._run_git_command(["git", "rev-parse", "--verify", "refs/stash"], "check stash")
            return result.stdout.strip() if result.returncode == 0 else None

        def restore_local_changes():
            if not stash_id:
                return True, ""
            restored = self._run_git_index_safe(["git", "stash", "apply", "--index", stash_id], "restore editor changes")
            if restored.returncode != 0:
                return False, f"Lokale wijzigingen blijven bewaard in stash {stash_id}.\nHerstellen vereist aandacht; er zijn mogelijk conflicten.\n{restored.stderr or restored.stdout}"
            # Drop only this operation's stash, leaving any pre-existing stashes alone.
            listed = self._run_git_command(["git", "stash", "list", "--format=%gd:%H"], "find restored stash")
            for line in listed.stdout.splitlines():
                reference, _, identity = line.partition(':')
                if identity == stash_id:
                    self._run_git_command(["git", "stash", "drop", reference], "drop restored stash")
                    break
            return True, ""

        if status.stdout.strip():
            previous = stash_head()
            excludes = getattr(config, "GIT_STASH_EXCLUDES", [])
            pathspec = ["--", "."] + [f":(exclude){path}" for path in excludes]
            result = self._run_git_index_safe(["git", "stash", "push", "-u", "-m", "Website editor publication"] + pathspec, "save local changes")
            current = stash_head()
            if current and current != previous:
                stash_id = current
            if result.returncode != 0:
                _, recovery = restore_local_changes()
                return False, f"Stash mislukt:\n{result.stderr or result.stdout}\n{recovery}"

        pulled = self._run_git_command(["git", "pull", "--ff-only", "origin", target_branch], "git pull")
        restored, recovery = restore_local_changes()
        if pulled.returncode != 0:
            return False, f"Pull mislukt. {'Lokale wijzigingen zijn hersteld.' if restored else recovery}\n{pulled.stderr or pulled.stdout}"
        if not restored:
            return False, recovery

        publish_excludes = getattr(config, "GIT_STASH_EXCLUDES", [])
        publish_pathspec = ["--", "."] + [f":(exclude){path}" for path in publish_excludes]
        if reviewed is not None:
            # Pulling and restoring local work may change the proposed publication.
            if review_changes(self._run_git_command) != reviewed:
                return False, "De bestandslijst is tijdens het ophalen gewijzigd. Controleer de publicatie opnieuw."
            local = [path for kind, path in reviewed[0] if kind != "Lokale commit"]
            if not local:
                return self._push_site(target_branch)
            publish_pathspec = ["--"] + [f":(literal){path}" for path in local]
        added = self._run_git_index_safe(["git", "add"] + publish_pathspec, "git add")
        if added.returncode != 0:
            return False, f"Git add mislukt:\n{added.stderr}"
        staged = self._run_git_command(["git", "diff", "--cached", "--quiet"] + publish_pathspec, "check staged changes")
        if staged.returncode not in (0, 1):
            return False, f"Kon wijzigingen niet controleren:\n{staged.stderr}"
        if staged.returncode == 1:
            committed = self._run_git_index_safe(["git", "commit", "--only", "-m", commit_msg] + publish_pathspec, "git commit")
            if committed.returncode != 0:
                return False, f"Commit mislukt:\n{committed.stderr or committed.stdout}"
        return self._push_site(target_branch)

    def _push_site(self, target_branch):
        pushed = self._run_git_command(["git", "push", "origin", f"HEAD:{target_branch}"], "git push")
        if pushed.returncode != 0:
            return False, f"Push mislukt; lokale wijzigingen en commits zijn bewaard.\n{pushed.stderr or pushed.stdout}"
        return True, "Wijzigingen succesvol gepubliceerd."

    def _on_close(self):
        if self._busy:
            self.set_status("Wacht tot de huidige bewerking klaar is voordat je afsluit.", duration_ms=4000)
            return
        dirty = self._unsaved_tab_keys()
        if dirty and not messagebox.askyesno("Niet opgeslagen", "Er zijn niet-opgeslagen wijzigingen in: " +
                                            ', '.join(self.labels.get(k,k) for k in dirty) + ".\nAfsluiten zonder deze wijzigingen op te slaan?",
                                            icon='warning', parent=self.root):
            return
        self._destroy_app()

    def _destroy_app(self):
        utils.cleanup_pending_assets(self, include_drafts=False)
        self._closing = True
        for m in self.tab_managers.values():
            if hasattr(m, "destroy"):
                m.destroy()
        self.root.destroy()

    # --- Version & Updates ---
    def _version_tuple(self, s):
        nums = [int(x) for x in re.findall(r"\d+", str(s))][:4]
        while len(nums) < 4: nums.append(0)
        return tuple(nums)

    def _win_file_version(self, path):
        try:
            import ctypes, ctypes.wintypes
            size = ctypes.windll.version.GetFileVersionInfoSizeW(path, None)
            if not size: return "0.0.0.0"
            res = ctypes.create_string_buffer(size)
            ctypes.windll.version.GetFileVersionInfoW(path, 0, size, res)
            lptr = ctypes.c_void_p()
            lsize = ctypes.wintypes.UINT()
            if not ctypes.windll.version.VerQueryValueW(res, "\\VarFileInfo\\Translation", ctypes.byref(lptr), ctypes.byref(lsize)):
                return "0.0.0.0"
            lang = ctypes.cast(lptr.value, ctypes.POINTER(ctypes.c_ushort))[0]
            codepage = ctypes.cast(lptr.value, ctypes.POINTER(ctypes.c_ushort))[1]
            block = f"\\StringFileInfo\\{lang:04x}{codepage:04x}\\FileVersion"
            if not ctypes.windll.version.VerQueryValueW(res, block, ctypes.byref(lptr), ctypes.byref(lsize)):
                return "0.0.0.0"
            return ctypes.wstring_at(lptr.value)
        except Exception:
            return "0.0.0.0"

    def _current_app_version(self):
        if sys.platform == "win32" and getattr(sys, "frozen", False):
            return self._win_file_version(sys.executable)
        return getattr(config, "APP_VERSION", "0.0.0.0")

    def _check_for_app_update(self, manual=False):
        if self._closing:
            return
        if self._installed_update:
            if manual:
                messagebox.showinfo("Update geïnstalleerd",
                                    f"Open de editor opnieuw om versie {self._installed_update} te gebruiken.",
                                    parent=self.root)
            return
        if manual:
            self.set_status("Zoeken naar een editorupdate…", duration_ms=10000)
        if self._checking_update:
            self._manual_update = self._manual_update or manual
            return
        self._checking_update = True
        self._manual_update = manual
        self._run_async_task(updater.latest_release, self._offer_update, config.APP_VERSION)

    def _offer_update(self, release):
        if self._closing:
            return
        if self._busy or self.root.grab_current():
            self.root.after(600, lambda: self._offer_update(release))
            return
        self._checking_update = False
        if self._manual_update:
            self._clear_status()
        if isinstance(release, Exception):
            if self._manual_update:
                messagebox.showwarning("Controleren mislukt",
                                       f"Kan GitHub niet controleren. Probeer het later opnieuw.\n\n{release}",
                                       parent=self.root)
            return
        if release is None:
            if self._manual_update:
                messagebox.showinfo("Editor is bijgewerkt",
                                    f"Je gebruikt de nieuwste versie van Thiberta Studio ({config.APP_VERSION}).",
                                    parent=self.root)
            return
        if not getattr(sys, "frozen", False):
            if messagebox.askyesno("Nieuwe editor beschikbaar", "Open de nieuwe release op GitHub?", parent=self.root):
                webbrowser.open(updater.REPOSITORY + "/releases/latest")
            return
        prompt = (f"Thiberta Studio {release.version} is beschikbaar. Je gebruikt {config.APP_VERSION}.\n\n"
                  f"{release.notes}\n\nNu downloaden en installeren? Je kunt verder werken. "
                  "De nieuwe versie start de volgende keer dat je de editor opent. Je website blijft ongewijzigd.")
        if messagebox.askyesno("Editor bijwerken", prompt, parent=self.root):
            self.toggle_interaction(False, "Editorupdate downloaden en controleren…")
            self._run_async_task(updater.install_update, self._update_complete,
                                 release, sys.executable, config.APP_VERSION)

    def _update_complete(self, result):
        self.toggle_interaction(True)
        if isinstance(result, Exception):
            if messagebox.askyesno("Installatie mislukt",
                                   f"De editor kon niet worden bijgewerkt.\n\n{result}\n\n"
                                   "Wil je de release op GitHub openen om handmatig bij te werken?",
                                   parent=self.root):
                webbrowser.open(updater.REPOSITORY + "/releases/latest")
            return
        self._installed_update = result
        messagebox.showinfo("Update geïnstalleerd",
                            f"Versie {result} is klaar. Sla je werk op en open de editor opnieuw wanneer je wilt.",
                            parent=self.root)


class PreviewManager:
    def __init__(self, frame, app):
        self.app = app
        self.frame = frame
        self.toolbar = None
        self.view = None
        self.port = None
        self.server = None
        self.server_thread = None
        self.url_var = tk.StringVar()

        if self.frame is not None:
            self.toolbar = ttk.Frame(self.frame)
            self.toolbar.pack(side="top", fill="x")
            self.view = ttk.Frame(self.frame, padding=16)
            self.view.pack(side="top", fill="both", expand=True)
            self.open_btn = ttk.Button(self.toolbar, text="Open in browser", command=self._open_ext)
            self.copy_btn = ttk.Button(self.toolbar, text="Kopieer link", command=self._copy_link)
            self.open_btn.pack(side="left", padx=(0, 6))
            self.copy_btn.pack(side="left", padx=(0, 6))

        if self.view is not None:
            self._start_server()
            self._render_link()

    def _site_dir(self):
        base = getattr(config, "APP_BASE_DIR", "") or ""
        if base and os.path.isdir(base): return base
        if getattr(sys, "frozen", False): return os.path.dirname(sys.executable)
        return os.getcwd()

    def _url(self, path=""):
        return f"http://127.0.0.1:{self.port}/" + path

    def _start_server(self):
        import mimetypes, posixpath, shutil
        from urllib.parse import unquote
        root_dir = self._site_dir()

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args): pass
            def do_GET(self):
                raw_path = unquote(self.path.split("?", 1)[0].split("#", 1)[0])
                parts = raw_path.replace('\\', '/').split('/')
                # Preview only public website assets, never editor source or .git data.
                if any(part == '..' or part.startswith('.') for part in parts if part):
                    self.send_error(404); return
                p = posixpath.normpath(raw_path).lstrip('/')
                allowed_roots = {'html', 'css', 'js', 'images', 'docs'}
                allowed_files = {'index.html', '_header.html', '_footer.html'}
                if p not in ('', '.') and p not in allowed_files and p.split('/')[0] not in allowed_roots:
                    self.send_error(404); return
                full = os.path.normpath(os.path.join(root_dir, p))
                if os.path.isdir(full): full = os.path.join(full, 'index.html')
                try:
                    root_abs = os.path.normcase(os.path.realpath(root_dir))
                    full_abs = os.path.normcase(os.path.realpath(full))
                    if os.path.commonpath([root_abs, full_abs]) != root_abs:
                        self.send_error(404); return
                    with open(full, 'rb') as f:
                        ctype = mimetypes.guess_type(full)[0] or 'application/octet-stream'
                        if ctype.startswith('text/') or ctype in ('application/json', 'application/javascript'):
                            ctype += '; charset=utf-8'
                        self.send_response(200)
                        self.send_header('Content-Type', ctype)
                        self.send_header('Content-Length', str(os.fstat(f.fileno()).st_size))
                        self.send_header('Cache-Control', 'no-store')
                        self.send_header('X-Content-Type-Options', 'nosniff')
                        self.end_headers()
                        shutil.copyfileobj(f, self.wfile)
                except (FileNotFoundError, PermissionError, ValueError):
                    self.send_error(404)

        class ThreadedServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
            daemon_threads = True
            allow_reuse_address = True

        self.server = ThreadedServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]

        self.server_thread = threading.Thread(target=self.server.serve_forever, args=(.12,), daemon=True)
        self.server_thread.start()

    def _render_link(self):
        if self.view is None:
            return
        for w in self.view.winfo_children(): w.destroy()
        url = self._url()
        self.url_var.set(url)

        container = ttk.Frame(self.view)
        container.place(relx=0.5, rely=0.5, anchor="center")

        card = ttk.Frame(container, style="Card.TFrame")
        card.grid(row=0, column=0, sticky="nsew")

        ttk.Label(card, text="Live Preview", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(card, text="Open de website in je browser:", style="Desc.TLabel").grid(row=1, column=0, sticky="w", pady=(8, 10))

        entry = ttk.Entry(card, width=50)
        entry.grid(row=2, column=0, sticky="w")
        entry.insert(0, url)
        entry.configure(state="readonly")

        ttk.Button(card, text="Openen", command=self._open_ext).grid(row=3, column=0, sticky="e", pady=(10,0))

    def _copy_link(self):
        self.app.root.clipboard_clear()
        self.app.root.clipboard_append(self._url())
        self.app.set_status("Link gekopieerd.", duration_ms=2500)

    def _open_ext(self):
        webbrowser.open(self._url())

    def get_url(self): return self._url()
    def open_external(self): self._open_ext()

    def destroy(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()


if __name__ == "__main__":
    root = tk.Tk()
    app = WebsiteEditorApp(root)
    root.mainloop()

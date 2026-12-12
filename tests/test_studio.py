"""Regression coverage for the separate desktop edition. No live Git calls."""
from pathlib import Path
import tempfile
import json
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace
import subprocess

from app import WebsiteEditorApp
from publish import review_changes
from tabs.calendar_tab import CalendarEventDialog
from tabs.news_tab import NewsTab
from tabs.text_editor_tab import TextEditorTab
from tabs.records_tab import RecordsTab
import config


class StudioTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.report_callback_exception = self.catch
        self.addCleanup(self.cleanup)
        self.errors=[]
        self.shell=SimpleNamespace(root=self.root,default_font_family='Segoe UI',set_status=Mock())

    def catch(self,kind,error,tb):
        self.errors.append(error)

    def cleanup(self):
        self.root.update_idletasks()
        for cb in self.root.tk.call('after','info'):
            self.root.after_cancel(cb)
        self.root.destroy()
        self.assertEqual(self.errors,[])

    def test_sidebar_switch_preserves_unfinished_work_and_preview(self):
        with patch.object(WebsiteEditorApp,"_run_git_command") as git, patch("tkinter.messagebox.showerror") as errors:
            app = WebsiteEditorApp(self.root)
            self.root.update()
            self.assertEqual(app.section,"news")
            self.assertEqual(len(app.pages),12)
            self.assertNotIn("home",app.pages)
            m = app.tab_managers["news"]
            m.news_entry_title.insert("end"," draft")
            for key in app.labels:
                app.go(key)
                self.root.update_idletasks()
                self.assertEqual(app.section,key)
                self.assertTrue(app._preview_path() or key in ("media","text_editor","records"))
            app._first_draft()
            self.assertEqual(app.section,"news")
            self.assertTrue(m.news_entry_title.get().endswith(" draft"))
            self.assertEqual(app._unsaved_tab_keys(),["news"])
            with patch("tkinter.messagebox.showwarning") as warn:
                app._git_publish_click()
                warn.assert_called_once()
            git.assert_not_called()
            errors.assert_not_called()
            app._closing=True

    def test_news_cursor_selection_filter_and_new_article_undo(self):
        f=self.base / "news.json"
        f.write_text(json.dumps([{"id":"a","date":"2026-03-20","title":"Finale","category":"Wedstrijd",
                                  "full_content":"<strong>Winnaar</strong>"}]))
        with patch.object(config,"NEWS_JSON_FILE_PATH",str(f)):
            m=NewsTab(ttk.Frame(self.root),self.shell)
            m._news_load_selected_into_form("a")
            text=m.news_text_full_content
            text.mark_set("insert","1.2")
            text.tag_add("sel","1.2","1.4")
            self.assertFalse(m.has_unsaved_changes())
            m.news_entry_title.insert("end","!")
            m.news_search_var.set("nonexistent")
            self.assertFalse(m.news_tree.get_children())
            m.news_search_var.set("winnaar")
            self.assertEqual(m.news_tree.get_children(),("a",))
            self.assertEqual(m.news_entry_title.get(),"Finale!")
            self.assertTrue(m.has_unsaved_changes())
            m._news_clear_form(force=True)
            with self.assertRaises(tk.TclError):
                text.edit_undo()
            self.assertFalse(m.has_unsaved_changes())

    def test_news_edit_save_reopen(self):
        f=self.base/"news.json"
        f.write_text("[]")
        with patch.object(config,"NEWS_JSON_FILE_PATH",str(f)):
            tab=NewsTab(ttk.Frame(self.root),self.shell)
            tab.news_entry_title.insert(0,"Training")
            tab.news_text_full_content.insert("1.0","Een nieuw bericht")
            tab.news_search_var.set("hidden")
            tab._news_save_or_update_article()
            self.root.update()
            item=json.loads(f.read_text(encoding="utf-8"))[0]
            self.assertEqual(item["full_content"],"Een nieuw bericht")
            self.assertTrue(tab.news_tree.exists(item["id"]))
            self.assertFalse(tab.has_unsaved_changes())
            tab._news_clear_form(force=True)
            tab._news_load_selected_into_form(item["id"])
            self.assertEqual(tab.news_entry_title.get(),"Training")

    def test_event_preserves_extra_fields_and_normalizes_date(self):
        row={"date":"2026-3-7","name":"Cross","color":"green","custom":123,"url":"https://example.org"}
        with patch.object(CalendarEventDialog,"wait_window"):
            dialog=CalendarEventDialog(self.root,"test",row)
            dialog.entry_name.insert("end"," finale")
            dialog.on_ok()
        self.assertEqual(dialog.result["date"],"2026-03-07")
        self.assertEqual(dialog.result["name"],"Cross finale")
        self.assertEqual(dialog.result["custom"],123)
        self.assertEqual(dialog.result["url"],row["url"])

    def test_page_externally_changed_after_loading(self):
        file=self.base/"page.html"
        file.write_text("<html><body><p>First</p></body></html>")
        tab=TextEditorTab(ttk.Frame(self.root),self.shell)
        tab.current_file_path=str(file)
        tab._load_file_into_editor()
        tab.editor.insert("1.0","Draft ")
        file.write_text("<html>Another change</html>")
        with patch("tkinter.messagebox.showwarning") as warning:
            tab._save_file()
            warning.assert_called_once()
        self.assertEqual(file.read_text(),"<html>Another change</html>")
        self.assertTrue(tab.has_unsaved_changes())
        tab._reset_editor_state()
        self.assertFalse(tab.editor.edit_modified())

    def test_rejected_header_edit_keeps_record_page(self):
        folder=self.base/"html"/"clubrecords"/"Team"
        folder.mkdir(parents=True)
        page=folder/"Springen.html"
        page.write_text("kept")
        (self.base/"_header.html").write_text("unchanged")
        with patch.object(config,"RECORDS_BASE_DIR_ABSOLUTE",str(folder.parent)), \
             patch("utils.records_discover_files",return_value={"Team":{"Springen":str(page)}}):
            tab=RecordsTab(ttk.Frame(self.root),self.shell)
            tab.nav_tree.selection_set(next(iter(tab.nav_tree_map)))
            with patch("tkinter.messagebox.askyesno",return_value=True), \
                 patch("tkinter.messagebox.showerror") as error, \
                 patch("utils.records_header_remove_type",side_effect=ValueError("custom markup")):
                tab._delete_selected_type()
                error.assert_called_once()
            self.assertEqual(page.read_text(),"kept")


class ReviewTests(unittest.TestCase):
    def test_review_uses_real_paths_including_spaces(self):
        def run(cmd, desc):
            data={"symbolic-ref":"main\n","remote":config.REPO_URL+".git\n",
                  "status":" M html/test file.html\0?? images/é.jpg\0",
                  "rev-list":"0\n"}
            return subprocess.CompletedProcess(cmd,0,data[cmd[1]],"")
        self.assertEqual(review_changes(run),([("Gewijzigd","html/test file.html"),("Nieuw","images/é.jpg")],0))

    def test_review_stops_if_another_file_appears(self):
        app=WebsiteEditorApp.__new__(WebsiteEditorApp)
        app._publication_workflow=Mock()
        with patch("app.review_changes",return_value=([("Nieuw","docs/file.pdf")],0)):
            success,message=app._publish_reviewed("Update",([],0))
        self.assertFalse(success)
        app._publication_workflow.assert_not_called()

    def test_studio_sparse_publish_to_offline_test_repository(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp)
            remote=base/"remote.git"
            repo=base/"Website"
            def git(cwd,*args):
                return subprocess.run(["git",*args],cwd=cwd,check=True,capture_output=True,text=True).stdout
            git(base,"init","--bare","--initial-branch=main",str(remote))
            git(base,"clone",str(remote),str(repo))
            git(repo,"config","user.name","Test")
            git(repo,"config","user.email","test@example.invalid")
            (repo/"html").mkdir()
            (repo/"html"/"test.html").write_text("before")
            (repo/"app.py").write_text("old source")
            git(repo,"add",".")
            git(repo,"commit","-m","original")
            git(repo,"push","-u","origin","main")
            git(repo,"sparse-checkout","set","--no-cone","/html/")
            (repo/"html"/"test.html").write_text("after")
            (repo/"html"/"another page.html").write_text("new")
            app=WebsiteEditorApp.__new__(WebsiteEditorApp)
            with patch.object(config,"APP_BASE_DIR",str(repo)), patch.object(config,"REPO_URL",git(repo,"remote","get-url","origin").strip().removesuffix(".git")):
                reviewed=review_changes(app._run_git_command)
                ok,msg=app._publish_reviewed("Update",reviewed)
            self.assertTrue(ok,msg)
            self.assertEqual(git(remote,"show","main:html/test.html"),"after")
            self.assertEqual(git(remote,"show","main:html/another page.html"),"new")
            self.assertEqual(git(remote,"show","main:app.py"),"old source")
            self.assertEqual(git(repo,"status","--porcelain"),"")

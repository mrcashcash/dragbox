from tkinter import messagebox
import os
import shutil
import subprocess
import tempfile
import time
from collections import defaultdict
import queue
import struct
import win32clipboard
from watchdog.observers import Observer
from file_watcher import ChangeHandler
from ui import FileDropboxUI
from file_dragdrop import DragDropHandler
from file_processing import FileProcessor
from file_watching import FileWatcher

class FileDropbox:
    def __init__(self, master):
        self.master = master
        self.master.title("Live File/Folder to TXT Converter")
        self.master.geometry("600x550") # Increased height for new input field
        self.master.minsize(500, 450)

        self.temp_dir = tempfile.mkdtemp()
        self.file_paths = {}
        self.original_paths = {}
        self.tree_items = {}
        # New dictionary to map original file paths to their treeview item ID
        self.original_path_to_item_id = {}


        self.update_queue = queue.Queue()
        self.event_handler = ChangeHandler(self.update_queue)

        self.file_processor = None
        self.file_watcher = None
        self.dragdrop_handler = None
        self.ui = None

        self.setup_components()

        self.master.protocol("WM_DELETE_WINDOW", self.on_closing)

    def setup_components(self):
        self.ui = FileDropboxUI(
            self.master,
            on_drop_callback=self.on_drop,
            on_click_callback=self.on_click,
            on_drag_motion_callback=self.on_drag_motion,
            on_release_callback=self.on_release,
            show_in_folder_callback=self.show_in_folder,
            reset_all_callback=self.reset_all
        )
        # Pass the new dictionary to the file processor
        self.file_processor = FileProcessor(
            self.temp_dir, self.ui.tree, self.tree_items,
            self.get_allowed_extensions, self.original_path_to_item_id
        )
        self.file_watcher = FileWatcher(self.event_handler, self.update_queue, self.original_paths, self.process_file)
        self.dragdrop_handler = DragDropHandler(self.ui.tree, self.tree_items, self.master)

        self.file_watcher.check_queue(self.master)

    def get_allowed_extensions(self):
        """Gets and parses the allowed extensions from the UI."""
        ext_string = self.ui.ext_entry.get()
        if not ext_string:
            messagebox.showinfo("Information", "Please enter at least one file extension to process (e.g., .txt, .py).")
            return None
        return tuple(f".{ext.strip().lstrip('.')}" for ext in ext_string.split(',') if ext.strip())


    def on_click(self, event):
        self.dragdrop_handler.on_click(event)

    def on_drag_motion(self, event):
        self.dragdrop_handler.on_drag_motion(event)

    def on_release(self, event):
        self.dragdrop_handler.on_release(event)

    def on_drop(self, event):
        allowed_extensions = self.get_allowed_extensions()
        if not allowed_extensions:
            return

        paths = self.master.tk.splitlist(event.data)
        for path in paths:
            self.file_processor.process_path(path)

    def process_file(self, original_path, watch=True):
        """
        Processes a single file, either from a drop, a folder scan, or a watcher event.
        The logic for placing the file in the tree is now handled by add_file_to_tree.
        """
        allowed_extensions = self.get_allowed_extensions()
        if not allowed_extensions and not original_path.endswith('.txt'): # Allow .txt for generic processing
             return

        converted_path = None
        if original_path.endswith(allowed_extensions):
            converted_path = self.file_processor.convert_file_to_txt(original_path, os.path.splitext(os.path.basename(original_path))[0] + ".txt", watch)
        else:
            # This allows dropping other file types to be copied without conversion to txt content
            converted_path = self.file_processor.process_generic_file(original_path, watch)

        if converted_path:
            # add_file_to_tree will handle both new items and updates automatically
            self.file_processor.add_file_to_tree(converted_path, original_path)
            # Add to original_paths so the watcher knows to act on it
            self.original_paths[original_path] = converted_path


        if watch:
            self.file_watcher.watch_path(original_path)

    def show_in_folder(self):
        selected_items = self.ui.tree.selection()
        if not selected_items:
            messagebox.showinfo("Information", "Please select a file from the tree first.")
            return

        selected_item = selected_items[0]
        if selected_item not in self.tree_items:
            messagebox.showinfo("Information", "Please select a file (not a folder).")
            return

        file_path = self.tree_items[selected_item]

        if not (file_path and os.path.exists(file_path)):
            messagebox.showerror("Error", "File not found. It may have been moved or deleted.")
            return

        if os.name == 'nt':
            try:
                subprocess.run(
                    ['explorer', '/select,', os.path.normpath(file_path)],
                    check=False,
                    creationflags=subprocess.CREATE_NO_WINDOW
                )
            except FileNotFoundError:
                messagebox.showerror("Error", "Could not find 'explorer.exe'. This feature is for Windows only.")
            except Exception as e:
                messagebox.showerror("Error", f"Could not open the folder: {e}")
        else:
            messagebox.showinfo("Unsupported OS", f"This feature is for Windows. The file's folder is:\n{os.path.dirname(file_path)}")

    def reset_all(self):
        result = messagebox.askyesno("Reset All", "This will clear all files and reset the application. Are you sure?")
        if not result:
            return

        try:
            if self.file_watcher.observer.is_alive():
                self.file_watcher.stop()

            for item in self.ui.tree.get_children():
                self.ui.tree.delete(item)

            self.file_paths.clear()
            self.original_paths.clear()
            self.tree_items.clear()
            self.original_path_to_item_id.clear() # Clear the new dictionary
            self.file_watcher.watched_dirs.clear()

            if os.path.exists(self.temp_dir):
                shutil.rmtree(self.temp_dir)

            self.temp_dir = tempfile.mkdtemp()

            # Re-initialize components with the new temp_dir and cleared dictionaries
            self.file_processor = FileProcessor(
                self.temp_dir, self.ui.tree, self.tree_items,
                self.get_allowed_extensions, self.original_path_to_item_id
            )
            self.file_watcher = FileWatcher(self.event_handler, self.update_queue, self.original_paths, self.process_file)
            self.file_watcher.check_queue(self.master)

            print("Application reset successfully.")

        except Exception as e:
            messagebox.showerror("Reset Error", f"An error occurred while resetting: {e}")


    def on_closing(self):
        self.cleanup()
        self.master.destroy()

    def cleanup(self):
        print("Stopping file watcher...")
        if self.file_watcher.observer.is_alive():
            self.file_watcher.stop()
        print("File watcher stopped.")

        print(f"Cleaning up temporary directory: {self.temp_dir}")
        for attempt in range(3):
            try:
                if os.path.exists(self.temp_dir):
                    shutil.rmtree(self.temp_dir)
                print("Temporary directory successfully removed.")
                return
            except OSError as e:
                print(f"Cleanup attempt {attempt + 1} failed: {e}")
                time.sleep(0.5)

        messagebox.showwarning(
            "Cleanup Failed",
            f"Could not automatically delete the temporary folder:\n{self.temp_dir}\n\nYou may need to delete it manually."
        )
# file_dropbox.py

from tkinter import messagebox
import os
import shutil
import subprocess
import tempfile
import time
from collections import defaultdict
import queue
import struct
import tkinter as tk
import win32clipboard
from watchdog.observers import Observer
from file_watcher import ChangeHandler
from ui import FileDropboxUI
from file_processing import FileProcessor
from file_watching import FileWatcher
import config # Import the new config file
from config_manager import load_settings, save_settings # Import config functions

class FileDropbox:
    def __init__(self, master):
        self.master = master
        # Use settings from the config file
        self.master.title(config.APP_TITLE)
        self.master.geometry(config.APP_GEOMETRY)
        self.master.minsize(*config.APP_MIN_SIZE)

        self.temp_dir = tempfile.mkdtemp()
        self.file_paths = {}
        self.original_paths = {}
        self.tree_items = {}
        # New dictionary to map original file paths to their treeview item ID
        self.original_path_to_item_id = {}
        # Variable to hold the state of the 'process hidden' checkbox
        self.process_hidden_var = tk.BooleanVar(value=False)


        self.update_queue = queue.Queue()
        self.event_handler = ChangeHandler(self.update_queue)

        self.file_processor = None
        self.file_watcher = None
        self.ui = None

        self.setup_components()
        self.load_and_apply_settings() # Load saved settings
        self.update_status_bar() # Set initial status bar text

        self.master.protocol("WM_DELETE_WINDOW", self.on_closing)

    def setup_components(self):
        self.ui = FileDropboxUI(
            self.master,
            on_drop_callback=self.on_drop,
            show_in_folder_callback=self.show_in_folder,
            reset_all_callback=self.reset_all,
            process_hidden_var=self.process_hidden_var,
            copy_selected_callback=self.copy_selected_files_to_clipboard,
            on_selection_change_callback=self.update_status_bar, # Add new callback
            save_settings_callback=self.save_current_settings # Add save callback
        )
        # Pass the new dictionary and the hidden files setting callback to the file processor
        self.file_processor = FileProcessor(
            self.temp_dir, self.ui.tree, self.tree_items,
            self.get_allowed_extensions, self.original_path_to_item_id,
            self.get_process_hidden_setting, self.get_exclude_patterns
        )
        self.file_watcher = FileWatcher(self.event_handler, self.update_queue, self.original_paths, self.process_file)

        self.file_watcher.check_queue(self.master)

    def load_and_apply_settings(self):
        """Loads settings from file and applies them to the UI controls."""
        settings = load_settings()
        if not settings:
            # If no settings file, ensure UI matches hardcoded defaults
            self.ui.ext_entry.delete(0, tk.END)
            self.ui.ext_entry.insert(0, config.DEFAULT_EXTENSIONS)
            self.ui.exclude_entry.delete(0, tk.END)
            self.ui.exclude_entry.insert(0, config.DEFAULT_EXCLUDE_PATTERNS)
            self.process_hidden_var.set(False) # Default for hidden
            return

        # Apply extension settings, using default from config as a fallback
        extensions = settings.get('extensions', config.DEFAULT_EXTENSIONS)
        self.ui.ext_entry.delete(0, tk.END)
        self.ui.ext_entry.insert(0, extensions)
        
        # Apply exclude settings, using default from config as a fallback
        exclude_patterns = settings.get('exclude_patterns', config.DEFAULT_EXCLUDE_PATTERNS)
        self.ui.exclude_entry.delete(0, tk.END)
        self.ui.exclude_entry.insert(0, exclude_patterns)

        # Apply 'process hidden' setting, defaulting to False
        process_hidden = settings.get('process_hidden', False)
        if isinstance(process_hidden, bool):
            self.process_hidden_var.set(process_hidden)

    def save_current_settings(self):
        """Gathers current settings from UI and saves them to a file."""
        settings_to_save = {
            'extensions': self.ui.ext_entry.get(),
            'exclude_patterns': self.ui.exclude_entry.get(),
            'process_hidden': self.process_hidden_var.get()
        }
        save_settings(settings_to_save)

    # --- MODIFIED: Improved extension parsing ---
    def get_allowed_extensions(self):
        """Gets and parses the allowed extensions from the UI."""
        ext_string = self.ui.ext_entry.get()
        if not ext_string:
            messagebox.showinfo("Information", "Please enter at least one file extension to process (e.g., .py, .*, .).")
            return None
        
        parsed_extensions = []
        for ext in ext_string.split(','):
            ext = ext.strip()
            if not ext:
                continue
            # Special patterns that should not be changed
            if ext in ['*', '.*', '.']:
                parsed_extensions.append(ext)
            # Normal extensions that need a dot
            else:
                parsed_extensions.append(f".{ext.lstrip('.')}")
                
        return tuple(set(parsed_extensions)) # Use set to remove duplicates
    # --- END MODIFIED ---

    def get_exclude_patterns(self):
        """Gets and parses the exclusion patterns from the UI."""
        pattern_string = self.ui.exclude_entry.get()
        if not pattern_string:
            return []
        return [p.strip() for p in pattern_string.split(',') if p.strip()]

    def get_process_hidden_setting(self):
        """Returns the current state of the 'process hidden' checkbox."""
        return self.process_hidden_var.get()

    def on_drop(self, event):
        allowed_extensions = self.get_allowed_extensions()
        if not allowed_extensions:
            return

        paths = self.master.tk.splitlist(event.data)
        for path in paths:
            # process_path now returns a list of (original, converted, token_count) tuples
            processed_files = self.file_processor.process_path(path)
            # --- MODIFIED: Unpack new tuple format ---
            for original_path, converted_path, _ in processed_files:
                # Add to original_paths so the watcher knows to act on it
                self.original_paths[original_path] = converted_path
                self.file_watcher.watch_path(original_path)
            # --- END MODIFIED ---
        self.update_status_bar() # Update count after adding new files


    # --- MODIFIED: Use FileProcessor's method for checking ---
    def process_file(self, original_path):
        """
        Re-processes a single file based on a watcher event.
        It preserves the prefixed filename by looking up the existing converted path.
        """
        # Delegate the check to the file processor, which has the correct logic
        if not self.file_processor.is_file_allowed(original_path):
            return

        # This is an update, so the file should already be in original_paths.
        # We need the existing converted path to know the correct final filename (with prefix).
        if original_path not in self.original_paths:
            print(f"Warning: Watched file {original_path} not in known paths. Cannot re-process.")
            return

        existing_converted_path = self.original_paths[original_path]
        final_filename = os.path.basename(existing_converted_path)

        # Re-convert the file, overwriting the old temp file and getting new token count.
        converted_path, token_count = self.file_processor.convert_file_to_txt(original_path, final_filename)

        if converted_path:
            # Update the tree view. This will find the existing item and update it.
            self.file_processor.add_file_to_tree(converted_path, original_path, token_count)
    # --- END MODIFIED ---

    def copy_selected_files_to_clipboard(self):
        """Finds all 'checked' files in the tree and copies them to the system clipboard."""
        selected_file_paths = []
        
        def find_checked_items(parent_item=''):
            for item_id in self.ui.tree.get_children(parent_item):
                tags = self.ui.tree.item(item_id, 'tags')
                # Only add files that are explicitly checked
                if 'checked' in tags and 'file' in tags:
                     selected_file_paths.append(self.tree_items[item_id])
                # Recurse into children regardless of folder state
                if 'folder' in tags:
                    find_checked_items(item_id)

        find_checked_items()

        if not selected_file_paths:
            messagebox.showinfo("No Files Selected", "Please select one or more files using the checkboxes to copy them.")
            return

        try:
            # Prepare file list for CF_HDROP format
            abs_paths = [os.path.abspath(p).replace('/', '\\') for p in selected_file_paths]
            files_string = '\0'.join(abs_paths) + '\0\0'
            files_bytes = files_string.encode('utf-16le')

            # Create DROPFILES structure
            drop_files_size = 20  # Size of DROPFILES struct
            drop_files_header = struct.pack('iLLLL', drop_files_size, 0, 0, 0, 1) # pFiles, pt, fNC, fWide
            
            clipboard_data = drop_files_header + files_bytes

            win32clipboard.OpenClipboard(0)
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(win32clipboard.CF_HDROP, clipboard_data)
            win32clipboard.CloseClipboard()
            
            messagebox.showinfo("Success", f"{len(selected_file_paths)} file(s) have been copied to the clipboard.")

        except Exception as e:
            messagebox.showerror("Clipboard Error", f"Failed to copy files to clipboard: {e}")
            try:
                win32clipboard.CloseClipboard()
            except:
                pass

    def update_status_bar(self):
        """Counts the number of currently checked files and their total tokens, then updates the status bar."""
        if not hasattr(self.ui, 'tree'): # UI might not be fully initialized
            return

        selected_file_count = 0
        total_tokens = 0
        
        def find_checked_items(parent_item=''):
            nonlocal selected_file_count, total_tokens
            for item_id in self.ui.tree.get_children(parent_item):
                tags = self.ui.tree.item(item_id, 'tags')
                # Count files that are explicitly checked
                if 'checked' in tags and 'file' in tags:
                    selected_file_count += 1
                    try:
                        # --- MODIFIED: Get token count from the new column ---
                        values = self.ui.tree.item(item_id, 'values')
                        if values and len(values) > 1:
                            token_count_str = values[1] # 'tokens' is the second value
                            total_tokens += int(token_count_str)
                        # --- END MODIFIED ---
                    except (ValueError, IndexError):
                        pass # Ignore if token count is not a valid number
                # Recurse into folders to find nested checked files
                if 'folder' in tags:
                    find_checked_items(item_id)

        find_checked_items()
        
        # --- MODIFIED: Update status bar text to include token count ---
        status_text = f"{selected_file_count} file(s) selected  |  Total Tokens: {total_tokens:,}"
        if hasattr(self.ui, 'status_bar'):
             self.ui.status_bar.config(text=status_text)
        # --- END MODIFIED ---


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

    # --- MODIFIED: Reset re-loads settings from file ---
    def reset_all(self):
        """Clears all files and reloads settings from settings.json."""
        result = messagebox.askyesno("Reset All", "This will clear all files and reload your saved settings. Are you sure?")
        if not result:
            return

        try:
            # Stop the current file watcher
            if self.file_watcher and self.file_watcher.observer.is_alive():
                self.file_watcher.stop()

            # Clear all items from the treeview
            for item in self.ui.tree.get_children():
                self.ui.tree.delete(item)

            # Clear all internal tracking dictionaries
            self.file_paths.clear()
            self.original_paths.clear()
            self.tree_items.clear()
            self.original_path_to_item_id.clear()
            
            # Clean and recreate the temporary directory
            if os.path.exists(self.temp_dir):
                shutil.rmtree(self.temp_dir)
            self.temp_dir = tempfile.mkdtemp()

            # Re-initialize core components with the new temp_dir and cleared dicts
            self.file_processor = FileProcessor(
                self.temp_dir, self.ui.tree, self.tree_items,
                self.get_allowed_extensions, self.original_path_to_item_id,
                self.get_process_hidden_setting,
                self.get_exclude_patterns
            )
            # Re-initialize the watcher
            self.event_handler = ChangeHandler(self.update_queue) # Re-create handler
            self.file_watcher = FileWatcher(self.event_handler, self.update_queue, self.original_paths, self.process_file)
            self.file_watcher.check_queue(self.master)
            
            # --- THIS IS THE KEY CHANGE ---
            # Load settings from the file, which will update the UI text boxes
            self.load_and_apply_settings()
            
            # Update the status bar to show "0 selected"
            self.update_status_bar()

            print("Application reset and reloaded settings successfully.")

        except Exception as e:
            messagebox.showerror("Reset Error", f"An error occurred while resetting: {e}")
    # --- END MODIFIED ---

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
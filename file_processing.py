import os
import shutil
import time
from collections import defaultdict
from tkinter import messagebox

class FileProcessor:
    def __init__(self, temp_dir, tree, tree_items, get_allowed_extensions_callback, original_path_to_item_id):
        self.temp_dir = temp_dir
        self.tree = tree
        self.tree_items = tree_items
        self.get_allowed_extensions = get_allowed_extensions_callback
        # This dictionary maps an original file path to its treeview item ID
        self.original_path_to_item_id = original_path_to_item_id

    def process_path(self, path):
        try:
            normalized_path = os.path.normpath(path)
            if os.path.isdir(normalized_path):
                self.process_folder(normalized_path)
            elif os.path.isfile(normalized_path):
                # When a single file is dropped, its parent is the root ('')
                self.process_file(normalized_path, parent='')
        except Exception as e:
            messagebox.showerror("Error", f"An error occurred while processing '{os.path.basename(path)}': {e}")

    def process_folder(self, folder_path):
        """
        Processes a folder, preserving its directory structure in the Treeview.
        """
        allowed_extensions = self.get_allowed_extensions()
        if not allowed_extensions:
            return

        dir_to_item_map = {} # Maps a directory path to its treeview item ID

        # Create the root item for the dropped folder
        root_item_name = os.path.basename(folder_path)
        root_item = self.tree.insert('', 'end', text=root_item_name,
                                     values=('', time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(folder_path)))),
                                     tags=('folder',))
        dir_to_item_map[folder_path] = root_item

        # Walk through the directory tree
        for dirpath, dirnames, filenames in os.walk(folder_path):
            # Find the parent item for the current directory
            parent_item = dir_to_item_map.get(os.path.normpath(dirpath))

            # Create tree items for subdirectories
            for dirname in dirnames:
                full_path = os.path.normpath(os.path.join(dirpath, dirname))
                child_item = self.tree.insert(parent_item, 'end', text=dirname,
                                              values=('', time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(full_path)))),
                                              tags=('folder',))
                dir_to_item_map[full_path] = child_item

            # Process and add files within the current directory
            for filename in filenames:
                if filename.endswith(allowed_extensions):
                    original_path = os.path.normpath(os.path.join(dirpath, filename))
                    # Pass the correct parent item for the file
                    self.process_file(original_path, parent=parent_item)

        self.tree.item(root_item, open=True)

    def process_file(self, original_path, parent='', watch=True):
        """
        Processes a single file. The 'parent' argument determines where it's placed in the tree.
        This is called by process_folder (with a specific parent) or process_path (with root parent).
        """
        allowed_extensions = self.get_allowed_extensions()
        if not allowed_extensions:
            return # Should have been checked before, but as a safeguard

        converted_path = None
        if original_path.endswith(allowed_extensions):
            base_filename, _ = os.path.splitext(os.path.basename(original_path))
            converted_path = self.convert_file_to_txt(original_path, f"{base_filename}.txt", watch)
        else:
            converted_path = self.process_generic_file(original_path, watch)

        if converted_path:
            self.add_file_to_tree(converted_path, original_path, parent)

    def add_file_to_tree(self, converted_path, original_path, parent=''):
        """
        Adds or updates a file in the tree. If the file already exists (based on original_path),
        it updates it in place. Otherwise, it creates a new item under the specified parent.
        """
        filename = os.path.basename(converted_path)
        file_size = os.path.getsize(converted_path)
        size_str = self.format_file_size(file_size)
        mod_time = time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(converted_path)))

        # Check if the item already exists using our mapping
        existing_item_id = self.original_path_to_item_id.get(original_path)

        if existing_item_id and self.tree.exists(existing_item_id):
            # Item exists, update it
            self.tree.item(existing_item_id, values=(size_str, mod_time))
            self.tree_items[existing_item_id] = converted_path
        else:
            # Item is new, insert it under the correct parent
            item = self.tree.insert(parent, 'end', text=filename,
                                   values=(size_str, mod_time),
                                   tags=('file',))
            self.tree_items[item] = converted_path
            # Add the new item to our mapping
            self.original_path_to_item_id[original_path] = item

    def format_file_size(self, size_bytes):
        if size_bytes == 0:
            return "0 B"
        size_names = ["B", "KB", "MB", "GB"]
        i = 0
        while size_bytes >= 1024 and i < len(size_names) - 1:
            size_bytes /= 1024.0
            i += 1
        return f"{size_bytes:.1f} {size_names[i]}"

    def convert_file_to_txt(self, original_path, final_filename, watch=True):
        """Converts a given file to a .txt file, prepending its original path."""
        new_path = os.path.join(self.temp_dir, final_filename)
        try:
            with open(new_path, 'w', encoding='utf-8', errors='ignore') as outfile:
                outfile.write(f"Original Path: {original_path}\n{'='*80}\n")
                with open(original_path, 'r', encoding='utf-8', errors='ignore') as infile:
                    outfile.write(infile.read())
            return new_path
        except Exception as e:
            messagebox.showerror("Error", f"Could not convert '{os.path.basename(original_path)}':\n{e}")
            return None

    def process_generic_file(self, original_path, watch=True):
        try:
            file_basename = os.path.basename(original_path)
            new_path = os.path.join(self.temp_dir, file_basename)
            shutil.copy(original_path, new_path)
            return new_path
        except Exception as e:
            messagebox.showerror("Error", f"An error occurred: {e}")
            return None
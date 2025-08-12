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
        """
        Processes a dropped path (file or folder).
        Returns a list of (original_path, converted_path) tuples for all processed files.
        """
        try:
            normalized_path = os.path.normpath(path)
            processed_files = []
            if os.path.isdir(normalized_path):
                # Start the recursive processing for a folder
                root_item = self._recursive_process_folder(normalized_path, root_path=normalized_path, processed_files_list=processed_files)
                if root_item:
                    self.tree.item(root_item, open=True)
            elif os.path.isfile(normalized_path):
                # Process a single dropped file
                result = self.process_file(normalized_path, parent='')
                if result:
                    processed_files.append(result)

            return processed_files  # Always return the list
        except Exception as e:
            messagebox.showerror("Error", f"An error occurred while processing '{os.path.basename(path)}': {e}")
            return [] # Return empty list on error

    def _recursive_process_folder(self, current_path, root_path, processed_files_list):
        """
        Recursively processes a folder.
        - Only creates tree items for non-empty folders.
        - Prefixes filenames with their relative path.
        - Fills the `processed_files_list` with (original, converted) tuples.
        Returns the Treeview item ID of the created folder, or None if it was empty.
        """
        allowed_extensions = self.get_allowed_extensions()
        if not allowed_extensions:
            return None

        # --- 1. Find valid children ---
        child_files = []
        child_subdirs = []
        try:
            for entry in os.listdir(current_path):
                full_path = os.path.join(current_path, entry)
                if os.path.isdir(full_path):
                    child_subdirs.append(full_path)
                elif os.path.isfile(full_path) and full_path.endswith(allowed_extensions):
                    child_files.append(full_path)
        except OSError:
            return None # Can't read directory, treat as empty

        # --- 2. Recurse into subdirectories ---
        child_folder_items = []
        for subdir_path in child_subdirs:
            item_id = self._recursive_process_folder(subdir_path, root_path, processed_files_list)
            if item_id:
                child_folder_items.append(item_id)

        # --- 3. Check if this folder is empty ---
        if not child_files and not child_folder_items:
            return None # This folder is empty, do not create a tree item for it.

        # --- 4. This folder is NOT empty, so create its tree item ---
        this_folder_item = self.tree.insert('', 'end', text=os.path.basename(current_path),
                                            values=('', time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(current_path)))),
                                            tags=('folder',))

        # --- 5. Process this folder's files ---
        for file_path in child_files:
            # Requirement #2: Create prefixed filename
            relative_path = os.path.relpath(file_path, root_path)
            prefixed_name_base = os.path.splitext(relative_path.replace(os.sep, " - "))[0]
            final_filename = f"{prefixed_name_base}.txt"

            # Process the file and add its info to the list if successful
            result = self.process_file(file_path, parent=this_folder_item, final_filename=final_filename)
            if result:
                processed_files_list.append(result)

        # --- 6. Move the processed child folders under this new item ---
        for child_item_id in child_folder_items:
            self.tree.move(child_item_id, this_folder_item, 'end')

        return this_folder_item

    def process_file(self, original_path, parent='', final_filename=None):
        """
        Processes a single file.
        Returns a (original_path, converted_path) tuple on success, or None.
        'final_filename' is used to pass the prefixed name for folder processing.
        """
        allowed_extensions = self.get_allowed_extensions()
        if not allowed_extensions:
            return None

        converted_path = None
        if original_path.endswith(allowed_extensions):
            if not final_filename:
                # Create a default filename if one isn't provided (for single file drops)
                base_filename, _ = os.path.splitext(os.path.basename(original_path))
                final_filename = f"{base_filename}.txt"
            converted_path = self.convert_file_to_txt(original_path, final_filename)
        else:
            # This handles dropping non-matching file types (copies them as-is)
            converted_path = self.process_generic_file(original_path)

        if converted_path:
            self.add_file_to_tree(converted_path, original_path, parent)
            return (original_path, converted_path)
        return None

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

    def convert_file_to_txt(self, original_path, final_filename):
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

    def process_generic_file(self, original_path):
        try:
            file_basename = os.path.basename(original_path)
            new_path = os.path.join(self.temp_dir, file_basename)
            shutil.copy(original_path, new_path)
            return new_path
        except Exception as e:
            messagebox.showerror("Error", f"An error occurred: {e}")
            return None
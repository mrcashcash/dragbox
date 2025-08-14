# file_processing.py

import os
import shutil
import time
import stat
import fnmatch
from collections import defaultdict
from tkinter import messagebox
import config # Import the new config file
import tiktoken # Import tiktoken for token counting

class GitignoreHandler:
    """
    A simple handler to parse a .gitignore file and check if a path should be ignored.
    This does not support all advanced .gitignore features like negation, but handles
    basic file, directory, and wildcard patterns.
    """
    def __init__(self, root_path):
        self.patterns = []
        self.root = os.path.normpath(root_path)
        gitignore_path = os.path.join(self.root, '.gitignore')

        if os.path.exists(gitignore_path):
            self._load_patterns(gitignore_path)

    def _load_patterns(self, gitignore_path):
        """Loads patterns from a .gitignore file, ignoring comments and empty lines."""
        try:
            with open(gitignore_path, 'r', encoding='utf-8') as f:
                for line in f:
                    stripped_line = line.strip()
                    if stripped_line and not stripped_line.startswith('#'):
                        self.patterns.append(stripped_line)
        except Exception as e:
            print(f"Error reading .gitignore file at {gitignore_path}: {e}")

    def is_ignored(self, path):
        """
        Checks if a given path matches any of the stored .gitignore patterns.
        Returns True if the path should be ignored, False otherwise.
        """
        if not self.patterns:
            return False

        # Use a normalized relative path with forward slashes for consistent matching
        relative_path = os.path.relpath(os.path.normpath(path), self.root).replace('\\', '/')

        for pattern in self.patterns:
            # Handle directory patterns (e.g., 'build/', '/build/')
            if pattern.endswith('/'):
                dir_pattern = pattern.lstrip('/').rstrip('/')
                if relative_path == dir_pattern or relative_path.startswith(dir_pattern + '/'):
                    return True

            # Handle file/wildcard patterns using fnmatch
            # Check against the full relative path and the basename
            elif fnmatch.fnmatch(relative_path, pattern) or \
                 fnmatch.fnmatch(os.path.basename(relative_path), pattern):
                return True

        return False


class FileProcessor:
    def __init__(self, temp_dir, tree, tree_items, get_allowed_extensions_callback, original_path_to_item_id, get_process_hidden_callback, get_exclude_patterns_callback):
        self.temp_dir = temp_dir
        self.tree = tree
        self.tree_items = tree_items
        self.get_allowed_extensions = get_allowed_extensions_callback
        # This dictionary maps an original file path to its treeview item ID
        self.original_path_to_item_id = original_path_to_item_id
        # Callback to check if we should process hidden files
        self.get_process_hidden = get_process_hidden_callback
        self.get_exclude_patterns = get_exclude_patterns_callback
        # --- NEW: Initialize tokenizer ---
        try:
            self.tokenizer = tiktoken.get_encoding("cl100k_base")
        except Exception as e:
            messagebox.showerror("Tokenizer Error", f"Could not load tokenizer: {e}\nToken count will not be available.")
            self.tokenizer = None
        # --- END NEW ---

    # --- NEW: Method to check if file type is allowed ---
    def _is_file_type_allowed(self, file_path, allowed_extensions):
        """
        Checks if a file's extension is in the list of allowed extensions.
        Handles special cases for "no extension" ('.') and "all files" ('*' or '.*').
        """
        if not allowed_extensions:
            return False

        # Check for "all files" wildcard
        if '*' in allowed_extensions or '.*' in allowed_extensions:
            return True

        # Get the file's extension
        _, ext = os.path.splitext(file_path)

        # If the file has no extension, check if '.' is an allowed pattern
        if ext == '':
            return '.' in allowed_extensions

        # Standard check for files with an extension
        return ext in allowed_extensions

    # --- NEW: Public method for other modules to use ---
    def is_file_allowed(self, file_path):
        """Public method to check if a file is allowed based on current extension settings."""
        allowed_extensions = self.get_allowed_extensions()
        if allowed_extensions is None:
            return False
        return self._is_file_type_allowed(file_path, allowed_extensions)

    def _is_hidden(self, filepath):
        """
        Checks if a file or directory is hidden.
        - On all systems, checks if the name starts with a dot.
        - On Windows, also checks for the 'hidden' file attribute.
        """
        try:
            # Universal check for dot-prefixed files/folders
            if os.path.basename(filepath).startswith('.'):
                return True

            # Windows-specific check for the 'hidden' attribute
            if os.name == 'nt':
                attribute = os.stat(filepath).st_file_attributes
                return attribute & stat.FILE_ATTRIBUTE_HIDDEN
        except OSError:
            # If stat fails (e.g., permission error), treat as hidden to be safe
            return True
        return False

    def _is_excluded_by_ui(self, path, root_path):
        """
        Checks if a given path matches any of the user-defined exclusion patterns.
        This logic now correctly handles nested directories (e.g., 'cache/' or 'node_modules/').
        Returns True if the path should be ignored, False otherwise.
        """
        patterns = self.get_exclude_patterns()
        if not patterns:
            return False

        relative_path = os.path.relpath(os.path.normpath(path), root_path).replace('\\', '/')
        basename = os.path.basename(path)

        for pattern in patterns:
            # Handle directory patterns (e.g., 'build/', 'node_modules/')
            # This matches a directory with this name anywhere in the tree.
            if pattern.endswith('/'):
                dir_name_to_match = pattern.rstrip('/')
                
                # Split the relative path into its components (e.g., 'bootstrap/cache/file.php' -> ['bootstrap', 'cache', 'file.php'])
                path_parts = relative_path.split('/')
                
                # For files, we check the directory parts. For directories, we check all parts.
                path_segments_to_check = path_parts
                if os.path.isfile(path):
                    path_segments_to_check = path_parts[:-1]

                # If the directory name is one of the segments, it's a match.
                if dir_name_to_match in path_segments_to_check:
                    return True

            # Handle file/wildcard patterns using fnmatch
            # Checks the full relative path ('src/tests/test.py') and the basename ('test.py')
            elif fnmatch.fnmatch(relative_path, pattern) or fnmatch.fnmatch(basename, pattern):
                return True

        return False


    def process_path(self, path):
        """
        Processes a dropped path (file or folder).
        Returns a list of (original_path, converted_path, token_count) tuples for all processed files.
        """
        try:
            normalized_path = os.path.normpath(path)
            ignore_handler = None

            # Determine the root path for exclusion checks
            root_path_for_exclusion = os.path.dirname(normalized_path) if os.path.isfile(normalized_path) else normalized_path

            # Check if the dropped item itself is excluded by UI patterns
            if self._is_excluded_by_ui(normalized_path, root_path_for_exclusion):
                print(f"Skipping excluded item: {normalized_path}")
                return []

            # Skip processing if the top-level dropped item is hidden and not allowed
            if not self.get_process_hidden() and self._is_hidden(normalized_path):
                print(f"Skipping hidden item: {normalized_path}")
                return []

            processed_files = []
            if os.path.isdir(normalized_path):
                # For directories, create a gitignore handler for the root
                ignore_handler = GitignoreHandler(normalized_path)
                # If the root folder itself is ignored (e.g., '.git/'), skip it
                if ignore_handler.is_ignored(normalized_path):
                    print(f"Skipping ignored directory: {normalized_path}")
                    return []
                # Start the recursive processing for a folder
                root_item = self._recursive_process_folder(normalized_path, root_path=normalized_path, processed_files_list=processed_files, ignore_handler=ignore_handler)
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

    def _recursive_process_folder(self, current_path, root_path, processed_files_list, ignore_handler):
        """
        Recursively processes a folder.
        - Only creates tree items for non-empty folders.
        - Prefixes filenames with their relative path.
        - Fills the `processed_files_list` with (original, converted, token_count) tuples.
        - Skips paths based on the ignore_handler and hidden file settings.
        Returns the Treeview item ID of the created folder, or None if it was empty.
        """
        allowed_extensions = self.get_allowed_extensions()
        if not allowed_extensions:
            return None

        # --- 1. Find valid children ---
        child_files = []
        child_subdirs = []
        process_hidden = self.get_process_hidden()
        try:
            for entry in os.listdir(current_path):
                full_path = os.path.join(current_path, entry)

                # First, check if ignored by .gitignore
                if ignore_handler and ignore_handler.is_ignored(full_path):
                    continue

                # Second, check if excluded by UI patterns
                if self._is_excluded_by_ui(full_path, root_path):
                    continue

                # Third, skip hidden files/folders if the setting is off
                if not process_hidden and self._is_hidden(full_path):
                    continue

                if os.path.isdir(full_path):
                    child_subdirs.append(full_path)
                # --- MODIFIED: Use the new, more accurate check method ---
                elif os.path.isfile(full_path) and self._is_file_type_allowed(full_path, allowed_extensions):
                    child_files.append(full_path)
        except OSError:
            return None # Can't read directory, treat as empty

        # --- 2. Recurse into subdirectories ---
        child_folder_items = []
        for subdir_path in child_subdirs:
            # Pass the handler down through the recursion
            item_id = self._recursive_process_folder(subdir_path, root_path, processed_files_list, ignore_handler)
            if item_id:
                child_folder_items.append(item_id)

        # --- 3. Check if this folder is empty ---
        if not child_files and not child_folder_items:
            return None # This folder is empty, do not create a tree item for it.

        # --- 4. This folder is NOT empty, so create its tree item ---
        folder_display_text = f"{config.UNCHECKED_CHAR} {os.path.basename(current_path)}"
        # --- MODIFIED: Add empty placeholder for token count for folders ---
        this_folder_item = self.tree.insert('', 'end', text=folder_display_text,
                                            values=('', '', time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(current_path)))),
                                            tags=('folder',))
        # --- END MODIFIED ---


        # --- 5. Process this folder's files ---
        for file_path in child_files:
            relative_path = os.path.relpath(file_path, root_path)
            _, original_ext = os.path.splitext(file_path)
            prefixed_name_base = os.path.splitext(relative_path.replace(os.sep, " - "))[0]
            # Construct the new filename including the original extension
            final_filename = f"{prefixed_name_base}{original_ext}.txt"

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
        Returns a (original_path, converted_path, token_count) tuple on success, or None.
        'final_filename' is used to pass the prefixed name for folder processing.
        """
        allowed_extensions = self.get_allowed_extensions()
        if not allowed_extensions:
            return None

        converted_path = None
        token_count = 0
        # --- MODIFIED: Use the new, more accurate check method ---
        if self._is_file_type_allowed(original_path, allowed_extensions):
            if not final_filename:
                # Create a default filename if one isn't provided (for single file drops)
                base_filename, original_ext = os.path.splitext(os.path.basename(original_path))

                final_filename = f"{base_filename}{original_ext}.txt"
            # --- MODIFIED: Get path and token count from conversion ---
            converted_path, token_count = self.convert_file_to_txt(original_path, final_filename)
            # --- END MODIFIED ---
        else:
            # This handles dropping non-matching file types (copies them as-is)
            converted_path = self.process_generic_file(original_path)
            token_count = 0 # No token count for non-processed files

        if converted_path:
            # --- MODIFIED: Pass token count to the tree ---
            self.add_file_to_tree(converted_path, original_path, token_count, parent)
            return (original_path, converted_path, token_count)
            # --- END MODIFIED ---
        return None

    def add_file_to_tree(self, converted_path, original_path, token_count, parent=''):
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

        # --- MODIFIED: Include token_count in the values tuple ---
        display_values = (size_str, str(token_count), mod_time)

        if existing_item_id and self.tree.exists(existing_item_id):
            # Item exists, update it. We don't change the checkbox state on update.
            self.tree.item(existing_item_id, values=display_values)
            self.tree_items[existing_item_id] = converted_path
        else:
            # Item is new, insert it under the correct parent with a checkbox.
            display_text = f"{config.UNCHECKED_CHAR} {filename}"
            item = self.tree.insert(parent, 'end', text=display_text,
                                   values=display_values,
                                   tags=('file',))
            # --- END MODIFIED ---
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
        """
        Converts a given file to a .txt file, prepending its original path.
        Returns a tuple of (new_path, token_count).
        """
        new_path = os.path.join(self.temp_dir, final_filename)
        token_count = 0
        try:
            # First, read the original content to count tokens
            file_content = ""
            with open(original_path, 'r', encoding='utf-8', errors='ignore') as infile:
                file_content = infile.read()
            
            if self.tokenizer:
                token_count = len(self.tokenizer.encode(file_content))

            # Now, write the new file with the header and original content
            with open(new_path, 'w', encoding='utf-8', errors='ignore') as outfile:
                outfile.write(f"Original Path: {original_path}\n{'='*80}\n")
                outfile.write(file_content)
                
            return new_path, token_count
        except Exception as e:
            messagebox.showerror("Error", f"Could not convert '{os.path.basename(original_path)}':\n{e}")
            return None, 0

    def process_generic_file(self, original_path):
        try:
            file_basename = os.path.basename(original_path)
            new_path = os.path.join(self.temp_dir, file_basename)
            shutil.copy(original_path, new_path)
            return new_path
        except Exception as e:
            messagebox.showerror("Error", f"An error occurred: {e}")


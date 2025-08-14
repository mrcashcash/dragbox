import os
import shutil
import time
import stat
import fnmatch
from collections import defaultdict
from tkinter import messagebox
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import config
import tiktoken

class GitignoreHandler:
    def __init__(self, root_path):
        self.patterns = []
        self.root = os.path.normpath(root_path)
        gitignore_path = os.path.join(self.root, '.gitignore')

        if os.path.exists(gitignore_path):
            self._load_patterns(gitignore_path)

    def _load_patterns(self, gitignore_path):
        try:
            with open(gitignore_path, 'r', encoding='utf-8') as f:
                for line in f:
                    stripped_line = line.strip()
                    if stripped_line and not stripped_line.startswith('#'):
                        self.patterns.append(stripped_line)
        except Exception as e:
            print(f"Error reading .gitignore file at {gitignore_path}: {e}")

    def is_ignored(self, path):
        if not self.patterns:
            return False

        try:
            relative_path = Path(path).relative_to(Path(self.root)).as_posix()
            if relative_path == ".": # Don't ignore the root folder itself this way
                return False
        except ValueError:
            return False

        for pattern in self.patterns:
            # Handle directory patterns ending with '/'
            if pattern.endswith('/'):
                dir_pattern = pattern.lstrip('/').rstrip('/')
                if relative_path == dir_pattern or relative_path.startswith(dir_pattern + '/'):
                    return True
                continue

            # Handle patterns anchored to the root (e.g., '/vendor')
            if pattern.startswith('/'):
                match_pattern = pattern.lstrip('/')
                if fnmatch.fnmatch(relative_path, match_pattern) or fnmatch.fnmatch(relative_path, match_pattern + '/*'):
                    return True
            # Handle non-anchored patterns (e.g., '*.log', 'Thumbs.db')
            else:
                # Match against the full path (for patterns like '*/*.log')
                # or against the basename (for patterns like '*.log')
                if fnmatch.fnmatch(relative_path, pattern) or fnmatch.fnmatch(os.path.basename(relative_path), pattern):
                    return True
        return False


class FileProcessor:
    def __init__(self, temp_dir, tree, tree_items, get_allowed_extensions_callback, original_path_to_item_id, get_process_hidden_callback, get_exclude_patterns_callback):
        self.temp_dir = temp_dir
        self.tree = tree
        self.tree_items = tree_items
        self.get_allowed_extensions = get_allowed_extensions_callback
        self.original_path_to_item_id = original_path_to_item_id
        self.get_process_hidden = get_process_hidden_callback
        self.get_exclude_patterns = get_exclude_patterns_callback
        
        try:
            self.tokenizer = tiktoken.get_encoding("cl100k_base")
        except Exception as e:
            messagebox.showerror("Tokenizer Error", f"Could not load tokenizer: {e}\nToken count will not be available.")
            self.tokenizer = None

    def _is_file_type_allowed(self, file_path, allowed_extensions):
        if not allowed_extensions:
            return False
        if '*' in allowed_extensions or '.*' in allowed_extensions:
            return True
        
        _, ext = os.path.splitext(file_path)
        if ext == '':
            return '.' in allowed_extensions
        else:
            return ext in allowed_extensions

    def is_file_allowed(self, file_path):
        allowed_extensions = self.get_allowed_extensions()
        if allowed_extensions is None:
            return False
        return self._is_file_type_allowed(file_path, allowed_extensions)

    def _is_hidden(self, filepath):
        try:
            basename = os.path.basename(filepath)
            if basename.startswith('.'):
                return True
            if os.name == 'nt':
                attribute = os.stat(filepath).st_file_attributes
                return attribute & stat.FILE_ATTRIBUTE_HIDDEN
            return False
        except OSError:
            return True

    def _is_excluded_by_ui(self, path, root_path):
        patterns = self.get_exclude_patterns()
        if not patterns:
            return False

        try:
            relative_path = Path(path).relative_to(Path(root_path)).as_posix()
        except ValueError:
            return False

        basename = os.path.basename(path)

        for pattern in patterns:
            if pattern.endswith('/'):
                dir_name_to_match = pattern.rstrip('/')
                path_parts = relative_path.split('/')
                
                path_segments_to_check = path_parts
                if os.path.isfile(path):
                    path_segments_to_check = path_parts[:-1]

                if dir_name_to_match in path_segments_to_check:
                    return True

            elif fnmatch.fnmatch(relative_path, pattern) or fnmatch.fnmatch(basename, pattern):
                return True

        return False

    def _scan_directory_fast(self, directory_path, root_path, ignore_handlers, allowed_extensions):
            valid_files = []
            valid_subdirs = []
            process_hidden = self.get_process_hidden()

            try:
                with os.scandir(directory_path) as entries:
                    for entry in entries:
                        full_path = entry.path

                        is_ignored_by_any = False
                        for handler in ignore_handlers:
                            if handler.is_ignored(full_path):
                                is_ignored_by_any = True
                                break
                        
                        if is_ignored_by_any:
                            continue

                        if self._is_excluded_by_ui(full_path, root_path):
                            continue

                        if not process_hidden and self._is_hidden(full_path):
                            continue

                        if entry.is_dir():
                            valid_subdirs.append(full_path)
                        elif entry.is_file() and self._is_file_type_allowed(full_path, allowed_extensions):
                            valid_files.append(full_path)
            except OSError:
                pass

            return valid_files, valid_subdirs

    def _process_files_batch(self, file_paths, root_path, max_workers=4):
        results = []
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_path = {}
            for file_path in file_paths:
                relative_path = os.path.relpath(file_path, root_path)
                _, original_ext = os.path.splitext(file_path)
                prefixed_name_base = os.path.splitext(relative_path.replace(os.sep, " - "))[0]
                final_filename = f"{prefixed_name_base}{original_ext}.txt"
                
                future = executor.submit(self._process_single_file_content, file_path, final_filename)
                future_to_path[future] = (file_path, final_filename)

            for future in as_completed(future_to_path):
                file_path, final_filename = future_to_path[future]
                try:
                    result = future.result()
                    if result:
                        results.append((file_path, result[0], result[1]))
                except Exception as e:
                    print(f"Error processing {file_path}: {e}")

        return results

    def _process_single_file_content(self, original_path, final_filename):
        new_path = os.path.join(self.temp_dir, final_filename)
        token_count = 0
        
        try:
            with open(original_path, 'r', encoding='utf-8', errors='ignore') as infile:
                file_content = infile.read()
            
            if self.tokenizer:
                token_count = len(self.tokenizer.encode(file_content))

            with open(new_path, 'w', encoding='utf-8', errors='ignore') as outfile:
                outfile.write(f"Original Path: {original_path}\n{'='*80}\n")
                outfile.write(file_content)
                
            return new_path, token_count
            
        except Exception as e:
            print(f"Error converting {original_path}: {e}")
            return None, 0

    def process_path(self, path):
        try:
            normalized_path = os.path.normpath(path)
            root_path_for_exclusion = os.path.dirname(normalized_path) if os.path.isfile(normalized_path) else normalized_path

            if self._is_excluded_by_ui(normalized_path, root_path_for_exclusion):
                print(f"Skipping excluded item: {normalized_path}")
                return []

            if not self.get_process_hidden() and self._is_hidden(normalized_path):
                print(f"Skipping hidden item: {normalized_path}")
                return []

            processed_files = []
            if os.path.isdir(normalized_path):
                # Start with the handler for the root directory
                initial_handler = GitignoreHandler(normalized_path)
                initial_handlers = [initial_handler] if initial_handler.patterns else []
                
                # Check if the root directory itself is ignored by its own .gitignore (e.g., pattern '*')
                if initial_handler.is_ignored(normalized_path):
                     print(f"Skipping ignored directory: {normalized_path}")
                     return []

                root_item = self._recursive_process_folder_optimized(
                    normalized_path, 
                    root_path=normalized_path, 
                    processed_files_list=processed_files, 
                    ignore_handlers=initial_handlers
                )
                if root_item:
                    self.tree.item(root_item, open=True)
            elif os.path.isfile(normalized_path):
                result = self.process_file(normalized_path, parent='')
                if result:
                    processed_files.append(result)

            return processed_files
        except Exception as e:
            messagebox.showerror("Error", f"An error occurred while processing '{os.path.basename(path)}': {e}")
            return []


    def _recursive_process_folder_optimized(self, current_path, root_path, processed_files_list, ignore_handlers):
        allowed_extensions = self.get_allowed_extensions()
        if not allowed_extensions:
            return None

        # Pass the current list of ignore handlers to the scanner
        child_files, child_subdirs = self._scan_directory_fast(
            current_path, root_path, ignore_handlers, allowed_extensions
        )

        child_folder_items = []
        for subdir_path in child_subdirs:
            # Create a new list of handlers for the recursive call
            next_level_handlers = list(ignore_handlers)
            
            # Check for a new .gitignore in the subdirectory and add its handler if it exists
            sub_ignore_handler = GitignoreHandler(subdir_path)
            if sub_ignore_handler.patterns:
                next_level_handlers.append(sub_ignore_handler)

            item_id = self._recursive_process_folder_optimized(
                subdir_path, root_path, processed_files_list, next_level_handlers
            )
            if item_id:
                child_folder_items.append(item_id)

        if not child_files and not child_folder_items:
            return None

        folder_display_text = f"{config.UNCHECKED_CHAR} {os.path.basename(current_path)}"
        this_folder_item = self.tree.insert('', 'end', text=folder_display_text,
                                            values=('', '', time.strftime('%Y-%m-%d %H:%M', 
                                                   time.localtime(os.path.getmtime(current_path)))),
                                            tags=('folder',))

        if child_files:
            batch_results = self._process_files_batch(child_files, root_path)
            
            for original_path, converted_path, token_count in batch_results:
                if converted_path:
                    self.add_file_to_tree(converted_path, original_path, token_count, this_folder_item)
                    processed_files_list.append((original_path, converted_path, token_count))

        for child_item_id in child_folder_items:
            self.tree.move(child_item_id, this_folder_item, 'end')

        return this_folder_item

    def process_file(self, original_path, parent='', final_filename=None):
        allowed_extensions = self.get_allowed_extensions()
        if not allowed_extensions:
            return None

        converted_path = None
        token_count = 0

        if self._is_file_type_allowed(original_path, allowed_extensions):
            if not final_filename:
                base_filename, original_ext = os.path.splitext(os.path.basename(original_path))
                final_filename = f"{base_filename}{original_ext}.txt"
            
            converted_path, token_count = self.convert_file_to_txt(original_path, final_filename)
        else:
            converted_path = self.process_generic_file(original_path)
            token_count = 0

        if converted_path:
            self.add_file_to_tree(converted_path, original_path, token_count, parent)
            return (original_path, converted_path, token_count)
        return None

    def add_file_to_tree(self, converted_path, original_path, token_count, parent=''):
        filename = os.path.basename(converted_path)
        file_size = os.path.getsize(converted_path)
        size_str = self.format_file_size(file_size)
        mod_time = time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(converted_path)))

        existing_item_id = self.original_path_to_item_id.get(original_path)
        display_values = (size_str, str(token_count), mod_time)

        if existing_item_id and self.tree.exists(existing_item_id):
            self.tree.item(existing_item_id, values=display_values)
            self.tree_items[existing_item_id] = converted_path
        else:
            display_text = f"{config.UNCHECKED_CHAR} {filename}"
            item = self.tree.insert(parent, 'end', text=display_text,
                                   values=display_values,
                                   tags=('file',))
            self.tree_items[item] = converted_path
            self.original_path_to_item_id[original_path] = item

    def format_file_size(self, size_bytes):
        if size_bytes == 0:
            return "0 B"
        
        size_names = ["B", "KB", "MB", "GB"]
        i = 0
        size = float(size_bytes)
        
        while size >= 1024 and i < len(size_names) - 1:
            size /= 1024.0
            i += 1
            
        return f"{size:.1f} {size_names[i]}"

    def convert_file_to_txt(self, original_path, final_filename):
        new_path = os.path.join(self.temp_dir, final_filename)
        token_count = 0
        
        try:
            with open(original_path, 'r', encoding='utf-8', errors='ignore') as infile:
                file_content = infile.read()
            
            if self.tokenizer:
                token_count = len(self.tokenizer.encode(file_content))

            with open(new_path, 'w', encoding='utf-8', errors='ignore') as outfile:
                outfile.write(f"Original Path: {original_path}\n{'='*80}\n")
                outfile.write(file_content)
                
            return new_path, token_count
        except Exception as e:
            print(f"Could not convert '{os.path.basename(original_path)}': {e}")
            return None, 0

    def process_generic_file(self, original_path):
        try:
            file_basename = os.path.basename(original_path)
            new_path = os.path.join(self.temp_dir, file_basename)
            shutil.copy(original_path, new_path)
            return new_path
        except Exception as e:
            print(f"Error copying file: {e}")
            return None
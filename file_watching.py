# --- START OF FILE file_watching.py (Updated) ---

import os
import queue
import time
from watchdog.observers import Observer

# Define a debounce interval in seconds. You can adjust this value.
DEBOUNCE_SECONDS = 0.5 # <-- ADD THIS

class FileWatcher:
    def __init__(self, event_handler, update_queue, original_paths, process_file_callback):
        self.event_handler = event_handler
        self.update_queue = update_queue
        self.original_paths = original_paths
        self.process_file_callback = process_file_callback
        self.observer = Observer()
        self.watched_dirs = set()
        self.last_processed_time = {} # <-- ADD THIS DICTIONARY
        self.observer.start()

    def watch_path(self, original_path):
        dir_to_watch = os.path.dirname(original_path)
        if dir_to_watch not in self.watched_dirs:
            try:
                self.observer.schedule(self.event_handler, dir_to_watch, recursive=False)
                self.watched_dirs.add(dir_to_watch)
                print(f"Now watching for changes in: {dir_to_watch}")
            except Exception as e:
                print(f"Error starting watch on {dir_to_watch}: {e}")

    # The check_queue method is updated below
    def check_queue(self, master, interval=250):
        try:
            while not self.update_queue.empty():
                original_path = self.update_queue.get_nowait()

                # --- DEBOUNCE LOGIC STARTS HERE ---
                current_time = time.time()
                last_time = self.last_processed_time.get(original_path, 0)

                if (current_time - last_time) < DEBOUNCE_SECONDS:
                    continue # Skip this event, it's too soon.

                self.last_processed_time[original_path] = current_time
                # --- DEBOUNCE LOGIC ENDS HERE ---

                if original_path in self.original_paths:
                    print(f"Change detected in: {os.path.basename(original_path)}. Re-converting...")
                    # This line was fixed in the previous step
                    self.process_file_callback(original_path)
        except queue.Empty:
            pass
        finally:
            master.after(interval, lambda: self.check_queue(master, interval))


    def stop(self):
        if self.observer.is_alive():
            self.observer.stop()
            self.observer.join()
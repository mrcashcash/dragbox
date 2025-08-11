import queue
from watchdog.events import FileSystemEventHandler

class ChangeHandler(FileSystemEventHandler):
    """A handler for file system events that puts modified file paths into a queue."""
    def __init__(self, update_queue: queue.Queue):
        super().__init__()
        self.queue = update_queue

    def on_modified(self, event):
        """Called when a file or directory is modified."""
        if not event.is_directory:
            self.queue.put(event.src_path)

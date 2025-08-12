# config.py

# --- Application Settings ---
APP_TITLE = "Live File/Folder to TXT Converter"
APP_GEOMETRY = "600x620"
APP_MIN_SIZE = (500, 520)

# --- File Processing ---
# Default extensions to process, comma-separated
DEFAULT_EXTENSIONS = ".ts, .json, .txt"
# Default patterns to exclude, comma-separated
DEFAULT_EXCLUDE_PATTERNS = ".git/, .vscode/, *.bak, temp*, *.spec.ts"

# --- File Watching ---
# Time in seconds to wait for more file system events before processing a change
DEBOUNCE_SECONDS = 0.5

# --- UI Settings ---
# Characters used to represent checkbox states in the treeview
CHECKED_CHAR = '☑'
UNCHECKED_CHAR = '☐'
TRISTATE_CHAR = '▣'
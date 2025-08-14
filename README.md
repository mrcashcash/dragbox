# Dragbox — Live File/Folder to TXT Converter

Dragbox is a small Windows-focused GUI tool that lets you drag-and-drop files and folders to produce TXT copies with an "Original Path" header. It supports:

- Recursive folder processing (preserves relative paths as filename prefixes)
- Filtering by file extension and exclusion patterns
- Optional processing of hidden files/folders
- Live re-processing of watched files when they are modified
- Copy selected files to the Windows clipboard (CF_HDROP) so they can be pasted into Explorer

This repository contains the Python source for the app. The UI uses tkinter + tkinterdnd2 (drag & drop). Filesystem watching uses watchdog. Token counting uses tiktoken (optional; the app still runs if tokenizer fails).

Requirements

- Windows 10 / 11 (some features are Windows-only — e.g., "Show in Folder" and clipboard CF_HDROP)
- Python 3.8+ (3.8, 3.9, 3.10, 3.11 are commonly supported)
- Git (optional, to clone this repo)

Dependencies (also available in requirements.txt)

- tkinterdnd2
- watchdog
- tiktoken
- pywin32

Installation (recommended)

1. Clone the repository (or download the source).
2. Create and activate a virtual environment:
   - Windows (cmd.exe):
     python -m venv venv
     venv\Scripts\activate
   - PowerShell:
     python -m venv venv
     .\venv\Scripts\Activate.ps1
3. Install dependencies:
   pip install -r requirements.txt

Running the application

- From an activated virtual environment:
  python main.py
- Or double-click `app.bat` (may require Python on PATH).

Usage

1. Drop files or folders onto the main window or onto the tree view.
2. Use "Process files with these extensions" to control which file types will be converted (comma-separated). Examples:
   - `.py, .txt` (explicit extensions)
   - `*` or `.*` (process all files)
   - `.` (process files that have no extension)
3. Use "Exclude items matching these patterns" for ignoring files/folders (comma-separated). Examples:
   - `*.log, temp/`
   - `.git/, node_modules/`
4. Toggle "Process hidden files and folders" to include or exclude dotfiles / Windows hidden files.
5. Select files via the checkboxes. "Copy Selected Files" will put the selected converted files onto the Windows clipboard (so they can be pasted into an Explorer window).
6. "Show in Folder" opens Explorer and selects the converted file (Windows only).
7. "Save Settings" persists your extension/exclude/hidden settings to the project's `settings.json`.
8. "Reset All" clears the UI and reloads saved settings.

Files of interest

- main.py — application entrypoint
- file_dropbox.py — main app class (wiring UI, watcher, processor)
- ui.py — tkinter UI and hierarchical checkbox logic
- file_processing.py — core file/folder traversal, conversion to TXT, token counting
- file_watcher.py, file_watching.py — file watching integration
- config.py — default values and UI characters
- config_manager.py — settings persistence (saves to/loads from `settings.json`)
- settings.json — runtime settings file (created/updated by the app)
- requirements.txt — list of Python packages to install

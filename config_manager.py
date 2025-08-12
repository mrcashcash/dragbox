import json
import os
from tkinter import messagebox

SETTINGS_FILE = "settings.json"

def load_settings():
    """
    Loads settings from settings.json.
    Returns a dictionary with settings, or an empty dict if file not found/invalid.
    """
    if not os.path.exists(SETTINGS_FILE):
        return {}
    try:
        with open(SETTINGS_FILE, 'r', encoding='utf-8') as f:
            # Return an empty dictionary if the file is empty
            content = f.read()
            if not content:
                return {}
            return json.loads(content)
    except (json.JSONDecodeError, IOError) as e:
        messagebox.showwarning("Settings Error", f"Could not load '{SETTINGS_FILE}':\n{e}\n\nDefault settings will be used.")
        return {}

def save_settings(settings_data_to_update):
    """
    Updates the settings.json file with the provided dictionary.
    Existing keys are updated, new keys are added, and others are left untouched.
    """
    # First, load the complete current settings
    current_settings = load_settings()

    # Update the loaded settings with the new data
    current_settings.update(settings_data_to_update)

    # Save the modified (full) configuration
    try:
        with open(SETTINGS_FILE, 'w', encoding='utf-8') as f:
            json.dump(current_settings, f, indent=4)
        messagebox.showinfo("Success", f"Configuration updated in {SETTINGS_FILE}")
    except IOError as e:
        messagebox.showerror("Save Error", f"Could not save settings to '{SETTINGS_FILE}':\n{e}")
import tkinter as tk
from tkinter import messagebox, ttk
from tkinterdnd2 import DND_FILES
import config # Import the new config file

class FileDropboxUI:
    def __init__(self, master, on_drop_callback, show_in_folder_callback, reset_all_callback, process_hidden_var, copy_selected_callback, on_selection_change_callback, save_settings_callback):
        self.master = master
        self.on_drop_callback = on_drop_callback
        self.show_in_folder_callback = show_in_folder_callback
        self.reset_all_callback = reset_all_callback
        self.process_hidden_var = process_hidden_var
        self.copy_selected_callback = copy_selected_callback
        self.on_selection_change_callback = on_selection_change_callback
        self.save_settings_callback = save_settings_callback

        self.setup_ui()

    def setup_ui(self):
        # --- Frame for Extension Input ---
        ext_frame = tk.Frame(self.master)
        ext_frame.pack(fill=tk.X, padx=10, pady=(10, 5))

        ext_label = tk.Label(ext_frame, text="Process files with these extensions (e.g., .py, .js, .txt):")
        ext_label.pack(side=tk.LEFT, padx=(0, 5))

        self.ext_entry = tk.Entry(ext_frame)
        self.ext_entry.insert(0, config.DEFAULT_EXTENSIONS) # Use config value
        self.ext_entry.pack(side=tk.LEFT, expand=True, fill=tk.X)

        # --- Frame for Exclude Input ---
        exclude_frame = tk.Frame(self.master)
        exclude_frame.pack(fill=tk.X, padx=10, pady=5)

        exclude_label = tk.Label(exclude_frame, text="Exclude items matching these patterns (e.g., *.log, temp/):")
        exclude_label.pack(side=tk.LEFT, padx=(0, 5))

        self.exclude_entry = tk.Entry(exclude_frame)
        self.exclude_entry.insert(0, config.DEFAULT_EXCLUDE_PATTERNS) # Use config value
        self.exclude_entry.pack(side=tk.LEFT, expand=True, fill=tk.X)


        # --- Frame for options ---
        options_frame = tk.Frame(self.master)
        options_frame.pack(fill=tk.X, padx=10, pady=5)

        self.hidden_files_check = tk.Checkbutton(
            options_frame,
            text="Process hidden files and folders",
            variable=self.process_hidden_var
        )
        self.hidden_files_check.pack(side=tk.LEFT)


        # --- Treeview for Files ---
        tree_frame = tk.Frame(self.master)
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # --- MODIFIED: Add 'tokens' column ---
        self.tree = ttk.Treeview(tree_frame, columns=('size', 'tokens', 'modified'), show='tree headings')
        self.tree.heading('#0', text='File/Folder', anchor='w')
        self.tree.heading('size', text='Size')
        self.tree.heading('tokens', text='Tokens') # New column heading
        self.tree.heading('modified', text='Modified')
        self.tree.column('#0', width=300, minwidth=200)
        self.tree.column('size', width=80, minwidth=60)
        self.tree.column('tokens', width=80, minwidth=60, anchor='center') # New column properties
        self.tree.column('modified', width=150, minwidth=100)
        # --- END MODIFIED ---

        v_scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=v_scrollbar.set)
        h_scrollbar = ttk.Scrollbar(tree_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(xscrollcommand=h_scrollbar.set)

        self.tree.grid(row=0, column=0, sticky="nsew")
        v_scrollbar.grid(row=0, column=1, sticky="ns")
        h_scrollbar.grid(row=1, column=0, sticky="ew")

        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)

        # Enable dropping files ONTO the tree
        self.tree.drop_target_register(DND_FILES)
        self.tree.dnd_bind('<<Drop>>', self._on_drop)

        self.tree.tag_configure('checked', foreground='blue')
        self.tree.tag_configure('tristate', foreground='gray') # For indeterminate state
        self.tree.bind('<ButtonPress-1>', self._on_click)


        # --- Buttons and Instructions ---
        button_frame = tk.Frame(self.master)
        button_frame.pack(fill=tk.X, padx=10, pady=(0, 5))

        self.show_button = tk.Button(button_frame, text="Show in Folder", command=self.show_in_folder_callback)
        self.show_button.pack(side=tk.LEFT, padx=(0, 5))
        
        self.copy_button = tk.Button(button_frame, text="Copy Selected Files", command=self.copy_selected_callback)
        self.copy_button.pack(side=tk.LEFT, padx=5)

        self.save_button = tk.Button(button_frame, text="Save Settings", command=self.save_settings_callback)
        self.save_button.pack(side=tk.LEFT, padx=5)

        self.reset_button = tk.Button(button_frame, text="Reset All", command=self.reset_all_callback, bg="#ff6b6b", fg="white")
        self.reset_button.pack(side=tk.LEFT, padx=5)

        instructions = tk.Label(self.master, text="Click a checkbox to select or drop files/folders onto the list.",
                               fg="gray", font=("Arial", 9))
        instructions.pack(pady=(0, 10))
        
        # --- Status Bar ---
        self.status_bar = tk.Label(self.master, text="0 file(s) selected", bd=1, relief=tk.SUNKEN, anchor=tk.W, padx=5)
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)

    def _on_click(self, event):
        """ Handles toggling checkboxes only when the text area is clicked, not the expander. """
        item_id = self.tree.identify_row(event.y)
        if not item_id:
            return

        # The 'indicator' is the [+] or [-] box. Clicks here should ONLY expand/collapse.
        # The default binding handles that, so we just ignore the click in our handler.
        element = self.tree.identify_element(event.x, event.y)
        if 'indicator' in element:
            return

        # We also check the region to be sure. We only care about clicks in the 'tree' area
        # (where text and icons are), not on headings or separators.
        region = self.tree.identify_region(event.x, event.y)
        if region == 'tree':
            self.toggle_check(item_id)

    def _on_drop(self, event):
        if self.on_drop_callback:
            self.on_drop_callback(event)

    # --- START: HIERARCHICAL CHECKBOX LOGIC ---

    def get_item_state(self, item_id):
        """Returns the state of an item ('checked', 'tristate', 'unchecked')."""
        tags = self.tree.item(item_id, 'tags')
        if 'checked' in tags:
            return 'checked'
        if 'tristate' in tags:
            return 'tristate'
        return 'unchecked'

    def set_item_state(self, item_id, state):
        """Sets the visual state of a single item without recursion."""
        current_text = self.tree.item(item_id, 'text')
        # Strip any existing checkbox character before adding the new one
        base_text = current_text.lstrip(f"{config.CHECKED_CHAR} {config.UNCHECKED_CHAR} {config.TRISTATE_CHAR} ")

        tags = [tag for tag in self.tree.item(item_id, 'tags') if tag not in ('checked', 'tristate')]
        
        if state == 'checked':
            new_text = f"{config.CHECKED_CHAR} {base_text}"
            tags.append('checked')
        elif state == 'tristate':
            new_text = f"{config.TRISTATE_CHAR} {base_text}"
            tags.append('tristate')
        else: # unchecked
            new_text = f"{config.UNCHECKED_CHAR} {base_text}"
            
        self.tree.item(item_id, text=new_text, tags=tuple(tags))

    def toggle_check(self, item_id):
        """Toggles the state of an item, then propagates changes up and down the tree."""
        current_state = self.get_item_state(item_id)
        # If item is checked or tristate, the new state becomes unchecked. Otherwise, it becomes checked.
        new_state = 'unchecked' if current_state in ('checked', 'tristate') else 'checked'

        # Propagate the new state to the item itself and all its children
        self._propagate_state_down(item_id, new_state)

        # Update the state of all parent items recursively
        parent_id = self.tree.parent(item_id)
        if parent_id:
            self._update_parent_state(parent_id)

        # After all state changes are done, trigger the callback to update the status bar
        if self.on_selection_change_callback:
            self.on_selection_change_callback()
            
    def _propagate_state_down(self, item_id, state):
        """Recursively applies a state ('checked' or 'unchecked') to an item and all its descendants."""
        self.set_item_state(item_id, state)
        for child_id in self.tree.get_children(item_id):
            self._propagate_state_down(child_id, state)

    def _update_parent_state(self, parent_id):
        """
        Updates a parent's state based on the state of its immediate children.
        Recursively calls itself to update the entire hierarchy upwards.
        """
        children = self.tree.get_children(parent_id)
        if not children:
            return # No children, nothing to do

        num_checked = 0
        num_tristate = 0
        for child_id in children:
            state = self.get_item_state(child_id)
            if state == 'checked':
                num_checked += 1
            elif state == 'tristate':
                num_tristate += 1
        
        new_state = ''
        if num_tristate > 0 or (num_checked > 0 and num_checked < len(children)):
            new_state = 'tristate'
        elif num_checked == len(children):
            new_state = 'checked'
        else: # All are unchecked
            new_state = 'unchecked'
            
        # Only update if the state has changed to avoid redundant updates
        if self.get_item_state(parent_id) != new_state:
            self.set_item_state(parent_id, new_state)

            # Now, recurse up to the next parent
            grandparent_id = self.tree.parent(parent_id)
            if grandparent_id:
                self._update_parent_state(grandparent_id)

    # --- END: HIERARCHICAL CHECKBOX LOGIC ---
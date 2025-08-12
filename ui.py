import tkinter as tk
from tkinter import messagebox, ttk
from tkinterdnd2 import DND_FILES

class FileDropboxUI:
    def __init__(self, master, on_drop_callback, on_click_callback, on_drag_motion_callback, on_release_callback, show_in_folder_callback, reset_all_callback):
        self.master = master
        self.on_drop_callback = on_drop_callback
        self.on_click_callback = on_click_callback
        self.on_drag_motion_callback = on_drag_motion_callback
        self.on_release_callback = on_release_callback
        self.show_in_folder_callback = show_in_folder_callback
        self.reset_all_callback = reset_all_callback

        self.setup_ui()

    def setup_ui(self):
        # --- Frame for Extension Input ---
        ext_frame = tk.Frame(self.master)
        ext_frame.pack(fill=tk.X, padx=10, pady=(10, 5))

        ext_label = tk.Label(ext_frame, text="Process files with these extensions (e.g., .py, .js, .txt):")
        ext_label.pack(side=tk.LEFT, padx=(0, 5))

        self.ext_entry = tk.Entry(ext_frame)
        self.ext_entry.insert(0, ".tf, .json") # Default value
        self.ext_entry.pack(side=tk.LEFT, expand=True, fill=tk.X)


        # --- Treeview for Files ---
        tree_frame = tk.Frame(self.master)
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        self.tree = ttk.Treeview(tree_frame, columns=('size', 'modified'), show='tree headings')
        self.tree.heading('#0', text='File/Folder', anchor='w')
        self.tree.heading('size', text='Size')
        self.tree.heading('modified', text='Modified')
        self.tree.column('#0', width=300, minwidth=200)
        self.tree.column('size', width=80, minwidth=60)
        self.tree.column('modified', width=150, minwidth=100)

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

        # Enable dragging files FROM the tree
        self.tree.bind('<ButtonPress-1>', self._on_click)
        self.tree.bind('<B1-Motion>', self._on_drag_motion)
        self.tree.bind('<ButtonRelease-1>', self._on_release)

        # --- Buttons and Instructions ---
        button_frame = tk.Frame(self.master)
        button_frame.pack(fill=tk.X, padx=10, pady=(0, 5))

        self.show_button = tk.Button(button_frame, text="Show in Folder", command=self.show_in_folder_callback)
        self.show_button.pack(side=tk.LEFT, padx=(0, 5))

        self.reset_button = tk.Button(button_frame, text="Reset All", command=self.reset_all_callback, bg="#ff6b6b", fg="white")
        self.reset_button.pack(side=tk.LEFT, padx=5)

        instructions = tk.Label(self.master, text="Drag and drop files/folders onto the list above, or drag files from the list to other applications.",
                               fg="gray", font=("Arial", 9))
        instructions.pack(pady=(0, 10))


    def _on_drop(self, event):
        if self.on_drop_callback:
            self.on_drop_callback(event)

    def _on_click(self, event):
        if self.on_click_callback:
            self.on_click_callback(event)

    def _on_drag_motion(self, event):
        if self.on_drag_motion_callback:
            self.on_drag_motion_callback(event)

    def _on_release(self, event):
        if self.on_release_callback:
            self.on_release_callback(event)
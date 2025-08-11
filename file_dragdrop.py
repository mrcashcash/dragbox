import os
import tkinter as tk
import win32clipboard
import win32gui
import win32con
import win32api
from tkinter import messagebox
import pyautogui

class DragDropHandler:
    def __init__(self, tree, tree_items, master):
        self.tree = tree
        self.tree_items = tree_items
        self.master = master
        self.selected_item = None
        self.start_x = None
        self.start_y = None
        self.is_dragging = False
        self.drag_window = None
        
        # Bind events
        self.tree.bind('<ButtonPress-1>', self.on_click)
        self.tree.bind('<B1-Motion>', self.on_drag_motion)
        self.tree.bind('<ButtonRelease-1>', self.on_release)
        
    def on_click(self, event):
        item = self.tree.identify_row(event.y)
        if item and item in self.tree_items:
            self.selected_item = item
            self.tree.selection_set(item)
            self.start_x = event.x_root
            self.start_y = event.y_root
        else:
            self.selected_item = None
            
    def on_drag_motion(self, event):
        if (self.selected_item and self.start_x is not None and 
            not self.is_dragging and
            (abs(event.x_root - self.start_x) > 5 or abs(event.y_root - self.start_y) > 5)):
            
            file_path = self.tree_items[self.selected_item]
            if os.path.isfile(file_path):
                self.start_drag_operation(file_path, event)
                
    def on_release(self, event):
        if self.is_dragging:
            self.end_drag_operation(event)
        self.selected_item = None
        self.is_dragging = False
        
    def start_drag_operation(self, file_path, event):
        """Start the drag operation with visual feedback"""
        try:
            self.is_dragging = True
            abs_path = os.path.abspath(file_path).replace('/', '\\')
            print(f"Starting drag operation for: {abs_path}")
            
            # Prepare clipboard data
            self.prepare_clipboard_data(abs_path)
            
            # Create drag cursor/window
            self.create_drag_cursor(abs_path)
            
            # Change cursor
            self.tree.configure(cursor="hand2")
            
            # Start tracking mouse movement
            self.track_mouse_movement()
            
        except Exception as e:
            print(f"Failed to start drag operation: {e}")
            self.is_dragging = False
            
    def prepare_clipboard_data(self, file_path):
        """Prepare file data in clipboard"""
        try:
            # Prepare HDROP format
            file_list = file_path + '\0\0'
            file_list_bytes = file_list.encode('utf-16le')
            
            # DROPFILES structure
            drop_files_size = 20  # Size of DROPFILES structure
            drop_files_header = (
                drop_files_size,  # pFiles offset
                0,               # pt.x
                0,               # pt.y  
                0,               # fNC
                1                # fWide (Unicode)
            )
            
            header_bytes = b''.join(x.to_bytes(4, 'little') for x in drop_files_header)
            clipboard_data = header_bytes + file_list_bytes
            
            win32clipboard.OpenClipboard(0)
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(win32clipboard.CF_HDROP, clipboard_data)
            win32clipboard.CloseClipboard()
            
        except Exception as e:
            print(f"Failed to prepare clipboard: {e}")
            try:
                win32clipboard.CloseClipboard()
            except:
                pass
                
    def create_drag_cursor(self, file_path):
        """Create a visual indicator for dragging"""
        filename = os.path.basename(file_path)
        
        # Create a small window to follow the cursor
        self.drag_window = tk.Toplevel(self.master)
        self.drag_window.wm_overrideredirect(True)
        self.drag_window.configure(bg='lightgray', relief='raised', bd=1)
        
        label = tk.Label(self.drag_window, text=filename, bg='lightgray', fg='black')
        label.pack(padx=5, pady=2)
        
        # Make window stay on top
        self.drag_window.wm_attributes('-topmost', True)
        
    def track_mouse_movement(self):
        """Track mouse movement during drag operation"""
        if self.is_dragging and self.drag_window:
            try:
                # Get current mouse position
                x, y = win32gui.GetCursorPos()
                
                # Update drag window position
                self.drag_window.geometry(f"+{x+10}+{y+10}")
                
                # Schedule next update
                self.master.after(10, self.track_mouse_movement)
                
            except Exception as e:
                print(f"Error tracking mouse: {e}")
                self.end_drag_operation(None)
                
    def end_drag_operation(self, event):
        """End the drag operation"""
        try:
            self.is_dragging = False
            
            # Restore cursor
            self.tree.configure(cursor="")
            
            # Destroy drag window
            if self.drag_window:
                self.drag_window.destroy()
                self.drag_window = None
                
            # Check if we're over a valid drop target
            if event:
                self.check_drop_target(event)
                
        except Exception as e:
            print(f"Error ending drag operation: {e}")
            
    def check_drop_target(self, event):
        """Check if mouse is over a valid drop target"""
        try:
            # Get window under cursor
            x, y = win32gui.GetCursorPos()
            hwnd = win32gui.WindowFromPoint((x, y))
            
            if hwnd:
                # Get window class and title
                class_name = win32gui.GetClassName(hwnd)
                window_text = win32gui.GetWindowText(hwnd)
                
                print(f"Drop target: {class_name} - {window_text}")
                
                # Try to simulate drop by sending clipboard paste
                if self.is_valid_drop_target(class_name, window_text):
                    self.simulate_paste(hwnd)
                    
        except Exception as e:
            print(f"Error checking drop target: {e}")
            
    def is_valid_drop_target(self, class_name, window_text):
        """Check if the target window can accept file drops"""
        # Common drop-accepting window classes
        valid_classes = [
            'CabinetWClass',    # Windows Explorer
            'ExploreWClass',    # Windows Explorer
            'Notepad',          # Notepad
            'WordPadClass',     # WordPad
            '#32770',           # Dialog boxes
            'Edit',             # Edit controls
            'Chrome_RenderWidgetHostHWND',
            'DirectUIHWND',
        ]
        
        return any(cls.lower() in class_name.lower() for cls in valid_classes)
        
    def simulate_paste(self, hwnd):
        """Simulate paste operation to target window"""
        try:
            # Set focus to target window
            win32gui.SetForegroundWindow(hwnd)
            
            # Send Ctrl+V
            
            # win32api.keybd_event(win32con.VK_CONTROL, 0, 0, 0)
            # win32api.keybd_event(ord('V'), 0, 0, 0)
            # win32api.keybd_event(ord('V'), 0, win32con.KEYEVENTF_KEYUP, 0)
            # win32api.keybd_event(win32con.VK_CONTROL, 0, win32con.KEYEVENTF_KEYUP, 0)


            # win32gui.PostMessage(hwnd, win32con.WM_PASTE, 0, 0)

            pyautogui.hotkey('ctrl', 'v')

            print("Simulated paste operation")
            
        except Exception as e:
            print(f"Failed to simulate paste: {e}")


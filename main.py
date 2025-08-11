from tkinterdnd2 import TkinterDnD

from file_dropbox import FileDropbox




if __name__ == "__main__":
    root = TkinterDnD.Tk()
    app = FileDropbox(master=root)
    root.mainloop()

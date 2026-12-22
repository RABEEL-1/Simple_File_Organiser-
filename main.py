
import tkinter as tk

from gui import FileOrganiserApp


def main():

    # Create the main application window
    root = tk.Tk()

    # Create our File Organiser application
    app = FileOrganiserApp(root)

    # Keep the application running
    root.mainloop()


if __name__ == "__main__":
    main()

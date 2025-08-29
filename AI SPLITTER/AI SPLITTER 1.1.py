import os
import re
import shutil
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext

# To install dependencies, run:
# pip install ttkbootstrap
# pip install tkinterdnd2

import ttkbootstrap as tb
from ttkbootstrap.constants import *

# Optional drag & drop support
try:
    import tkinterdnd2 as tkdnd
    drag_drop_enabled = True
except ImportError:
    drag_drop_enabled = False

APP_TITLE = "AI Code Project Structurer"
DEFAULT_ROOT = "generated_project"

# Regular expression to validate a safe file/directory name segment.
SAFE_SEGMENT_RE = re.compile(r'^[A-Za-z0-9._-]+$')

def sanitize_rel_path(raw_path):
    """
    Sanitizes a raw string into a safe relative file path.
    - Normalizes slashes.
    - Prevents directory traversal attacks (e.g., '../').
    - Replaces unsafe characters in path segments.
    """
    path = raw_path.strip().lstrip('/').replace('\\', '/')
    safe_parts = []
    for segment in path.split('/'):
        if segment in ('', '.'):
            continue
        if segment == '..':
            if safe_parts:
                safe_parts.pop()
            continue
        if not SAFE_SEGMENT_RE.match(segment):
            # Replace any character that is not alphanumeric, dot, underscore, or hyphen with an underscore.
            segment = re.sub(r'[^A-Za-z0-9._-]', '_', segment)
        safe_parts.append(segment)
    return '/'.join(safe_parts)

def normalize_newlines(text):
    """Converts all newline variations to a single standard ('\n')."""
    return text.replace('\r\n', '\n').replace('\r', '\n')

def parse_pasted(text):
    """
    Parses a block of text containing multiple file definitions and extracts them.
    It looks for '### FILE:' as a delimiter.
    """
    text = normalize_newlines(text)
    # The primary marker for separating files in the AI's output.
    if "### FILE:" in text:
        files = []
        sections = text.split("### FILE:")
        for section in sections:
            s = section.strip()
            if not s:
                continue
            
            # The content of the file is expected to be after a '###' marker.
            parts = s.split("###", 1)
            if len(parts) < 2:
                continue
                
            filename = sanitize_rel_path(parts[0].strip())
            content = parts[1].lstrip('\n')
            
            if filename:
                files.append((filename, content))
        if files:
            return files
    return []

def ensure_within_root(root, target):
    """Security check to ensure a target path is within the specified root directory."""
    try:
        # Compare the real, absolute paths to prevent path traversal.
        return os.path.realpath(target).startswith(os.path.realpath(root) + os.sep)
    except Exception:
        return False

def write_files(files, output_dir, dry_run=False):
    """
    Writes a list of (filepath, content) tuples to the disk.
    - files: A list of files to write.
    - output_dir: The root directory to write the files into.
    - dry_run: If True, only simulates the process and returns messages.
    """
    messages = []
    for relative_path, content in files:
        safe_path = sanitize_rel_path(relative_path)
        target_path = os.path.join(output_dir, safe_path)
        
        # Security check before writing
        if not ensure_within_root(output_dir, target_path):
            messages.append(f"[SKIP] Unsafe path outside root: {relative_path}")
            continue
            
        if dry_run:
            messages.append(f"[DRY-RUN] {safe_path} ({len(content.encode('utf-8'))} bytes)")
            continue
            
        # Create parent directories if they don't exist.
        os.makedirs(os.path.dirname(target_path), exist_ok=True)
        
        with open(target_path, 'w', encoding='utf-8') as f:
            f.write(content)
        messages.append(f"[WROTE] {safe_path} ({len(content.encode('utf-8'))} bytes)")
    return messages

class App:
    """The main application class for the Tkinter GUI."""
    def __init__(self, root):
        self.root = root
        root.title(APP_TITLE)
        root.geometry("1000x720")

        # Set the theme using ttkbootstrap
        self.style = tb.Style("cyborg")
        self.theme_dark = True

        # --- Top Frame for Output Directory Selection ---
        top_frame = ttk.Frame(root, padding=10)
        top_frame.pack(fill=X)

        self.output_dir_var = tk.StringVar(value=DEFAULT_ROOT)
        ttk.Label(top_frame, text="Output Folder:", bootstyle="inverse").pack(side=LEFT, padx=5)
        self.output_entry = ttk.Entry(top_frame, textvariable=self.output_dir_var, width=50)
        self.output_entry.pack(side=LEFT, fill=X, expand=True, padx=5)
        ttk.Button(top_frame, text="Browse", command=self.choose_output_dir, bootstyle="info-outline").pack(side=LEFT, padx=5)
        self.theme_button = ttk.Button(top_frame, text="Light Mode", command=self.toggle_theme, bootstyle="secondary")
        self.theme_button.pack(side=RIGHT)

        # --- Main Paned Window (splits left and right) ---
        paned = ttk.Panedwindow(root, orient=HORIZONTAL)
        paned.pack(fill=BOTH, expand=True, padx=10, pady=10)

        # --- Left Frame: Text Input Area ---
        left_frame = ttk.Labelframe(paned, text="Paste AI Output Here", padding=10)
        paned.add(left_frame, weight=2)
        
        self.textarea = scrolledtext.ScrolledText(left_frame, wrap=tk.WORD, font=("Consolas", 11), height=30)
        self.textarea.pack(fill=BOTH, expand=True)
        hint_text = (
            "### FILE: README.md ###\n"
            "This is a sample project.\n\n"
            "### FILE: src/main.py ###\n"
            "print('Hello, World!')\n\n"
            "--- TIPS ---\n"
            "- Paste AI output or drag & drop a .txt file.\n"
            "- The parser looks for '### FILE: [filename] ###' markers.\n"
            "- Click 'Preview' to see the structure before generating."
        )
        self.textarea.insert(tk.END, hint_text)

        # --- Right Frame: Project Structure TreeView ---
        right_frame = ttk.Labelframe(paned, text="Preview Project Structure", padding=10)
        paned.add(right_frame, weight=1)
        
        self.treeview = ttk.Treeview(right_frame, bootstyle="info")
        self.treeview.pack(fill=BOTH, expand=True)
        self.treeview.heading("#0", text="Files and Folders", anchor='w')

        # --- Bottom Controls ---
        bottom_frame = ttk.Frame(root, padding=10)
        bottom_frame.pack(fill=X)
        
        ttk.Button(bottom_frame, text="Preview Structure", command=self.preview, bootstyle="success").pack(side=LEFT, padx=5)
        ttk.Button(bottom_frame, text="Generate Files & ZIP", command=self.generate, bootstyle="primary").pack(side=LEFT, padx=5)
        ttk.Button(bottom_frame, text="Clear", command=lambda: self.textarea.delete("1.0", tk.END), bootstyle="warning-outline").pack(side=LEFT, padx=5)
        ttk.Button(bottom_frame, text="Exit", command=root.quit, bootstyle="danger").pack(side=RIGHT, padx=5)

        # --- Status Bar ---
        self.status_var = tk.StringVar(value="Ready")
        status_bar = ttk.Label(root, textvariable=self.status_var, bootstyle="inverse", anchor="w", padding=(5, 2))
        status_bar.pack(fill=X, side=BOTTOM)

    def choose_output_dir(self):
        """Opens a dialog to choose the output directory."""
        folder = filedialog.askdirectory(title="Select Output Folder")
        if folder:
            self.output_dir_var.set(folder)

    def toggle_theme(self):
        """Switches between the light and dark themes."""
        if self.theme_dark:
            self.style.theme_use("flatly")
            self.theme_button.config(text="Dark Mode")
        else:
            self.style.theme_use("cyborg")
            self.theme_button.config(text="Light Mode")
        self.theme_dark = not self.theme_dark

    def preview(self):
        """Parses the text and displays the file structure in the treeview."""
        pasted_text = self.textarea.get("1.0", tk.END)
        parsed_files = parse_pasted(pasted_text)
        
        if not parsed_files:
            messagebox.showwarning("No Files Detected", "Could not find any '### FILE:' markers in the text.")
            return

        self.status_var.set(f"Detected {len(parsed_files)} file(s).")
        self.treeview.delete(*self.treeview.get_children())

        # Use a dictionary to build the tree structure to handle nested folders
        tree_dict = {}
        for filepath, _ in parsed_files:
            parts = filepath.split('/')
            current_level = tree_dict
            for i, part in enumerate(parts):
                if i == len(parts) - 1: # It's a file
                    current_level[part] = None
                else: # It's a directory
                    current_level = current_level.setdefault(part, {})

        # Recursively build the Treeview from the dictionary
        def build_tree(node, parent_id):
            if node is None:
                return
            for key, val in sorted(node.items()):
                if val is None: # File
                    self.treeview.insert(parent_id, 'end', text=key, image='')
                else: # Directory
                    node_id = self.treeview.insert(parent_id, 'end', text=key, open=True)
                    build_tree(val, node_id)

        build_tree(tree_dict, '')
        messagebox.showinfo("Preview Complete", f"Detected {len(parsed_files)} file(s). Check the structure on the right.")

    def generate(self):
        """Generates the files and creates a ZIP archive."""
        out_dir = self.output_dir_var.get().strip()
        if not out_dir:
            messagebox.showerror("Output Folder Required", "Please select or enter an output folder name.")
            return

        if os.path.exists(out_dir) and os.listdir(out_dir):
             if not messagebox.askyesno("Folder Not Empty", f"The folder '{out_dir}' is not empty. Files may be overwritten. Continue?"):
                 return

        os.makedirs(out_dir, exist_ok=True)
        pasted_text = self.textarea.get("1.0", tk.END)
        files = parse_pasted(pasted_text)

        if not files:
            messagebox.showwarning("No Files Detected", "Could not find any '### FILE:' markers to generate.")
            return

        # Write the actual files to disk
        write_files(files, out_dir)
        
        # Create a ZIP archive of the generated project
        try:
            zip_base_name = os.path.join(out_dir, "..", os.path.basename(out_dir) + "_archive")
            shutil.make_archive(zip_base_name, 'zip', out_dir)
            zip_path = zip_base_name + ".zip"
            self.status_var.set("Files generated and zipped successfully.")
            messagebox.showinfo("Generation Complete", f"Project files written and ZIP created at:\n{os.path.realpath(zip_path)}")
        except Exception as e:
            self.status_var.set("Error during ZIP creation.")
            messagebox.showerror("ZIP Error", f"Could not create ZIP file.\nError: {e}")


def main():
    """Main function to run the application."""
    # Use tkinterdnd2 if available for drag-and-drop support
    if drag_drop_enabled:
        root = tkdnd.TkinterDnD.Tk()
    else:
        root = tk.Tk()
        
    app = App(root)
    root.mainloop()

if __name__ == "__main__":
    main()
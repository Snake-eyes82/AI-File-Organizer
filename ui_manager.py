import tkinter as tk
from tkinter import filedialog, scrolledtext, ttk, messagebox
import threading
import time
import os
import logging
import re
import json # Added for feedback data export
import yaml
import ast
from bs4 import BeautifulSoup

# Import the FileAnalyzer class and the module-level log_file_path
from file_analyzer import FileAnalyzer, log_file_path # Import log_file_path from file_analyzer

# Import necessary ReportLab modules - these are likely used in your reporter.py
from reportlab.lib.pagesizes import letter, landscape # Use landscape for wider tables
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Spacer, Paragraph
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import inch
from reportlab.lib.enums import TA_LEFT, TA_CENTER

logger = logging.getLogger(__name__)

class Application(tk.Frame):
    def __init__(self, master=None):
        # Initialize the parent tk.Frame class first. This is crucial for Tkinter widgets.
        super().__init__(master)

        # Initialize the main window properties
        self.master = master
        self.master.title("AI File Analyzer and Organizer")
        self.master.geometry("1200x800") # Set a default window size

        # Configure logging for the UI manager
        self.logger = logging.getLogger(__name__)
        self.logger.info("Application UI initialized.")

        # Threading event for stopping analysis and training
        self.stop_event = threading.Event()

        # Data storage for analysis results and duplicates
        self.analyzed_files_data = {}
        self.duplicates_map = {}
        self.analysis_root_directory = "" # Store the root directory of the current analysis

        # Thread variables for analysis and report generation
        self.analysis_thread = None
        self.report_thread = None
        self.training_thread = None # New thread for training

        # Progress window variables (initialized to None)
        self.analysis_progress_window = None
        self.analysis_status_label = None
        self.analysis_progress_bar = None
        self.analysis_cancel_button = None
        self.analysis_start_time = None # Track analysis start time for ETR
        self.analysis_etr_label = None # Added ETR label for analysis progress window

        # Report progress window variables
        self.report_progress_window = None
        self.report_status_label = None
        self.report_etr_label = None
        self.report_progress_bar = None
        self.report_close_button = None

        # Training progress window variables (NEW)
        self.training_progress_window = None
        self.training_status_label = None
        self.training_progress_bar = None
        self.training_cancel_button = None


        # Initialize FileAnalyzer - Pass the progress_callback
        # The update_status method must be defined as a class method (outside of __init__)
        # for this to work correctly.
        # Pass update_analysis_progress as the callback for the FileAnalyzer
        self.file_analyzer = FileAnalyzer(
            stop_event=self.stop_event,
            progress_callback=self.update_analysis_progress
        )

        # Build the UI
        self.create_widgets() # This method should create the self.status_label and other UI elements

        # Initial status bar message
        self.update_status("Ready") # Set initial status after status_label is created

        # Bind the window closing event
        self.master.protocol("WM_DELETE_WINDOW", self.on_closing)

        # Ensure necessary directories exist (e.g., for logs, reports, organized files)
        self.ensure_directories_exist()

        # Load initial log display
        self.update_log_display()

        # Keep track of the currently selected item in the treeview
        self.selected_item_path = None # Store the file path of the selected item

        self.logger.info("Application UI setup complete.")

    # --- UI Helper Methods ---

    def update_status(self, message):
        """Updates the status bar label."""
        # Check if the status_label widget exists before updating
        # This prevents errors if update_status is called before create_widgets
        if hasattr(self, 'status_label') and self.status_label.winfo_exists():
            self.status_label.config(text=f"Status: {message}")
            self.logger.debug(f"Status updated: {message}")
        else:
            # Log a warning if the status label doesn't exist yet
            # This is expected during the very early stages of __init__ or if create_widgets failed
            self.logger.warning(f"Attempted to update status '{message}' before status_label widget was created.")

    # --- create_widgets method including Manual Categorization UI and Show Duplicates Button ---
    def create_widgets(self):
        logger.debug("Creating UI widgets.")
        # Main frame for the application layout
        main_frame = ttk.Frame(self, padding="10")
        main_frame.pack(fill="both", expand=True)

        # Configure columns to expand
        main_frame.columnconfigure(0, weight=1)
        main_frame.columnconfigure(1, weight=1)
        main_frame.rowconfigure(2, weight=1) # Row for results treeview
        main_frame.rowconfigure(3, weight=0) # Row for progress/counts
        main_frame.rowconfigure(4, weight=1) # Row for log

        # --- Directory Selection and Analysis Controls ---
        dir_controls_frame = ttk.Frame(main_frame)
        dir_controls_frame.grid(row=0, column=0, columnspan=2, pady=5, sticky="ew")

        ttk.Label(dir_controls_frame, text="Select Directory:").pack(side="left", padx=5)
        self.dir_entry = ttk.Entry(dir_controls_frame, width=50)
        self.dir_entry.pack(side="left", padx=5, expand=True, fill="x")
        ttk.Button(dir_controls_frame, text="Browse", command=self.browse_directory).pack(side="left", padx=5)
        self.analyze_button = ttk.Button(dir_controls_frame, text="Analyze", command=self.run_analysis)
        self.analyze_button.pack(side="left", padx=5)
        self.stop_button = ttk.Button(dir_controls_frame, text="Stop Analysis", command=self.stop_analysis, state=tk.DISABLED)
        self.stop_button.pack(side="left", padx=5)

        # --- Analysis Progress & Counts Display ---
        # This frame will hold the new labels
        analysis_info_frame = ttk.LabelFrame(main_frame, text="Analysis Progress")
        analysis_info_frame.grid(row=1, column=0, columnspan=2, padx=5, pady=5, sticky="ew")
        analysis_info_frame.columnconfigure(1, weight=1) # Allow current item label to expand

        # Row 1: Total Counts
        ttk.Label(analysis_info_frame, text="Total Files:").grid(row=0, column=0, padx=5, pady=2, sticky="w")
        self.total_files_label = ttk.Label(analysis_info_frame, text="0")
        self.total_files_label.grid(row=0, column=1, padx=5, pady=2, sticky="w")

        ttk.Label(analysis_info_frame, text="Total Directories:").grid(row=0, column=2, padx=5, pady=2, sticky="w")
        self.total_dirs_label = ttk.Label(analysis_info_frame, text="0")
        self.total_dirs_label.grid(row=0, column=3, padx=5, pady=2, sticky="w")

        # Row 2: Processed Counts
        ttk.Label(analysis_info_frame, text="Files Processed:").grid(row=1, column=0, padx=5, pady=2, sticky="w")
        self.files_processed_label = ttk.Label(analysis_info_frame, text="0")
        self.files_processed_label.grid(row=1, column=1, padx=5, pady=2, sticky="w")

        ttk.Label(analysis_info_frame, text="Directories Processed:").grid(row=1, column=2, padx=5, pady=2, sticky="w")
        self.dirs_processed_label = ttk.Label(analysis_info_frame, text="0")
        self.dirs_processed_label.grid(row=1, column=3, padx=5, pady=2, sticky="w")

        # Row 3: Currently Processing
        ttk.Label(analysis_info_frame, text="Currently Processing:").grid(row=2, column=0, padx=5, pady=2, sticky="w")
        self.current_item_label = ttk.Label(analysis_info_frame, text="N/A", wraplength=400) # Allow wrapping for long paths
        self.current_item_label.grid(row=2, column=1, columnspan=3, padx=5, pady=2, sticky="ew")

        # --- Results Treeview ---
        results_tree_frame = ttk.Frame(main_frame)
        results_tree_frame.grid(row=2, column=0, columnspan=2, pady=10, sticky="nsew") # Moved to row 2
        results_tree_frame.columnconfigure(0, weight=1)
        results_tree_frame.rowconfigure(0, weight=1)

        # RE-ADDED "Actual Path" column here
        self.results_tree = ttk.Treeview(results_tree_frame, columns=("Actual Path", "File Type", "Status", "Determined Purpose", "Confidence", "Category", "Project", "Suggested Path", "Duplicates"), show="headings")
        self.results_tree.heading("#0", text="File/Directory Name") # Default column for hierarchical display
        self.results_tree.heading("Actual Path", text="Actual Path") # Re-added heading
        self.results_tree.heading("File Type", text="File Type")
        self.results_tree.heading("Status", text="Status")
        self.results_tree.heading("Determined Purpose", text="Determined Purpose") # Renamed
        self.results_tree.heading("Confidence", text="Confidence")
        self.results_tree.heading("Category", text="Category") # Renamed
        self.results_tree.heading("Project", text="Project Info")
        self.results_tree.heading("Suggested Path", text="Suggested Path")
        self.results_tree.heading("Duplicates", text="Duplicates")

        # Column widths adjusted for better visibility, including new columns
        self.results_tree.column("#0", width=250, anchor="w") # Wider for hierarchical path/name
        self.results_tree.column("Actual Path", width=250, anchor="w") # Re-added column width
        self.results_tree.column("File Type", width=100, anchor="w")
        self.results_tree.column("Status", width=80, anchor="center")
        self.results_tree.column("Determined Purpose", width=120)
        self.results_tree.column("Confidence", width=100, anchor="center")
        self.results_tree.column("Category", width=120)
        self.results_tree.column("Project", width=150)
        self.results_tree.column("Suggested Path", width=250)
        self.results_tree.column("Duplicates", width=100)

        self.results_tree.grid(row=0, column=0, sticky="nsew")

        self.tree_scrollbar_y = ttk.Scrollbar(results_tree_frame, orient="vertical", command=self.results_tree.yview)
        self.results_tree.configure(yscrollcommand=self.tree_scrollbar_y.set)
        self.tree_scrollbar_y.grid(row=0, column=1, sticky="ns")

        # Horizontal scrollbar for the Treeview
        self.tree_scrollbar_x = ttk.Scrollbar(results_tree_frame, orient="horizontal", command=self.results_tree.xview)
        self.results_tree.configure(xscrollcommand=self.tree_scrollbar_x.set) # Corrected: use .set for xscrollcommand
        self.tree_scrollbar_x.grid(row=1, column=0, sticky="ew") # Placed below the treeview

        self.results_tree.bind("<<TreeviewSelect>>", self.on_tree_select)

        # --- File Details and Explanation Frame ---
        self.details_frame = ttk.LabelFrame(main_frame, text="File Details and Explanation")
        self.details_frame.grid(row=3, column=0, padx=5, pady=10, sticky="nsew") # Moved to row 3
        self.details_frame.columnconfigure(0, weight=1)
        self.details_frame.rowconfigure(0, weight=1)

        self.file_details_text = scrolledtext.ScrolledText(self.details_frame, wrap=tk.WORD, height=8, state=tk.DISABLED)
        self.file_details_text.grid(row=0, column=0, padx=5, pady=5, sticky="nsew")

        # --- Manual Categorization / Feedback Frame ---
        self.manual_categorization_frame = ttk.LabelFrame(main_frame, text="Manual Categorization / Feedback")
        self.manual_categorization_frame.grid(row=3, column=1, padx=5, pady=10, sticky="nsew") # Moved to row 3
        self.manual_categorization_frame.columnconfigure(1, weight=1)

        ttk.Label(self.manual_categorization_frame, text="Override Category:").grid(row=0, column=0, padx=5, pady=2, sticky="w") # Renamed label
        self.category_var = tk.StringVar(self.manual_categorization_frame)
        # Added 'environment' category
        self.common_categories = ["code", "document", "image", "audio", "video", "archive", "executable", "configuration", "log", "temporary", "other", "python_code", "javascript_code", "web_asset", "environment", "directory", "python_django", "python_script", "python_test", "javascript_react", "html_document", "json", "xml", "yaml", "text_document", "markdown"] # Added more specific categories
        self.category_dropdown = ttk.Combobox(self.manual_categorization_frame, textvariable=self.category_var, values=self.common_categories, state="disabled") # Start disabled
        self.category_dropdown.grid(row=0, column=1, padx=5, pady=2, sticky="ew")
        self.category_dropdown.set("Select Category") # Default text

        ttk.Label(self.manual_categorization_frame, text="Override Purpose:").grid(row=1, column=0, padx=5, pady=2, sticky="w") # Renamed label
        self.purpose_entry = ttk.Entry(self.manual_categorization_frame, width=40, state="disabled") # Start disabled
        self.purpose_entry.grid(row=1, column=1, padx=5, pady=2, sticky="ew")

        self.save_feedback_button = ttk.Button(self.manual_categorization_frame, text="Save Feedback", command=self.save_manual_categorization, state=tk.DISABLED) # Start disabled
        self.save_feedback_button.grid(row=2, column=0, columnspan=2, pady=5)

        # --- Show Duplicates Button (NEW) ---
        self.show_duplicates_button = ttk.Button(self.manual_categorization_frame, text="Show Duplicates", command=self.show_duplicate_files_window, state=tk.DISABLED)
        self.show_duplicates_button.grid(row=3, column=0, columnspan=2, pady=5)


        # --- Report Generation Button ---
        self.report_button = ttk.Button(main_frame, text="Generate PDF Report", command=self.generate_report, state=tk.DISABLED)
        self.report_button.grid(row=4, column=0, pady=10, sticky="w") # Moved to row 4, left aligned

        # --- Train AI Model Button (NEW) ---
        self.train_ai_button = ttk.Button(main_frame, text="Train AI Model", command=self.run_model_training)
        self.train_ai_button.grid(row=4, column=1, pady=10, sticky="e") # Moved to row 4, right aligned

        # --- NEW: Export Feedback Data Button ---
        self.export_feedback_button = ttk.Button(main_frame, text="Export Feedback Data", command=self.export_feedback_data)
        self.export_feedback_button.grid(row=5, column=0, columnspan=2, pady=5, sticky="ew") # Placed below other buttons


        # --- Log Display ---
        self.log_frame = ttk.LabelFrame(main_frame, text="Application Log")
        self.log_frame.grid(row=6, column=0, columnspan=2, pady=10, sticky="nsew") # Moved to row 6
        self.log_frame.columnconfigure(0, weight=1)
        self.log_frame.rowconfigure(0, weight=1)

        self.log_text = scrolledtext.ScrolledText(self.log_frame, wrap=tk.WORD, height=10, state=tk.DISABLED)
        self.log_text.grid(row=0, column=0, padx=5, pady=5, sticky="nsew")

        # --- Status Bar ---
        self.status_label = ttk.Label(self.master, text="Status: Initializing...", anchor="w")
        self.status_label.pack(side="bottom", fill="x", padx=5, pady=2)
        logger.debug("UI widgets created.")

    # --- NEW: Method to show duplicate files in a separate window ---
    def show_duplicate_files_window(self):
        if not self.selected_item_path:
            messagebox.showwarning("No File Selected", "Please select a file to view its duplicates.")
            return

        analysis = self.analyzed_files_data.get(self.selected_item_path)
        if not analysis or not analysis.get('is_duplicate'):
            messagebox.showinfo("No Duplicates", f"The selected file '{os.path.basename(self.selected_item_path)}' has no recorded duplicates.")
            return

        duplicate_paths = analysis.get('other_duplicates', [])
        if not duplicate_paths:
            messagebox.showinfo("No Duplicates", f"The selected file '{os.path.basename(self.selected_item_path)}' is marked as a duplicate, but no other duplicates were found in its group.")
            return

        dup_window = tk.Toplevel(self.master)
        dup_window.title(f"Duplicates for: {os.path.basename(self.selected_item_path)}")
        dup_window.geometry("600x400")
        dup_window.transient(self.master) # Make it appear on top of the main window
        # REMOVED: dup_window.grab_set() # No longer modal

        frame = ttk.Frame(dup_window, padding="10")
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text=f"Other files in the same duplicate group as:\n{self.selected_item_path}", wraplength=580).pack(pady=5)

        dup_list_text = scrolledtext.ScrolledText(frame, wrap=tk.WORD, height=15, state=tk.NORMAL)
        dup_list_text.pack(fill="both", expand=True, pady=5)

        for path in duplicate_paths:
            dup_list_text.insert(tk.END, path + "\n")
        dup_list_text.config(state=tk.DISABLED)

        ttk.Button(frame, text="Close", command=dup_window.destroy).pack(pady=10)
        # We don't need dup_window.wait_window(dup_window) if it's not modal
        # The user can close it at their leisure.

    # --- NEW: Method to save manual categorization ---
    def save_manual_categorization(self):
        if not self.selected_item_path:
            messagebox.showwarning("No File Selected", "Please select a file from the analysis results to save feedback for.")
            logger.warning("Attempted to save feedback with no file selected.")
            return

        selected_category = self.category_var.get()
        refined_purpose = self.purpose_entry.get().strip()

        if selected_category == "Select Category" and not refined_purpose:
            messagebox.showwarning("No Feedback", "Please select a category or enter a refined purpose.")
            logger.warning("Attempted to save feedback with no category selected and no purpose entered.")
            return

        # Load existing feedback data
        feedback_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ai_model", "feedback_data.json")
        feedback_data = []
        if os.path.exists(feedback_file):
            try:
                with open(feedback_file, 'r', encoding='utf-8') as f:
                    feedback_data = json.load(f)
            except json.JSONDecodeError as e:
                logger.error(f"Error reading existing feedback data from {feedback_file}: {e}. Starting with empty data.")
                feedback_data = [] # Reset if file is corrupted

        # Prepare new feedback entry
        feedback_entry = {
            "file_path": self.selected_item_path,
            "manual_category": selected_category if selected_category != "Select Category" else self.analyzed_files_data.get(self.selected_item_path, {}).get('category', 'Uncategorized'), # Changed from 'suggested_category'
            "manual_purpose": refined_purpose if refined_purpose else self.analyzed_files_data.get(self.selected_item_path, {}).get('determined_purpose', 'Unknown'), # Changed from 'purpose'
            "timestamp": time.time()
        }

        # Check if this file_path already exists in feedback_data and update it
        found = False
        for i, entry in enumerate(feedback_data):
            if entry.get("file_path") == self.selected_item_path:
                feedback_data[i] = feedback_entry
                found = True
                break
        if not found:
            feedback_data.append(feedback_entry)

        # Ensure the directory exists
        feedback_dir = os.path.dirname(feedback_file)
        os.makedirs(feedback_dir, exist_ok=True)

        # Save updated feedback data
        try:
            with open(feedback_file, 'w', encoding='utf-8') as f:
                json.dump(feedback_data, f, indent=4)
            messagebox.showinfo("Feedback Saved", f"Feedback for '{os.path.basename(self.selected_item_path)}' saved successfully!")
            logger.info(f"Feedback for '{self.selected_item_path}' saved to {feedback_file}")

            # Optionally, update the analysis results in the UI with the manual feedback
            if self.selected_item_path in self.analyzed_files_data:
                current_analysis = self.analyzed_files_data[self.selected_item_path]
                current_analysis['category'] = feedback_entry['manual_category'] # Changed from 'suggested_category'
                current_analysis['determined_purpose'] = feedback_entry['manual_purpose'] # Changed from 'purpose'
                # Refresh the treeview item to show updated values
                # Note: For hierarchical treeview, we need to update the item's values
                # The iid is the file_path itself.
                self.results_tree.item(self.selected_item_path, values=(
                    current_analysis.get('actual_file_path', 'N/A'), # Re-added
                    current_analysis.get('file_type', 'N/A'),
                    current_analysis.get('status', 'N/A'),
                    current_analysis.get('determined_purpose', 'N/A'),
                    current_analysis.get('confidence', 'N/A'),
                    current_analysis.get('category', 'N/A'),
                    f"Root: {current_analysis.get('project_info', (None, None))[0] or 'N/A'}, Type: {current_analysis.get('project_info', (None, None))[1] or 'N/A'}",
                    current_analysis.get('suggested_path', 'N/A'),
                    f"{len(current_analysis.get('other_duplicates', []))} duplicates" if current_analysis.get('other_duplicates') else "None"
                ))
                logger.debug(f"Analysis data and treeview updated with manual feedback for {self.selected_item_path}.")


        except Exception as e:
            messagebox.showerror("Save Error", f"Failed to save feedback: {e}")
            logger.error(f"Failed to save feedback to {feedback_file}: {e}")

    # --- Modified: on_tree_select to populate manual categorization fields and enable duplicates button ---
    def on_tree_select(self, event):
        selected_items = self.results_tree.selection()
        if not selected_items:
            self.file_details_text.config(state=tk.NORMAL)
            self.file_details_text.delete(1.0, tk.END)
            self.file_details_text.config(state=tk.DISABLED)
            self.selected_item_path = None
            # Disable and clear manual categorization fields
            self.category_var.set("Select Category")
            self.category_dropdown.config(state="disabled")
            self.purpose_entry.delete(0, tk.END)
            self.purpose_entry.config(state="disabled")
            self.save_feedback_button.config(state=tk.DISABLED)
            self.show_duplicates_button.config(state=tk.DISABLED) # Disable duplicates button
            logger.debug("No file selected in results treeview. Clearing details and disabling feedback.")
            return

        # Get the iid (which is the file path) of the first selected item
        self.selected_item_path = selected_items[0]
        logger.info(f"Selected file: {self.selected_item_path}")

        analysis = self.analyzed_files_data.get(self.selected_item_path)
        if analysis:
            self.file_details_text.config(state=tk.NORMAL)
            self.file_details_text.delete(1.0, tk.END)

            # UPDATED: Include new 'Actual Path' and 'File Type' in details, renamed keys
            details_str = f"File Path: {analysis.get('actual_file_path', 'N/A')}\n"
            details_str += f"File Type: {analysis.get('file_type', 'N/A')}\n"
            details_str += f"Status: {analysis.get('status', 'N/A')}\n"
            details_str += f"Determined Purpose: {analysis.get('determined_purpose', 'N/A')}\n" # Changed
            details_str += f"Confidence: {analysis.get('confidence', 'N/A')}\n"
            details_str += f"Category: {analysis.get('category', 'N/A')}\n" # Changed

            project_info_tuple = analysis.get('project_info', (None, None))
            details_str += f"Project Info: Root: {project_info_tuple[0] or 'N/A'}, Type: {project_info_tuple[1] or 'N/A'}\n"

            details_str += f"Suggested Path: {analysis.get('suggested_path', 'N/A')}\n"
            details_str += f"File Hash: {analysis.get('file_hash', 'N/A')}\n"
            details_str += f"Is Duplicate: {analysis.get('is_duplicate', False)}\n"
            details_str += f"Is Movable: {analysis.get('is_movable', True)}\n" # Display new flag

            other_duplicates = analysis.get('other_duplicates', [])
            if other_duplicates:
                details_str += "Other Duplicates:\n"
                for dup in other_duplicates:
                    details_str += f"  - {dup}\n"
            else:
                details_str += "Other Duplicates: None\n"

            details_str += "\n--- Detailed Explanations ---\n"
            for detail in analysis.get('details', []):
                details_str += f"- {detail}\n"

            self.file_details_text.insert(tk.END, details_str)
            self.file_details_text.config(state=tk.DISABLED)
            logger.debug("File details and explanations updated.")

            # Enable and populate manual categorization fields
            self.category_dropdown.config(state="readonly") # Allow selection
            current_category = analysis.get('category', 'Uncategorized') # Changed from 'suggested_category'
            if current_category in self.common_categories:
                self.category_var.set(current_category)
            else:
                self.category_var.set("Select Category") # Default if current not in list

            self.purpose_entry.config(state="normal")
            self.purpose_entry.delete(0, tk.END)
            self.purpose_entry.insert(0, analysis.get('determined_purpose', 'Unknown')) # Changed from 'purpose'
            self.save_feedback_button.config(state=tk.NORMAL)

            # Enable/Disable Show Duplicates button
            if analysis.get('is_duplicate', False) and analysis.get('other_duplicates'):
                self.show_duplicates_button.config(state=tk.NORMAL)
            else:
                self.show_duplicates_button.config(state=tk.DISABLED)

        else:
            self.file_details_text.config(state=tk.NORMAL)
            self.file_details_text.delete(1.0, tk.END)
            self.file_details_text.insert(tk.END, "No details available for this file.")
            self.file_details_text.config(state=tk.DISABLED)
            # Disable and clear manual categorization fields
            self.category_var.set("Select Category")
            self.category_dropdown.config(state="disabled")
            self.purpose_entry.delete(0, tk.END)
            self.purpose_entry.config(state="disabled")
            self.save_feedback_button.config(state=tk.DISABLED)
            self.show_duplicates_button.config(state=tk.DISABLED) # Disable duplicates button
            logger.warning(f"No analysis data found for selected file: {self.selected_item_path}")
    # --- END OF on_tree_select ---

    # --- YOUR EXISTING CODE FOR browse_directory GOES HERE ---
    def browse_directory(self):
        directory = filedialog.askdirectory()
        if directory:
            self.dir_entry.delete(0, tk.END)
            self.dir_entry.insert(0, directory)
            logger.info(f"Directory selected: {directory}")
    # --- END OF browse_directory ---

    # Must be defined BEFORE generate_report calls it
    def generate_report(self):
        logger.info("Generate PDF Report button clicked.")
        if not self.analyzed_files_data:
            messagebox.showinfo("No Data", "No analysis data available to generate a report. Please run an analysis first.")
            logger.warning("Report generation attempted with no analysis data.")
            return

        # Ask user for save location
        output_filename = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF files", "*.pdf"), ("All files", "*.*")], title="Save Analysis Report PDF")

        if output_filename:
            logger.info(f"Report save location selected: {output_filename}")
            # Prevent multiple report threads
            if self.report_thread and self.report_thread.is_alive():
                messagebox.showwarning("Report in Progress", "A PDF report is already being generated.")
                logger.warning("Report generation attempted while another report is in progress.")
                return

            # --- Clear the stop event before starting report generation ---
            self.stop_event.clear()
            logger.debug("Stop event cleared before starting report generation.")

            # Show report progress window - show_report_progress_window must be defined BEFORE this line
            self.show_report_progress_window()

            # Define a callback for progress updates that accepts message, current, total, and etr_string
            # Lambda correctly accepts 4 arguments and passes them to update_report_progress
            progress_callback = lambda message, current, total, etr_string: self.master.after(
                0, self.update_report_progress, message, current, total, etr_string # Pass all 4 arguments
            )

            # Start report generation in a separate thread
            # _generate_report_thread must be defined BEFORE this line
            self.report_thread = threading.Thread(
                target=self._generate_report_thread,
                args=(self.analyzed_files_data, self.duplicates_map, output_filename, progress_callback)
            )
            self.report_thread.daemon = True # Allow application to exit even if thread is running
            self.report_thread.start()

            # Update main window status label
            self.status_label.config(text="Status: Generating PDF report...")
            self.report_button.config(state=tk.DISABLED) # Disable report button while generation is in progress
            self.train_ai_button.config(state=tk.DISABLED) # Disable train AI button during report generation
            logger.info("Report generation thread started.")
        else:
            logger.debug("Report save location cancelled.")

    # Must be defined BEFORE _generate_report_thread calls it via master.after()
    def _report_generation_complete(self, generated_file, error_message):
        logger.debug("Report generation complete handler called.")
        # Check if the main window still exists before updating UI elements
        if not self.master.winfo_exists():
            logger.warning("Main window closed, skipping UI update in _report_generation_complete.")
            return

        final_status_message = ""
        if generated_file:
            final_status_message = f"PDF report generated successfully:\n{generated_file}"
            self.status_label.config(text=f"Status: PDF report generated.")
            logger.info("Report generation successful, UI updated.")
            # Ensure progress bar is full on success
            # Check if the report progress window exists before accessing the progress bar
            if self.report_progress_window and self.report_progress_window.winfo_exists():
                 if self.report_progress_bar is not None and self.report_progress_bar.winfo_exists(): # Keep nested check for safety
                      self.report_progress_bar.config(value=self.report_progress_bar['maximum']) # Set to max value

        else:
            final_status_message = f"Failed to generate PDF report."
            if error_message: final_status_message += f"\n\nCheck the application logs for more details:\n{os.path.abspath(log_file_path)}"
            self.status_label.config(text="Status: Failed to generate PDF report.")
            logger.error("Report generation failed, UI updated with error.")
            # Ensure progress bar shows error state or stays where it was
            # Check if the report progress window exists before accessing the progress bar
            if self.report_progress_window and self.report_progress_window.winfo_exists():
                 if self.report_progress_bar is not None and self.report_progress_bar.winfo_exists(): # Keep nested check for safety
                      # Optionally change color or mode on error if using themed widgets
                      pass # Keep current state or set to 0 if preferred


        # Update the status label in the progress window and enable the close button
        # These updates are scheduled on the main thread by the thread's finally block
        # but we can add extra safety checks here
        if self.report_status_label and self.report_status_label.winfo_exists():
             self.report_status_label.config(text=final_status_message) # Update status label with final message

        # CORRECTED: Added check for self.report_close_button being None
        if self.report_close_button is not None and self.report_close_button.winfo_exists():
             self.report_close_button.config(state=tk.NORMAL) # Enable the close button

        # Allow closing with the window manager's close button now
        if self.report_progress_window and self.report_progress_window.winfo_exists():
             # close_report_progress_window must be defined BEFORE this line
             self.report_progress_window.protocol("WM_DELETE_WINDOW", self.close_report_progress_window)


        # Re-enable buttons on the main window
        self.report_button.config(state=tk.NORMAL)
        self.train_ai_button.config(state=tk.NORMAL)
        # Refresh logs to show report generation status/errors
        # update_log_display must be defined BEFORE this line
        self.update_log_display()
        logger.debug("_report_generation_complete finished.")

    # --- YOUR EXISTING CODE FOR on_closing GOES HERE ---
    def on_closing(self):
        logger.info("Window close requested.")
        if self.analysis_thread and self.analysis_thread.is_alive():
            if messagebox.askokcancel("Quit", "Analysis is in progress. Do you want to stop it and quit?"):
                self.stop_event.set()
                # Wait for the analysis thread to finish before destroying the window
                self.analysis_thread.join(timeout=5) # Wait for up to 5 seconds
                if self.analysis_thread.is_alive():
                    logger.warning("Analysis thread did not stop in time.")
                self.master.destroy()
                logger.info("Main window destroyed after stopping analysis.")
            else:
                logger.info("User cancelled quit with running process.")
        elif self.report_thread and self.report_thread.is_alive():
             if messagebox.askokcancel("Quit", "Report generation is in progress. Do you want to stop it and quit?"):
                 self.stop_event.set()
                 # Wait for the report thread to finish
                 self.report_thread.join(timeout=5)
                 if self.report_thread.is_alive():
                     logger.warning("Report thread did not stop in time.")
                 self.master.destroy()
                 logger.info("Main window destroyed after stopping report generation.")
             else:
                 logger.info("User cancelled quit with running process.")
        elif self.training_thread and self.training_thread.is_alive(): # NEW: Check for training thread
            if messagebox.askokcancel("Quit", "AI Model Training is in progress. Do you want to stop it and quit?"):
                self.stop_event.set()
                self.training_thread.join(timeout=5)
                if self.training_thread.is_alive():
                    logger.warning("Training thread did not stop in time.")
                self.master.destroy()
                logger.info("Main window destroyed after stopping training.")
            else:
                logger.info("User cancelled quit with running process.")
        else:
            logger.info("No threads running. Destroying main window.")
            self.master.destroy()
            logger.info("Main window destroyed.")
    # --- END OF on_closing ---

    # --- YOUR EXISTING CODE FOR ensure_directories_exist GOES HERE ---
    def ensure_directories_exist(self):
        log_dir = os.path.dirname(log_file_path)
        report_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Reports")
        organized_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "OrganizedFiles")
        ai_model_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ai_model") # New: AI model directory

        os.makedirs(log_dir, exist_ok=True)
        os.makedirs(report_dir, exist_ok=True)
        os.makedirs(organized_dir, exist_ok=True)
        os.makedirs(ai_model_dir, exist_ok=True) # Ensure AI model directory exists
        logger.info("Ensured log, report, organized files, and AI model directories exist.")
    # --- END OF ensure_directories_exist ---

    # --- YOUR EXISTING CODE FOR update_log_display GOES HERE ---
    def update_log_display(self):
        try:
            # Ensure log file exists before trying to read
            if not os.path.exists(log_file_path):
                with open(log_file_path, 'w') as f:
                    f.write("")

            with open(log_file_path, 'r') as f:
                content = f.read()
                self.log_text.config(state=tk.NORMAL)
                self.log_text.delete(1.0, tk.END)
                self.log_text.insert(tk.END, content)
                self.log_text.see(tk.END) # Auto-scroll to the end
                self.log_text.config(state=tk.DISABLED)
        except Exception as e:
            logger.error(f"Error updating log display: {e}")
            self.log_text.config(state=tk.NORMAL)
            self.log_text.insert(tk.END, f"\nError loading log: {e}")
            self.log_text.config(state=tk.DISABLED)
    # --- END OF update_log_display ---

    # --- YOUR EXISTING CODE FOR run_analysis GOES HERE ---
    def run_analysis(self):
        directory = self.dir_entry.get()
        if not os.path.isdir(directory):
            messagebox.showerror("Invalid Directory", "Please select a valid directory.")
            logger.warning(f"Invalid directory selected: {directory}")
            return

        self.analyzed_files_data = {} # Clear previous results
        self.duplicates_map = {} # Clear previous duplicates
        self.results_tree.delete(*self.results_tree.get_children()) # Clear treeview
        self.file_details_text.config(state=tk.NORMAL)
        self.file_details_text.delete(1.0, tk.END)
        self.file_details_text.config(state=tk.DISABLED)
        self.report_button.config(state=tk.DISABLED) # Disable report button until analysis is done
        self.train_ai_button.config(state=tk.DISABLED) # Disable train AI button during analysis
        self.analyze_button.config(state=tk.DISABLED) # Disable analyze button
        self.stop_button.config(state=tk.NORMAL) # Enable stop button

        # Store the root directory for hierarchical display later
        self.analysis_root_directory = directory

        # Reset all counts in the UI
        self.total_files_label.config(text="0")
        self.total_dirs_label.config(text="0")
        self.files_processed_label.config(text="0")
        self.dirs_processed_label.config(text="0")
        self.current_item_label.config(text="N/A")


        self.stop_event.clear() # Clear any previous stop requests
        self.update_status(f"Analyzing: {directory}")

        # Show analysis progress window
        self.show_analysis_progress_window()

        # Start analysis in a separate thread
        self.analysis_thread = threading.Thread(
            target=self.file_analyzer.run_analysis_engine,
            args=(directory, self.update_analysis_progress, self.analysis_complete)
        )
        self.analysis_thread.daemon = True # Allow application to exit even if thread is running
        self.analysis_thread.start()
        logger.info(f"Analysis started for directory: {directory}")
    # --- END OF run_analysis ---

    # --- YOUR EXISTING CODE FOR stop_analysis GOES HERE ---
    def stop_analysis(self):
        logger.info("Stop Analysis button clicked.")
        self.stop_event.set() # Signal the analysis thread to stop
        self.update_status("Stopping analysis...")
        self.stop_button.config(state=tk.DISABLED) # Disable stop button once clicked
        # The analysis_complete callback will re-enable analyze/report buttons
        logger.info("Stop event set for analysis thread.")
    # --- END OF stop_analysis ---

    # --- MODIFIED: show_analysis_progress_window to remove grab_set() and update protocol ---
    def show_analysis_progress_window(self):
        logger.debug("Showing analysis progress window.")
        # Destroy existing window if it exists
        if self.analysis_progress_window is not None:
            try: self.analysis_progress_window.destroy()
            except tk.TclError: pass

        self.analysis_progress_window = tk.Toplevel(self.master)
        self.analysis_progress_window.title("Analyzing Files...")
        self.analysis_progress_window.geometry("400x180") # Increased height for ETR
        self.analysis_progress_window.transient(self.master)
        # REMOVED: self.analysis_progress_window.grab_set() # No longer modal

        progress_frame = ttk.Frame(self.analysis_progress_window, padding="10")
        progress_frame.pack(fill="both", expand=True)

        self.analysis_status_label = ttk.Label(progress_frame, text="Starting analysis...", wraplength=380)
        self.analysis_status_label.pack(pady=(0, 5))

        self.analysis_etr_label = ttk.Label(progress_frame, text="Estimated time remaining: Calculating...", wraplength=380)
        self.analysis_etr_label.pack(pady=(0, 10))

        self.analysis_progress_bar = ttk.Progressbar(
            progress_frame,
            orient="horizontal",
            length=300,
            mode="determinate"
        )
        self.analysis_progress_bar.pack(pady=5)

        self.analysis_cancel_button = ttk.Button(
            progress_frame,
            text="Cancel Analysis",
            command=self.stop_analysis # Use the existing stop_analysis method
        )
        self.analysis_cancel_button.pack(pady=5)

        # Allow closing with the window manager's close button now
        # Call the internal _close_analysis_progress_window method
        self.analysis_progress_window.protocol("WM_DELETE_WINDOW", self._close_analysis_progress_window)
        logger.debug("Analysis progress window shown.")
    # --- END OF MODIFIED show_analysis_progress_window ---

    # --- MODIFIED: update_analysis_progress to pass and update all new counts/labels ---
    def update_analysis_progress(self, message, current_overall, total_overall, etr_string,
                                 current_item_name, files_processed_count, dirs_processed_count,
                                 total_files_count, total_dirs_count):
        logger.debug(f"Updating analysis progress: {message} ({current_overall}/{total_overall}), ETR: {etr_string}")
        self.master.after(0, self._update_analysis_progress_on_main_thread,
                          message, current_overall, total_overall, etr_string,
                          current_item_name, files_processed_count, dirs_processed_count,
                          total_files_count, total_dirs_count)

    def _update_analysis_progress_on_main_thread(self, message, current_overall, total_overall, etr_string,
                                                current_item_name, files_processed_count, dirs_processed_count,
                                                total_files_count, total_dirs_count):
        # Update progress window
        if self.analysis_progress_window and self.analysis_progress_window.winfo_exists():
            if self.analysis_status_label and self.analysis_status_label.winfo_exists():
                self.analysis_status_label.config(text=message)
            if self.analysis_etr_label and self.analysis_etr_label.winfo_exists():
                self.analysis_etr_label.config(text=f"Estimated time remaining: {etr_string}")
            if self.analysis_progress_bar and self.analysis_progress_bar.winfo_exists():
                if total_overall > 0:
                    self.analysis_progress_bar.config(mode="determinate", maximum=total_overall, value=current_overall)
                else:
                    self.analysis_progress_bar.config(mode="indeterminate")
            self.analysis_progress_window.update_idletasks() # Explicitly update idle tasks

        # Update main window counts and current item label
        self.total_files_label.config(text=str(total_files_count))
        self.total_dirs_label.config(text=str(total_dirs_count))
        self.files_processed_label.config(text=str(files_processed_count))
        self.dirs_processed_label.config(text=str(dirs_processed_count))
        self.current_item_label.config(text=current_item_name)

        # Update main window's status bar
        self.update_status(f"{message} ({current_overall}/{total_overall}, ETR: {etr_string})")
    # --- END OF MODIFIED update_analysis_progress ---

    # --- RENAMED AND MODIFIED: close_analysis_progress_window to _close_analysis_progress_window ---
    def _close_analysis_progress_window(self): # Renamed method
        logger.debug("Closing analysis progress window.")
        if self.analysis_progress_window:
            try:
                # No grab_release needed if grab_set is removed
                self.analysis_progress_window.destroy()
            except tk.TclError:
                logger.warning("Error destroying analysis progress window.")
                pass
        self.analysis_progress_window = None
        self.analysis_status_label = None
        self.analysis_etr_label = None
        self.analysis_progress_bar = None
        self.analysis_cancel_button = None
        logger.debug("Analysis progress window closed.")
    # --- END OF RENAMED AND MODIFIED _close_analysis_progress_window ---

    # --- NEW: Helper to populate treeview asynchronously and hierarchically ---
    def _populate_results_tree_async(self, analyzed_data, root_directory):
        self.results_tree.delete(*self.results_tree.get_children()) # Clear existing

        # Dictionary to store Treeview item IDs for directories
        # This allows us to easily find the parent item when inserting children
        directory_tvid_map = {}

        # Ensure the root directory itself is added as the top-level node if it's not already
        # This handles cases where the selected root is not a direct child of the drive letter.
        if root_directory not in analyzed_data:
            # Create a dummy analysis entry for the root if it wasn't explicitly analyzed
            # (e.g., if the user selected 'C:\')
            root_analysis = {
                'actual_file_path': root_directory,
                'file_type': 'Root Directory',
                'determined_purpose': 'Analysis Root',
                'confidence': 'High',
                'details': ['The root directory selected for analysis.'],
                'category': 'directory',
                'project_info': (None, None),
                'file_hash': None,
                'is_duplicate': False,
                'other_duplicates': [],
                'duplicate_group_hash': None,
                'status': 'scanned',
                'suggested_path': 'N/A',
                'is_movable': False
            }
            analyzed_data[root_directory] = root_analysis

        # Sort items to ensure parents are processed before children, and for consistent display
        # Sort by path length and then alphabetically to ensure parent directories come first
        sorted_items = sorted(analyzed_data.items(), key=lambda item: (item[0].count(os.sep), item[0]))

        # Iterate through the sorted items to build the hierarchical tree
        for file_path, analysis in sorted_items:
            item_name = os.path.basename(file_path)
            if not item_name: # Handle cases like 'C:\' or '/'
                item_name = file_path # Use full path if no basename

            parent_path = os.path.dirname(file_path)
            parent_iid = '' # Default for top-level items

            # Special handling for the actual root directory selected for analysis
            if file_path == root_directory:
                parent_iid = '' # This is the absolute top-level node in our display
            elif parent_path == root_directory:
                parent_iid = root_directory # Children of the selected root go under it
            elif parent_path in directory_tvid_map:
                parent_iid = directory_tvid_map[parent_path]
            else:
                # This case should ideally not happen if all parent directories are included
                # and sorted correctly. If it does, it means a parent wasn't added.
                # For robustness, we can add it as a top-level item if its parent isn't found.
                # However, with the current _find_files_and_dirs, all directories should be found.
                logger.warning(f"Parent {parent_path} not found in map for {file_path}. Inserting as top-level.")
                parent_iid = ''

            # Insert the item into the treeview
            # The 'text' argument is what's displayed in the first column (the hierarchical one)
            # The 'iid' is the unique identifier for the item (we use the full path)
            tvid = self.results_tree.insert(parent_iid, "end", iid=file_path, text=item_name, open=False,
                                            values=(
                                                analysis.get('actual_file_path', 'N/A'), # Re-added
                                                analysis.get('file_type', 'N/A'),
                                                analysis.get('status', 'N/A'),
                                                analysis.get('determined_purpose', 'N/A'),
                                                analysis.get('confidence', 'N/A'),
                                                analysis.get('category', 'N/A'),
                                                f"Root: {analysis.get('project_info', (None, None))[0] or 'N/A'}, Type: {analysis.get('project_info', (None, None))[1] or 'N/A'}",
                                                analysis.get('suggested_path', 'N/A'),
                                                f"{len(analysis.get('other_duplicates', []))} duplicates" if analysis.get('other_duplicates') else "None"
                                            ))

            # If it's a directory, store its tvid for its children
            if analysis.get('file_type') == 'Directory' or analysis.get('file_type') == 'Python Virtual Environment Directory' or file_path == root_directory:
                directory_tvid_map[file_path] = tvid

        logger.debug("Results treeview populated asynchronously and hierarchically.")

    # --- MODIFIED: analysis_complete to remove messagebox.showinfo and call new close method, and schedule updates ---
    def analysis_complete(self, analyzed_data, duplicates_map, status):
        logger.debug("Analysis complete handler called.")
        # Ensure the main window still exists before updating UI elements
        if not self.master.winfo_exists():
            logger.warning("Main window closed, skipping UI update in analysis_complete.")
            return

        self.analyzed_files_data = analyzed_data
        self.duplicates_map = duplicates_map

        # Close the progress window immediately
        self._close_analysis_progress_window()

        # Schedule the heavy UI updates to happen on the next idle cycle
        # Pass the root directory to populate the tree hierarchically
        self.master.after(0, self._populate_results_tree_async, analyzed_data, self.analysis_root_directory)
        self.master.after(0, self.update_log_display)

        # Update status bar and enable/disable buttons
        if status == 'completed':
            self.master.after(0, lambda: self.update_status("Analysis completed."))
            self.master.after(0, lambda: self.report_button.config(state=tk.NORMAL))
            logger.info("File analysis completed successfully.")
        elif status == 'stopped':
            self.master.after(0, lambda: self.update_status("Analysis stopped by user."))
            self.master.after(0, lambda: messagebox.showinfo("Analysis Stopped", "File analysis was stopped by the user.")) # Kept for explicit stop
            logger.info("File analysis stopped by user.")
        elif status == 'error':
            self.master.after(0, lambda: self.update_status("Analysis completed with errors. Check logs."))
            self.master.after(0, lambda: messagebox.showerror("Analysis Error", "File analysis encountered errors. Please check the log file for details.")) # Kept for explicit error
            logger.error("File analysis completed with errors.")

        self.master.after(0, lambda: self.analyze_button.config(state=tk.NORMAL)) # Re-enable analyze button
        self.master.after(0, lambda: self.stop_button.config(state=tk.DISABLED)) # Disable stop button
        self.master.after(0, lambda: self.train_ai_button.config(state=tk.NORMAL)) # Re-enable train AI button

        logger.debug("Analysis complete handler finished, UI updates scheduled.")

    # --- NEW: AI Model Training UI Methods ---

    def show_training_progress_window(self):
        logger.debug("Showing training progress window.")
        if self.training_progress_window is not None:
            try: self.training_progress_window.destroy()
            except tk.TclError: pass

        self.training_progress_window = tk.Toplevel(self.master)
        self.training_progress_window.title("Training AI Model...")
        self.training_progress_window.geometry("400x150")
        self.training_progress_window.transient(self.master)
        # No grab_set() for non-modal behavior

        progress_frame = ttk.Frame(self.training_progress_window, padding="10")
        progress_frame.pack(fill="both", expand=True)

        self.training_status_label = ttk.Label(progress_frame, text="Starting training...", wraplength=380)
        self.training_status_label.pack(pady=(0, 5))

        self.training_progress_bar = ttk.Progressbar(
            progress_frame,
            orient="horizontal",
            length=300,
            mode="determinate"
        )
        self.training_progress_bar.pack(pady=5)

        self.training_cancel_button = ttk.Button(
            progress_frame,
            text="Cancel Training",
            command=self.stop_training # New method to stop training
        )
        self.training_cancel_button.pack(pady=5)

        self.training_progress_window.protocol("WM_DELETE_WINDOW", self._close_training_progress_window)
        logger.debug("Training progress window shown.")

    def update_training_progress(self, message, current, total):
        logger.debug(f"Updating training progress: {message} ({current}/{total})")
        self.master.after(0, self._update_training_progress_on_main_thread, message, current, total)

    def _update_training_progress_on_main_thread(self, message, current, total):
        if self.training_progress_window and self.training_progress_window.winfo_exists():
            if self.training_status_label and self.training_status_label.winfo_exists():
                self.training_status_label.config(text=message)
            if self.training_progress_bar and self.training_progress_bar.winfo_exists():
                if total > 0:
                    self.training_progress_bar.config(mode="determinate", maximum=total, value=current)
                else:
                    self.training_progress_bar.config(mode="indeterminate")
            self.training_progress_window.update_idletasks()

    def _close_training_progress_window(self):
        logger.debug("Closing training progress window.")
        if self.training_progress_window:
            try:
                self.training_progress_window.destroy()
            except tk.TclError:
                logger.warning("Error destroying training progress window.")
                pass
        self.training_progress_window = None
        self.training_status_label = None
        self.training_progress_bar = None
        self.training_cancel_button = None
        logger.debug("Training progress window closed.")

    def run_model_training(self):
        logger.info("Train AI Model button clicked.")
        if self.training_thread and self.training_thread.is_alive():
            messagebox.showwarning("Training in Progress", "AI Model training is already in progress.")
            logger.warning("Training attempted while another training is in progress.")
            return

        # Check if there's enough feedback data first
        feedback_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ai_model", "feedback_data.json")
        if not os.path.exists(feedback_file) or os.path.getsize(feedback_file) == 0:
            messagebox.showinfo("No Feedback Data", "No feedback data available to train the AI model. Please analyze some files and save manual feedback first.")
            logger.warning("Training attempted with no feedback data.")
            return

        try:
            with open(feedback_file, 'r', encoding='utf-8') as f:
                feedback_data = json.load(f)
                if not feedback_data:
                    messagebox.showinfo("No Feedback Data", "No feedback data available to train the AI model. Please analyze some files and save manual feedback first.")
                    logger.warning("Training attempted with empty feedback data.")
                    return
        except json.JSONDecodeError:
            messagebox.showerror("Feedback Data Error", "Could not read feedback data. It might be corrupted. Please check 'ai_model/feedback_data.json'.")
            logger.error("Error reading feedback_data.json for training check.")
            return


        self.stop_event.clear() # Clear any previous stop requests
        self.update_status("Starting AI Model Training...")
        self.analyze_button.config(state=tk.DISABLED)
        self.report_button.config(state=tk.DISABLED)
        self.train_ai_button.config(state=tk.DISABLED) # Disable itself
        self.stop_button.config(state=tk.NORMAL) # Use stop button to cancel training

        self.show_training_progress_window()

        self.training_thread = threading.Thread(
            target=self.file_analyzer.train_model_engine,
            args=(self.update_training_progress, self.training_complete)
        )
        self.training_thread.daemon = True
        self.training_thread.start()
        logger.info("AI Model training thread started.")

    def stop_training(self):
        logger.info("Stop Training button clicked.")
        self.stop_event.set()
        self.update_status("Stopping AI Model training...")
        self.training_cancel_button.config(state=tk.DISABLED) # Disable cancel button once clicked
        logger.info("Stop event set for training thread.")

    def training_complete(self, success, error_message=None):
        logger.debug("Training complete handler called.")
        if not self.master.winfo_exists():
            logger.warning("Main window closed, skipping UI update in training_complete.")
            return

        self._close_training_progress_window()
        self.update_log_display() # Refresh logs to show training status

        if success:
            self.update_status("AI Model Training completed successfully!")
            messagebox.showinfo("Training Complete", "AI Model Training completed successfully!")
            logger.info("AI Model Training completed successfully.")
            # Re-initialize FileAnalyzer to load the newly trained model
            # This ensures the main analysis uses the latest model without restarting the app
            self.file_analyzer = FileAnalyzer(
                stop_event=self.stop_event,
                progress_callback=self.update_analysis_progress
            )
            logger.info("FileAnalyzer re-initialized to load new model.")
        else:
            self.update_status(f"AI Model Training failed: {error_message}. Check logs.")
            messagebox.showerror("Training Failed", f"AI Model Training failed: {error_message}.\nPlease check the application logs for details.")
            logger.error(f"AI Model Training failed: {error_message}.")

        self.analyze_button.config(state=tk.NORMAL)
        self.report_button.config(state=tk.NORMAL)
        self.train_ai_button.config(state=tk.NORMAL) # Re-enable itself
        self.stop_button.config(state=tk.DISABLED) # Disable stop button

        logger.debug("Training complete handler finished, UI updates scheduled.")

    # --- NEW: Export Feedback Data Method ---
    def export_feedback_data(self):
        logger.info("Export Feedback Data button clicked.")
        feedback_file_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ai_model", "feedback_data.json")

        if not os.path.exists(feedback_file_path) or os.path.getsize(feedback_file_path) == 0:
            messagebox.showinfo("No Feedback Data", "No feedback data has been recorded yet. Please analyze files and save manual feedback first.")
            logger.warning("Export attempted with no feedback data.")
            return

        # Ask user for save location for the exported JSON
        output_filename = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
            title="Export AI Feedback Data"
        )

        if output_filename:
            try:
                # Read the existing feedback data
                with open(feedback_file_path, 'r', encoding='utf-8') as f:
                    feedback_data = json.load(f)

                # Write it to the new location
                with open(output_filename, 'w', encoding='utf-8') as f:
                    json.dump(feedback_data, f, indent=4)

                messagebox.showinfo("Export Successful", f"Feedback data exported successfully to:\n{output_filename}")
                logger.info(f"Feedback data exported to: {output_filename}")

            except json.JSONDecodeError as e:
                messagebox.showerror("Export Error", f"Failed to read existing feedback data (corrupted JSON?): {e}")
                logger.error(f"Failed to read feedback_data.json for export: {e}")
            except Exception as e:
                messagebox.showerror("Export Error", f"An unexpected error occurred during export: {e}")
                logger.exception(f"Error during feedback data export to {output_filename}")
        else:
            logger.info("Feedback data export cancelled by user.")

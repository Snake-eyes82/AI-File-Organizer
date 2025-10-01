# main.py
import tkinter as tk
import logging
import os
import sys

# Set up logging for the main application
log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'logs', 'application_logs')
os.makedirs(log_dir, exist_ok=True) # Ensure log directory exists
log_file_path = os.path.join(log_dir, 'main.log') # Main application log

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file_path),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)
logger.info("Main application started.")

# Import the Application class from ui_manager
from ui_manager import Application

def main():
    logger.info("Executing main application block.")
    root = tk.Tk()
    app = Application(master=root)
    # CORRECTED: Pack the Application frame into the root window
    app.pack(fill="both", expand=True) # Make the Application frame fill the root window

    logger.info("Starting Tkinter main loop.")
    root.mainloop()
    logger.info("Tkinter main loop finished. Application exiting.")

if __name__ == "__main__":
    main()
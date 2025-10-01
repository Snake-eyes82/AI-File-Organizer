# file_analyzer.py
import os
import logging
import hashlib
import json
import yaml
import ast
from bs4 import BeautifulSoup
import chardet # For detecting file encoding
import time # For ETR calculation
import sys # For logging to console

# Import necessary scikit-learn modules (install with: pip install scikit-learn)
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression # Example classifier
from sklearn.model_selection import train_test_split # For splitting data
from sklearn.metrics import classification_report # For model evaluation
import joblib # For saving/loading models

# --- Setup logging ---
# Define log directory and file path
log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'logs', 'application_logs')
os.makedirs(log_dir, exist_ok=True) # Ensure log directory exists
log_file_path = os.path.join(log_dir, 'file_analyzer.log') # Specific log for file_analyzer
model_training_log_path = os.path.join(log_dir, 'model_training.log') # Specific log for model training

# Get the logger instance first
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO) # Set default level for this logger

# Prevent adding duplicate handlers if the module is reloaded (e.g., in a development environment)
# Check if handlers are already configured to avoid duplicate log messages
if not logger.handlers:
    # Create file handler for general application logs
    file_handler = logging.FileHandler(log_file_path)
    file_handler.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))
    logger.addHandler(file_handler)

    # Create a separate file handler for model training logs
    model_training_handler = logging.FileHandler(model_training_log_path)
    model_training_handler.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))
    # Assign a specific name to this handler so we can retrieve its logger later
    model_training_logger = logging.getLogger('model_training')
    model_training_logger.addHandler(model_training_handler)
    model_training_logger.setLevel(logging.INFO)


    # Create stream handler (for console output) - common for all loggers
    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))
    logger.addHandler(stream_handler)
    model_training_logger.addHandler(stream_handler) # Also add stream handler to model training logger

logger.info("File Analyzer module loaded and logging configured.")
logger.info(f"Application logs are being written to: {log_file_path}")
logger.info(f"Model training logs are being written to: {model_training_log_path}")


class FileAnalyzer:
    def __init__(self, stop_event, progress_callback, project_root=None):
        self.stop_event = stop_event
        self.progress_callback = progress_callback
        self.project_root = project_root
        self.total_items_to_process = 0 # Total files + directories found for overall progress
        self.processed_items_count = 0 # Count of items processed for overall progress
        self.start_time = time.time()

        # New counters for detailed progress
        self.total_files_found = 0
        self.total_dirs_found = 0
        self.files_processed_in_analysis = 0
        self.dirs_processed_in_analysis = 0

        # --- AI/ML Model Loading ---
        self.vectorizer = None # Placeholder for TF-IDF vectorizer
        self.classifier = None # Placeholder for ML classifier
        self._load_ai_model() # Attempt to load the model on initialization

    def _load_ai_model(self):
        """
        Loads the pre-trained AI model and vectorizer.
        Prioritizes loading real models; falls back to dummy if not found or on error.
        """
        model_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ai_model')
        os.makedirs(model_dir, exist_ok=True) # Ensure ai_model directory exists

        model_path = os.path.join(model_dir, 'file_classifier_model.pkl')
        vectorizer_path = os.path.join(model_dir, 'tfidf_vectorizer.pkl')

        try:
            if os.path.exists(model_path) and os.path.exists(vectorizer_path):
                 self.classifier = joblib.load(model_path)
                 self.vectorizer = joblib.load(vectorizer_path)
                 logger.info("Successfully loaded trained AI model and vectorizer.")
            else:
                 logger.warning("Trained AI model or vectorizer not found. Using dummy model.")
                 self._create_dummy_model()

        except Exception as e:
            logger.error(f"Error loading trained AI model: {e}. Falling back to dummy model.")
            self._create_dummy_model() # Fallback to dummy model on error

    def _create_dummy_model(self):
        """
        Creates simple dummy models for demonstration purposes.
        """
        logger.info("Creating dummy AI model and vectorizer.")
        class DummyVectorizer:
            def transform(self, raw_documents):
                # Ensure it returns a consistent shape, e.g., a sparse matrix like TF-IDF
                # For a dummy, a simple array or list of lists is fine.
                # If the classifier expects sparse, this needs to be csr_matrix.
                from scipy.sparse import csr_matrix
                return csr_matrix([[0.0] * 10]) # Dummy feature vector of size 10
            def fit_transform(self, raw_documents):
                return self.transform(raw_documents)

        class DummyClassifier:
            def predict(self, X):
                # Predicts a default category
                return ['other'] # Changed from dummy_category to a more common one

            def fit(self, X, y):
                # Dummy fit method
                pass

        self.vectorizer = DummyVectorizer()
        self.classifier = DummyClassifier()
        logger.info("Dummy AI model and vectorizer created.")


    def _get_file_type(self, item_path, item_type):
        """Determines a more descriptive file/item type based on extension or type."""
        if item_type == 'directory':
            if os.path.basename(item_path).lower() == '.venv':
                return 'Python Virtual Environment Directory'
            return 'Directory'

        # For files
        extension_map = {
            '.py': 'Python Script',
            '.js': 'JavaScript File',
            '.html': 'HTML Document',
            '.css': 'CSS Stylesheet',
            '.java': 'Java Source Code',
            '.cpp': 'C++ Source Code',
            '.c': 'C Source Code',
            '.h': 'C/C++ Header',
            '.txt': 'Text Document',
            '.md': 'Markdown Document',
            '.pdf': 'PDF Document',
            '.doc': 'Word Document (Legacy)',
            '.docx': 'Word Document',
            '.xls': 'Excel Spreadsheet (Legacy)',
            '.xlsx': 'Excel Spreadsheet',
            '.ppt': 'PowerPoint Presentation (Legacy)',
            '.pptx': 'PowerPoint Presentation',
            '.jpg': 'JPEG Image',
            '.jpeg': 'JPEG Image',
            '.png': 'PNG Image',
            '.gif': 'GIF Image',
            '.bmp': 'BMP Image',
            '.zip': 'ZIP Archive',
            '.rar': 'RAR Archive',
            '.tar': 'TAR Archive',
            '.gz': 'GZ Archive',
            '.7z': '7z Archive',
            '.exe': 'Executable File',
            '.dll': 'Dynamic Link Library',
            '.ini': 'Configuration File',
            '.cfg': 'Configuration File',
            '.conf': 'Configuration File',
            '.log': 'Log File',
            '.json': 'JSON Data File',
            '.xml': 'XML Data File',
            '.yaml': 'YAML Data File',
            '.yml': 'YAML Data File',
            '.mp3': 'MP3 Audio',
            '.wav': 'WAV Audio',
            '.mp4': 'MP4 Video',
            '.avi': 'AVI Video',
            # Add more as needed
        }
        file_extension = os.path.splitext(item_path)[1].lower()
        return extension_map.get(file_extension, 'Unknown File Type')


    def _analyze_item(self, item_path, item_type, parent_dir_name):
        """
        Analyzes a single file or directory to determine its purpose, category, etc.
        Now takes parent_dir_name for contextual analysis.
        """
        if self.stop_event.is_set():
            logger.info(f"--- STOP DETECTED IN _analyze_item for {item_path} ---")
            return {'status': 'stopped'}

        logger.info(f"Analyzing {item_type}: {item_path} (Parent: {parent_dir_name})")
        analysis_result = {
            'actual_file_path': item_path,
            'file_type': self._get_file_type(item_path, item_type),
            'determined_purpose': 'Unknown',
            'confidence': 'Low',
            'details': [],
            'category': 'Uncategorized',
            'project_info': (None, None),
            'file_hash': None, # Only files will have a hash
            'is_duplicate': False,
            'other_duplicates': [],
            'duplicate_group_hash': None,
            'status': 'analyzing',
            'suggested_path': 'OrganizedFiles/Uncategorized/' + os.path.basename(item_path),
            'is_movable': True
        }

        try:
            if item_type == 'directory':
                if os.path.basename(item_path).lower() == '.venv':
                    logger.info(f"Identified .venv directory: {item_path}. Marking as system environment.")
                    analysis_result['determined_purpose'] = 'Python Virtual Environment'
                    analysis_result['confidence'] = 'High'
                    analysis_result['category'] = 'environment'
                    analysis_result['details'].append("Identified as a Python virtual environment directory.")
                    analysis_result['suggested_path'] = 'OrganizedFiles/System/Environments/' + os.path.basename(item_path)
                    analysis_result['is_movable'] = False
                    analysis_result['status'] = 'scanned'
                else:
                    # Generic directory handling
                    analysis_result['determined_purpose'] = 'General Directory'
                    analysis_result['confidence'] = 'Medium'
                    analysis_result['category'] = 'directory'
                    analysis_result['details'].append("Identified as a general directory.")
                    analysis_result['suggested_path'] = 'OrganizedFiles/Directories/' + os.path.basename(item_path)
                    analysis_result['is_movable'] = True
                    analysis_result['status'] = 'scanned'
                return analysis_result # Early exit for directories

            # --- File-specific analysis below ---
            file_size = os.path.getsize(item_path)
            analysis_result['details'].append(f"File size: {file_size} bytes.")

            content = None
            is_text_file = False
            try:
                with open(item_path, 'rb') as f:
                    raw_data = f.read(1024)
                    result = chardet.detect(raw_data)
                    encoding = result['encoding'] if result['confidence'] > 0.8 else 'utf-8'

                with open(item_path, 'r', encoding=encoding, errors='ignore') as f:
                    content = f.read()
                    is_text_file = True
                    analysis_result['details'].append(f"{len(content.splitlines())} lines.")
                    analysis_result['details'].append("Contains text content.")

            except Exception as e:
                logger.warning(f"Could not read content for {item_path}. Categorized as binary or unreadable. Error: {e}")
                analysis_result['determined_purpose'] = 'Unreadable or Binary File'
                analysis_result['confidence'] = 'Medium'
                analysis_result['category'] = 'binary_or_unreadable'
                analysis_result['details'].append(f"Could not read file content (likely binary or permission issue). Error: {e}")
                analysis_result['status'] = 'skipped'
                analysis_result['is_movable'] = False
                return analysis_result


            # --- AI/ML Integration for Text Files ---
            if is_text_file and content and self.classifier and self.vectorizer:
                try:
                    # Combine content with parent directory name for richer features
                    ai_input_text = f"Parent_Dir:{parent_dir_name} " + content
                    logger.debug(f"Analyzing text content with AI for: {item_path}")
                    file_features = self.vectorizer.transform([ai_input_text])
                    predicted_category = self.classifier.predict(file_features)[0]
                    logger.debug(f"AI predicted category: {predicted_category}")

                    analysis_result['category'] = predicted_category
                    analysis_result['determined_purpose'] = f"AI Determined: {predicted_category}"
                    analysis_result['confidence'] = 'High'
                    analysis_result['details'].append(f"AI determined category: {predicted_category}")

                    # Refine suggested path based on AI prediction
                    if predicted_category == 'python_code':
                        analysis_result['suggested_path'] = 'OrganizedFiles/Code/Python/' + os.path.basename(item_path)
                    elif predicted_category == 'document':
                         analysis_result['suggested_path'] = 'OrganizedFiles/Documents/' + os.path.basename(item_path)
                    elif predicted_category == 'web_asset':
                         analysis_result['suggested_path'] = 'OrganizedFiles/WebAssets/' + os.path.basename(item_path)
                    elif predicted_category == 'image':
                         analysis_result['suggested_path'] = 'OrganizedFiles/Images/' + os.path.basename(item_path)
                    elif predicted_category == 'configuration':
                         analysis_result['suggested_path'] = 'OrganizedFiles/Config/' + os.path.basename(item_path)
                    elif predicted_category == 'log':
                         analysis_result['suggested_path'] = 'OrganizedFiles/Logs/' + os.path.basename(item_path)
                    # Add more conditions for other categories as needed

                except Exception as e:
                    logger.error(f"Error during AI analysis for {item_path}: {e}")
                    analysis_result['details'].append(f"Error during AI analysis: {e}")


            # --- Heuristic Analysis (Fallback/Complementary & Contextual) ---
            if analysis_result.get('status') != 'skipped':
                file_extension = os.path.splitext(item_path)[1].lower()

                # Apply more specific heuristics if AI prediction is generic or missing
                if not self.classifier or not self.vectorizer or analysis_result['category'] in ['Uncategorized', 'dummy_category', 'other']:
                    logger.debug(f"Using heuristic analysis for: {item_path} (Parent: {parent_dir_name})")

                    # Heuristics based on extension and parent directory
                    if file_extension == '.py':
                        if parent_dir_name.lower() in ['migrations', 'models', 'views', 'urls', 'forms', 'admin']:
                            analysis_result['determined_purpose'] = f'Django {parent_dir_name.capitalize()} File'
                            analysis_result['category'] = 'python_django'
                            analysis_result['confidence'] = 'High'
                            analysis_result['suggested_path'] = f'OrganizedFiles/Code/Python/Django/{parent_dir_name.capitalize()}/' + os.path.basename(item_path)
                        elif parent_dir_name.lower() == 'scripts':
                            analysis_result['determined_purpose'] = 'Python Script'
                            analysis_result['category'] = 'python_script'
                            analysis_result['confidence'] = 'Medium'
                            analysis_result['suggested_path'] = 'OrganizedFiles/Code/Python/Scripts/' + os.path.basename(item_path)
                        elif parent_dir_name.lower() == 'tests':
                            analysis_result['determined_purpose'] = 'Python Test File'
                            analysis_result['category'] = 'python_test'
                            analysis_result['confidence'] = 'Medium'
                            analysis_result['suggested_path'] = 'OrganizedFiles/Code/Python/Tests/' + os.path.basename(item_path)
                        else:
                            analysis_result['determined_purpose'] = 'Python Code File'
                            analysis_result['category'] = 'python_code'
                            analysis_result['confidence'] = 'Medium'
                            analysis_result['suggested_path'] = 'OrganizedFiles/Code/Python/' + os.path.basename(item_path)
                        analysis_result['details'].append(f"Identified as Python code based on extension '{file_extension}' and parent '{parent_dir_name}'.")

                    elif file_extension in ['.js', '.jsx', '.ts', '.tsx']:
                        if parent_dir_name.lower() in ['components', 'hooks', 'utils', 'pages', 'src']:
                            analysis_result['determined_purpose'] = f'React/JS {parent_dir_name.capitalize()} Component'
                            analysis_result['category'] = 'javascript_react'
                            analysis_result['confidence'] = 'High'
                            analysis_result['suggested_path'] = f'OrganizedFiles/Code/JavaScript/React/{parent_dir_name.capitalize()}/' + os.path.basename(item_path)
                        else:
                            analysis_result['determined_purpose'] = 'JavaScript Code File'
                            analysis_result['category'] = 'javascript_code'
                            analysis_result['confidence'] = 'Medium'
                            analysis_result['suggested_path'] = 'OrganizedFiles/Code/JavaScript/' + os.path.basename(item_path)
                        analysis_result['details'].append(f"Identified as JavaScript/TypeScript code based on extension '{file_extension}' and parent '{parent_dir_name}'.")

                    elif file_extension in ['.html', '.css', '.scss', '.less']:
                        if parent_dir_name.lower() in ['templates', 'static', 'public', 'views']:
                            analysis_result['determined_purpose'] = f'Web {parent_dir_name.capitalize()} Asset'
                            analysis_result['category'] = 'web_asset'
                            analysis_result['confidence'] = 'High'
                            analysis_result['suggested_path'] = f'OrganizedFiles/WebAssets/{parent_dir_name.capitalize()}/' + os.path.basename(item_path)
                        else:
                            analysis_result['determined_purpose'] = 'Web Document/Stylesheet'
                            analysis_result['category'] = 'web_asset'
                            analysis_result['confidence'] = 'Medium'
                            analysis_result['suggested_path'] = 'OrganizedFiles/WebAssets/' + os.path.basename(item_path)
                        analysis_result['details'].append(f"Identified as web asset based on extension '{file_extension}' and parent '{parent_dir_name}'.")

                    elif file_extension in ['.json', '.xml', '.yaml', '.yml']:
                        if parent_dir_name.lower() in ['config', 'data', 'schemas']:
                            analysis_result['determined_purpose'] = f'Configuration/Data {parent_dir_name.capitalize()} File'
                            analysis_result['category'] = 'configuration'
                            analysis_result['confidence'] = 'High'
                            analysis_result['suggested_path'] = f'OrganizedFiles/Config/{parent_dir_name.capitalize()}/' + os.path.basename(item_path)
                        else:
                            analysis_result['determined_purpose'] = 'Data/Config File'
                            analysis_result['category'] = 'configuration'
                            analysis_result['confidence'] = 'Medium'
                            analysis_result['suggested_path'] = 'OrganizedFiles/Config/' + os.path.basename(item_path)
                        analysis_result['details'].append(f"Identified as data/config file based on extension '{file_extension}' and parent '{parent_dir_name}'.")

                    elif file_extension in ['.log']:
                        analysis_result['determined_purpose'] = 'Log File'
                        analysis_result['category'] = 'log'
                        analysis_result['confidence'] = 'Medium'
                        analysis_result['suggested_path'] = 'OrganizedFiles/Logs/' + os.path.basename(item_path)
                        analysis_result['details'].append(f"Identified as log file based on extension '{file_extension}'.")

                    elif file_extension in ['.doc', '.docx', '.pdf', '.txt', '.xlsx', '.pptx']:
                        analysis_result['determined_purpose'] = 'Document'
                        analysis_result['category'] = 'document'
                        analysis_result['confidence'] = 'Medium'
                        analysis_result['details'].append(f"Identified as document based on extension '{file_extension}'.")
                        analysis_result['suggested_path'] = 'OrganizedFiles/Documents/' + os.path.basename(item_path)

                    elif file_extension in ['.jpg', '.png', '.gif', '.bmp', '.svg']:
                        analysis_result['determined_purpose'] = 'Image File'
                        analysis_result['category'] = 'image'
                        analysis_result['confidence'] = 'Medium'
                        analysis_result['details'].append(f"Identified as image based on extension '{file_extension}'.")
                        analysis_result['suggested_path'] = 'OrganizedFiles/Images/' + os.path.basename(item_path)

                    elif file_extension in ['.zip', '.rar', '.tar', '.gz', '.7z']:
                        analysis_result['determined_purpose'] = 'Archive File'
                        analysis_result['category'] = 'archive'
                        analysis_result['confidence'] = 'Medium'
                        analysis_result['suggested_path'] = 'OrganizedFiles/Archives/' + os.path.basename(item_path)
                        analysis_result['details'].append(f"Identified as archive based on extension '{file_extension}'.")

                    elif file_extension in ['.exe', '.dll', '.msi']:
                        analysis_result['determined_purpose'] = 'Executable/Binary File'
                        analysis_result['category'] = 'executable'
                        analysis_result['confidence'] = 'Medium'
                        analysis_result['suggested_path'] = 'OrganizedFiles/Executables/' + os.path.basename(item_path)
                        analysis_result['is_movable'] = False # Often not movable
                        analysis_result['details'].append(f"Identified as executable/binary based on extension '{file_extension}'.")


            # Project Info Detection
            if self.project_root and item_path.startswith(self.project_root):
                analysis_result['project_info'] = (os.path.basename(self.project_root), 'Detected Project')
                analysis_result['details'].append(f"Belongs to project: {os.path.basename(self.project_root)}")
            else:
                analysis_result['details'].append("Does not belong to a detected project.")
                logger.debug(f"Item {item_path} does not belong to a detected project.")


            # --- File Hashing for Duplicates (only for files) ---
            if item_type == 'file':
                if content:
                     analysis_result['file_hash'] = hashlib.sha256(content.encode('utf-8', errors='ignore')).hexdigest()
                else:
                     try:
                          with open(item_path, 'rb') as f:
                               chunk = f.read(4096)
                               analysis_result['file_hash'] = hashlib.sha256(chunk).hexdigest()
                     except Exception as e:
                          logger.warning(f"Could not hash item {item_path}: {e}")
                          analysis_result['file_hash'] = None


            analysis_result['status'] = 'scanned'

        except Exception as e:
            logger.exception(f"An error occurred during analysis of {item_path}")
            analysis_result['status'] = 'error'
            analysis_result['determined_purpose'] = 'Analysis Failed'
            analysis_result['confidence'] = 'Low'
            analysis_result['details'].append(f"Analysis failed: {e}")
            analysis_result['is_movable'] = False

        logger.debug(f"Final analysis result for {item_path}: {analysis_result}")
        return analysis_result

    def _find_files_and_dirs(self, directory):
        """
        Recursively finds all files and specific directories in the given directory,
        skipping specified temporary/environment directories for *file analysis*.
        Returns a tuple: (list of (path, type, parent_dir_name) tuples, total_file_count, total_dir_count).
        """
        found_items = [] # Will store (path, 'file'/'directory', parent_dir_name)
        file_count = 0
        dir_count = 0

        # Directories to skip *descending into* for file analysis
        skip_descent_dirs = ['__pycache__', '.git', '.idea', 'node_modules']
        # Directories to *include* as items themselves for analysis (e.g., .venv)
        include_as_item_dirs = ['.venv']

        for root, dirs, files in os.walk(directory):
            # Determine parent directory name for current root
            parent_of_current_root = os.path.basename(os.path.dirname(root))
            if root == directory: # For the very top-level directory selected
                parent_of_current_root = "ROOT"

            # Process directories in the current level before modifying `dirs` for os.walk
            # Iterate over a copy because we modify `dirs`
            current_level_dirs = list(dirs)
            for d in current_level_dirs:
                dir_path = os.path.join(root, d)

                # Determine the parent directory name for this specific directory 'd'
                dir_parent_name = os.path.basename(root)
                if root == directory:
                    dir_parent_name = "ROOT" # Special case for top-level directories

                if d.lower() in include_as_item_dirs:
                    found_items.append((dir_path, 'directory', dir_parent_name))
                    dir_count += 1
                    # If we explicitly analyze the .venv directory, we should still skip its contents
                    # from being processed as individual files by the main loop.
                    # Remove it from `dirs` to prevent os.walk from descending into it for *file* collection.
                    if d in dirs: # Check if it's still in `dirs` before removing
                        dirs.remove(d)
                elif d.lower() in skip_descent_dirs:
                    # Skip descending into other general skip directories
                    if d in dirs: # Check if it's still in `dirs` before removing
                        dirs.remove(d)
                else:
                    # For other regular directories that we want to analyze as items
                    found_items.append((dir_path, 'directory', dir_parent_name))
                    dir_count += 1


            if self.stop_event.is_set():
                logger.info("Item discovery stopped by user.")
                return [], 0, 0

            # Add files from the current directory (after skipping unwanted subdirectories)
            for file in files:
                file_path = os.path.join(root, file)
                # Determine the parent directory name for this specific file
                file_parent_name = os.path.basename(root)
                if root == directory:
                    file_parent_name = "ROOT" # Special case for files directly in the selected root

                found_items.append((file_path, 'file', file_parent_name))
                file_count += 1

        logger.info(f"Found {len(found_items)} items ({file_count} files, {dir_count} directories) in {directory}.")
        return found_items, file_count, dir_count

    def _analyze_items_in_thread(self, items_to_analyze, analyzed_data, file_hashes):
        """Analyzes items (files/dirs) and populates data structures in a separate thread."""
        for i, (item_path, item_type, parent_dir_name) in enumerate(items_to_analyze):
            if self.stop_event.is_set():
                logger.info(f"Analysis thread stopped by user at item {i+1}/{len(items_to_analyze)}.")
                break

            analysis_result = self._analyze_item(item_path, item_type, parent_dir_name)
            analyzed_data[item_path] = analysis_result # Key by path

            if item_type == 'file' and analysis_result['file_hash']: # Only files will have a hash
                file_hashes.setdefault(analysis_result['file_hash'], []).append(item_path)

            # Update detailed counters
            if item_type == 'file':
                self.files_processed_in_analysis += 1
            elif item_type == 'directory':
                self.dirs_processed_in_analysis += 1

            # Update overall progress counter
            self.processed_items_count += 1

            etr_string = self._calculate_etr()
            # Pass all relevant progress info to the UI callback
            self.progress_callback(
                f"Analyzing: {os.path.basename(item_path)}",
                self.processed_items_count,
                self.total_items_to_process,
                etr_string,
                os.path.basename(item_path), # Current item name
                self.files_processed_in_analysis,
                self.dirs_processed_in_analysis,
                self.total_files_found,
                self.total_dirs_found
            )

        logger.info("Item analysis thread finished.")

    def _check_for_duplicates(self, file_hashes, analyzed_data):
        """Identifies duplicate files based on their hash."""
        # Reset processed_items_count and total_items_to_process for this phase's progress
        # Note: self.total_files_found and self.total_dirs_found remain static from discovery phase
        self.processed_items_count = 0
        self.total_items_to_process = len(file_hashes) # Total unique hashes/groups to check

        duplicates_map = {}
        for i, (file_hash, paths) in enumerate(file_hashes.items()):
            if self.stop_event.is_set():
                logger.info("Duplicate checking stopped by user.")
                return {}

            self.processed_items_count = i + 1 # Increment for this phase's progress
            etr_string = self._calculate_etr()
            self.progress_callback(
                f"Checking duplicates: Group {self.processed_items_count}/{self.total_items_to_process}",
                self.processed_items_count, # Current progress for THIS phase
                self.total_items_to_process, # Total for THIS phase
                etr_string,
                "N/A", # No specific item name for duplicate groups
                self.files_processed_in_analysis, # Keep these static from analysis phase
                self.dirs_processed_in_analysis, # Keep these static from analysis phase
                self.total_files_found,
                self.total_dirs_found
            )

            if len(paths) > 1:
                duplicates_map[file_hash] = paths
                for path in paths:
                    if path in analyzed_data:
                        analyzed_data[path]['is_duplicate'] = True
                        analyzed_data[path]['duplicate_group_hash'] = file_hash
                        analyzed_data[path]['other_duplicates'] = [p for p in paths if p != path]
        logger.info(f"Found {len(duplicates_map)} duplicate groups.")
        return duplicates_map

    def _calculate_etr(self):
        """Calculates and returns the Estimated Time Remaining string."""
        elapsed_time = time.time() - self.start_time
        etr_string = "Calculating..."
        if self.processed_items_count > 0 and elapsed_time > 0 and self.total_items_to_process > 0:
            items_per_second = self.processed_items_count / elapsed_time
            remaining_items = self.total_items_to_process - self.processed_items_count
            if items_per_second > 0 and remaining_items > 0:
                etr_seconds = remaining_items / items_per_second
                minutes = int(etr_seconds // 60)
                seconds = int(etr_seconds % 60)
                if minutes > 0:
                    etr_string = f"{minutes}m {seconds}s"
                else:
                    etr_string = f"{seconds}s"
            elif remaining_items == 0:
                etr_string = "Complete"
        elif self.total_items_to_process == 0:
             etr_string = "N/A"
        return etr_string

    def run_analysis_engine(self, directory, analysis_progress_callback, analysis_complete_callback):
        """
        Main entry point for running the file analysis.
        This method is called from the UI thread and runs in a separate thread.
        """
        logger.info(f"Starting analysis engine for directory: {directory}")
        analyzed_data = {}
        file_hashes = {} # Only stores hashes for files
        duplicates_map = {}
        analysis_status = 'completed'

        # Reset all counters for a new analysis run
        self.start_time = time.time()
        self.total_items_to_process = 0
        self.processed_items_count = 0
        self.total_files_found = 0
        self.total_dirs_found = 0
        self.files_processed_in_analysis = 0
        self.dirs_processed_in_analysis = 0

        try:
            # Step 1: Find all files and relevant directories
            # Initial progress update for file finding
            analysis_progress_callback(
                "Finding files and directories...",
                0, 0, "Calculating...",
                "N/A", # Current item name
                0, 0, # Files/dirs processed
                0, 0 # Total files/dirs (will be updated after finding)
            )
            all_items, self.total_files_found, self.total_dirs_found = self._find_files_and_dirs(directory)
            self.total_items_to_process = len(all_items)
            logger.info(f"Analysis engine found {self.total_items_to_process} items.")

            if self.stop_event.is_set():
                analysis_status = 'stopped'
                logger.info("Analysis engine stopped during item discovery.")
                return

            # Update progress with initial counts after discovery
            analysis_progress_callback(
                f"Analyzing {self.total_items_to_process} items...",
                0, self.total_items_to_process, self._calculate_etr(),
                "N/A", # No current item yet
                0, 0, # Processed files/dirs
                self.total_files_found, self.total_dirs_found # Total files/dirs
            )

            # Step 2: Analyze items
            # _analyze_items_in_thread will manage self.processed_items_count, self.files_processed_in_analysis, self.dirs_processed_in_analysis
            self._analyze_items_in_thread(all_items, analyzed_data, file_hashes)

            if self.stop_event.is_set():
                analysis_status = 'stopped'
                logger.info("Analysis engine stopped during item analysis.")
                return

            # Step 3: Check for duplicates (only applies to files)
            # _check_for_duplicates will manage its own processed_items_count and total_items_to_process for its phase
            analysis_progress_callback(
                "Starting duplicate check...",
                0, 0, "Calculating...",
                "N/A", # No current item for this phase
                self.files_processed_in_analysis, self.dirs_processed_in_analysis, # Keep these static from analysis phase
                self.total_files_found, self.total_dirs_found # Keep these static from discovery phase
            )
            duplicates_map = self._check_for_duplicates(file_hashes, analyzed_data)
            logger.info("Analysis engine finished duplicate checking.")

        except Exception as e:
            logger.exception(f"An unexpected error occurred in run_analysis_engine: {e}")
            analysis_status = 'error'
        finally:
            analysis_complete_callback(analyzed_data, duplicates_map, analysis_status)
            logger.info("Analysis engine finished.")

    def train_model_engine(self, training_progress_callback, training_complete_callback):
        """
        Trains a new AI model using collected feedback data and saves it.
        This method runs in a separate thread and reports progress via callbacks.
        """
        model_training_logger = logging.getLogger('model_training')
        model_training_logger.info("AI Model Training engine started.")
        training_status = 'completed'
        error_message = None

        try:
            feedback_file_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ai_model', 'feedback_data.json')

            training_progress_callback("Loading feedback data...", 0, 4, "N/A")
            feedback_data = self._load_feedback_data_for_training(feedback_file_path)

            if not feedback_data:
                model_training_logger.warning("No feedback data available for training. Skipping model training.")
                training_complete_callback(False, "No feedback data for training.")
                return

            documents = []
            labels = []

            training_progress_callback("Extracting content from feedback...", 1, 4, "N/A")
            # Process each feedback entry
            for i, entry in enumerate(feedback_data):
                if self.stop_event.is_set():
                    training_status = 'stopped'
                    model_training_logger.info("Model training stopped by user during content extraction.")
                    training_complete_callback(False, "Training stopped by user.")
                    return # Exit early if stopped
                file_path = entry.get('file_path')
                manual_category = entry.get('manual_category')

                if not file_path or not manual_category:
                    model_training_logger.warning(f"Skipping incomplete feedback entry: {entry}")
                    continue

                # Pass manual_category to extract_content for specific handling
                content = self._extract_content_for_training(file_path, manual_category)

                if content:
                    documents.append(content)
                    labels.append(manual_category)
                else:
                    model_training_logger.warning(f"Could not extract content for {file_path}. Skipping this entry for training.")

            if not documents:
                model_training_logger.warning("No valid documents extracted for training. Skipping model training.")
                training_complete_callback(False, "No valid documents extracted for training.")
                return

            model_training_logger.info(f"Prepared {len(documents)} documents for training.")

            training_progress_callback("Vectorizing text data...", 2, 4, "N/A")
            # Convert text documents to TF-IDF features
            vectorizer = TfidfVectorizer(max_features=5000, stop_words='english')
            X = vectorizer.fit_transform(documents)
            y = labels

            # Check if there's enough data for a meaningful split
            if len(documents) < 2 or len(set(labels)) < 2:
                model_training_logger.warning("Not enough diverse data for train/test split. Training on all available data.")
                X_train, y_train = X, y
                X_test, y_test = [], [] # Empty test sets
            else:
                # Split data into training and testing sets
                # Removed stratify=labels to prevent ValueError with single-sample classes
                X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
                model_training_logger.info(f"Data split: {len(X_train)} training samples, {len(X_test)} testing samples.")

            if self.stop_event.is_set():
                training_status = 'stopped'
                model_training_logger.info("Model training stopped by user after vectorization.")
                training_complete_callback(False, "Training stopped by user.")
                return

            training_progress_callback("Training classifier...", 3, 4, "N/A")
            # Train a Logistic Regression classifier
            classifier = LogisticRegression(max_iter=1000)
            classifier.fit(X_train, y_train)
            model_training_logger.info("Model training complete.")

            # Evaluate the model (only if test data exists)
            if X_test and y_test:
                y_pred = classifier.predict(X_test)
                report = classification_report(y_test, y_pred, zero_division=0)
                model_training_logger.info(f"Classification Report:\n{report}")
            else:
                model_training_logger.info("Skipping model evaluation due to insufficient test data.")

            if self.stop_event.is_set():
                training_status = 'stopped'
                model_training_logger.info("Model training stopped by user after training.")
                training_complete_callback(False, "Training stopped by user.")
                return

            training_progress_callback("Saving model...", 4, 4, "N/A")
            # Save the trained model and vectorizer
            model_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ai_model')
            os.makedirs(model_dir, exist_ok=True) # Ensure directory exists

            model_path = os.path.join(model_dir, 'file_classifier_model.pkl')
            vectorizer_path = os.path.join(model_dir, 'tfidf_vectorizer.pkl')

            joblib.dump(classifier, model_path)
            joblib.dump(vectorizer, vectorizer_path)
            model_training_logger.info(f"Trained model saved to: {model_path}")
            model_training_logger.info(f"TF-IDF vectorizer saved to: {vectorizer_path}")

            # After successful training, reload the model into the current FileAnalyzer instance
            self.classifier = classifier
            self.vectorizer = vectorizer
            model_training_logger.info("Newly trained model loaded into current FileAnalyzer instance.")

        except Exception as e:
            model_training_logger.exception(f"An error occurred during model training: {e}")
            training_status = 'error'
            error_message = str(e)
        finally:
            training_complete_callback(training_status == 'completed', error_message)
            model_training_logger.info("AI Model Training engine finished.")

    def _load_feedback_data_for_training(self, file_path):
        """Helper to load feedback data for the training engine."""
        model_training_logger = logging.getLogger('model_training')
        if not os.path.exists(file_path):
            model_training_logger.warning(f"Feedback data file not found: {file_path}. Returning empty list.")
            return []
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                model_training_logger.info(f"Loaded {len(data)} feedback entries from {file_path}.")
                return data
        except json.JSONDecodeError as e:
            model_training_logger.error(f"Error decoding JSON from {file_path}: {e}. Returning empty list.")
            return []
        except Exception as e:
            model_training_logger.error(f"An unexpected error occurred while loading feedback data for training: {e}. Returning empty list.")
            return []

    def _extract_content_for_training(self, file_path, manual_category):
        """
        Extracts relevant content from a file based on its determined category for training.
        This is crucial for the AI model to learn from the actual content.
        Now includes parent directory name as a feature.
        """
        model_training_logger = logging.getLogger('model_training')
        if not os.path.exists(file_path):
            model_training_logger.warning(f"File not found for content extraction: {file_path}. Skipping.")
            return None

        # Get parent directory name for contextual feature
        parent_dir_name = os.path.basename(os.path.dirname(file_path))
        if not parent_dir_name: # Handle root directory case
            parent_dir_name = "ROOT_DIR"

        # For directories, we don't extract content, but use their path as a "document"
        if os.path.isdir(file_path):
            # For directories like .venv, the path itself is the most relevant feature
            return f"DIRECTORY_PATH: {file_path} PARENT_DIR:{parent_dir_name} CATEGORY:{manual_category}"

        try:
            # Attempt to read as text first, with encoding detection
            with open(file_path, 'rb') as f:
                raw_data = f.read(1024) # Read a chunk to detect encoding
                detection = chardet.detect(raw_data)
                encoding = detection['encoding'] if detection['confidence'] > 0.8 else 'utf-8'

            with open(file_path, 'r', encoding=encoding, errors='ignore') as f:
                content = f.read()

            # Initialize content_features with parent directory name
            content_features = [f"PARENT_DIR:{parent_dir_name}"]

            # Specific content extraction based on category or extension
            file_extension = os.path.splitext(file_path)[1].lower()

            if manual_category == 'python_code' or file_extension == '.py':
                try:
                    # Parse Python code to extract meaningful elements (function names, class names, imports)
                    tree = ast.parse(content)
                    for node in ast.walk(tree):
                        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                            content_features.append(f"FUNC_CLASS_NAME:{node.name}")
                        elif isinstance(node, ast.Import):
                            for n in node.names:
                                content_features.append(f"IMPORT:{n.name}")
                        elif isinstance(node, ast.ImportFrom):
                            content_features.append(f"FROM_IMPORT:{node.module}")
                    content_features.append(content) # Include full content
                except SyntaxError:
                    model_training_logger.warning(f"Syntax error in Python file {file_path}. Using full content.")
                    content_features.append(content)
                except Exception as e:
                    model_training_logger.warning(f"Error parsing Python file {file_path}: {e}. Using full content.")
                    content_features.append(content)
            elif manual_category == 'html_document' or file_extension in ['.html', '.htm']:
                soup = BeautifulSoup(content, 'html.parser')
                # Extract text from common tags, ignore script/style
                for script_or_style in soup(['script', 'style']):
                    script_or_style.decompose()
                content_features.append(soup.get_text(separator=' ', strip=True))
            elif manual_category == 'json' or file_extension == '.json':
                try:
                    json_obj = json.loads(content)
                    # Convert JSON to a string representation that captures keys/structure
                    content_features.append(json.dumps(json_obj, sort_keys=True))
                except json.JSONDecodeError:
                    model_training_logger.warning(f"Invalid JSON in {file_path}. Using raw content.")
                    content_features.append(content)
            elif manual_category == 'yaml' or file_extension in ['.yaml', '.yml']:
                try:
                    yaml_obj = yaml.safe_load(content)
                    # Convert YAML to a string representation
                    content_features.append(json.dumps(yaml_obj, sort_keys=True)) # Convert to JSON string for consistent representation
                except yaml.YAMLError:
                    model_training_logger.warning(f"Invalid YAML in {file_path}. Using raw content.")
                    content_features.append(content)
            elif manual_category == 'text_document' or file_extension == '.txt':
                content_features.append(content)
            elif manual_category == 'log' or file_extension == '.log':
                content_features.append(content) # Log files are usually plain text
            elif manual_category == 'configuration' or file_extension in ['.ini', '.cfg', '.conf']:
                content_features.append(content) # Configuration files are usually plain text
            elif manual_category == 'markdown' or file_extension == '.md':
                content_features.append(content) # Markdown is plain text

            # For other file types (images, audio, video, archives, executables, binary_or_unreadable),
            # their content isn't directly meaningful for text-based classification.
            # We use their file path, extension, and parent directory as features.
            if manual_category in ['image', 'audio', 'video', 'archive', 'executable', 'binary_or_unreadable']:
                return f"FILE_PATH_ONLY: {file_path} EXTENSION:{file_extension} PARENT_DIR:{parent_dir_name}"

            # Default fallback for any other text-based file
            return " ".join(content_features)

        except Exception as e:
            model_training_logger.error(f"Error reading or extracting content from {file_path}: {e}. Returning None.")
            return None

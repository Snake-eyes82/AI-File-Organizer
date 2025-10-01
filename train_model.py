# train_models.py
import os
import json
import logging
import sys
import chardet
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report
import joblib

# Setup logging for the training script
log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'logs', 'application_logs')
os.makedirs(log_dir, exist_ok=True)
log_file_path = os.path.join(log_dir, 'train_model.log')

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file_path),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)
logger.info("AI Model Training script started.")

def train_ai_model():
    """
    Trains a TF-IDF vectorizer and a Logistic Regression classifier
    using data from feedback_data.json.
    Saves the trained models to the ai_model directory.
    """
    feedback_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ai_model', 'feedback_data.json')
    model_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ai_model')
    os.makedirs(model_dir, exist_ok=True) # Ensure ai_model directory exists

    model_path = os.path.join(model_dir, 'file_classifier_model.pkl')
    vectorizer_path = os.path.join(model_dir, 'tfidf_vectorizer.pkl')

    if not os.path.exists(feedback_file):
        logger.error(f"Feedback data file not found: {feedback_file}. Please collect data using the UI first.")
        print("\nERROR: Feedback data file not found. Please run the main application, analyze files, and use the 'Save Feedback' button to generate data.")
        return

    try:
        with open(feedback_file, 'r', encoding='utf-8') as f:
            feedback_data = json.load(f)
        logger.info(f"Loaded {len(feedback_data)} feedback entries from {feedback_file}.")
    except json.JSONDecodeError as e:
        logger.error(f"Error reading feedback data from {feedback_file}: {e}. Please check the file for corruption.")
        print(f"\nERROR: Could not read feedback data. Check {feedback_file} for JSON errors.")
        return
    except Exception as e:
        logger.error(f"An unexpected error occurred while loading feedback data: {e}")
        print(f"\nERROR: An unexpected error occurred while loading feedback data: {e}")
        return

    if not feedback_data:
        logger.warning("No feedback data found. Cannot train model.")
        print("\nWARNING: No feedback data found. Please collect data using the UI first.")
        return

    # Prepare data for training
    documents = []
    labels = []
    for entry in feedback_data:
        file_path = entry.get('file_path')
        manual_category = entry.get('manual_category')
        manual_purpose = entry.get('manual_purpose')

        if not file_path or not manual_category:
            logger.warning(f"Skipping entry due to missing file_path or manual_category: {entry}")
            continue

        try:
            # Read file content for feature extraction
            # Use chardet for robust encoding detection
            with open(file_path, 'rb') as f:
                raw_data = f.read()
            result = chardet.detect(raw_data)
            encoding = result['encoding'] if result['confidence'] > 0.8 else 'utf-8'

            with open(file_path, 'r', encoding=encoding, errors='ignore') as f:
                content = f.read()

            # Combine content and purpose for a richer document representation
            # This helps the model learn from both file content and your descriptive purpose
            full_document = content + " " + (manual_purpose if manual_purpose else "")
            documents.append(full_document)
            labels.append(manual_category)
        except FileNotFoundError:
            logger.warning(f"File not found, skipping training for: {file_path}")
        except Exception as e:
            logger.error(f"Error reading file content for {file_path}: {e}")
            continue

    if not documents:
        logger.warning("No valid documents found for training after filtering. Cannot train model.")
        print("\nWARNING: No valid documents found for training. Ensure files exist and are readable.")
        return

    logger.info(f"Prepared {len(documents)} documents for training.")

    # Split data into training and testing sets
    X_train, X_test, y_train, y_test = train_test_split(documents, labels, test_size=0.2, random_state=42, stratify=labels)
    logger.info(f"Training data size: {len(X_train)}, Test data size: {len(X_test)}")

    # 1. Train TF-IDF Vectorizer
    vectorizer = TfidfVectorizer(max_features=5000, stop_words='english') # Limit features for simplicity
    X_train_tfidf = vectorizer.fit_transform(X_train)
    logger.info("TF-IDF Vectorizer trained.")

    # 2. Train Classifier
    classifier = LogisticRegression(max_iter=1000) # Increase max_iter for convergence
    classifier.fit(X_train_tfidf, y_train)
    logger.info("Logistic Regression Classifier trained.")

    # Evaluate the model
    if X_test:
        X_test_tfidf = vectorizer.transform(X_test)
        y_pred = classifier.predict(X_test_tfidf)
        logger.info("\n--- Model Evaluation Report ---")
        logger.info(f"\n{classification_report(y_test, y_pred)}")
        print("\n--- Model Evaluation Report ---")
        print(classification_report(y_test, y_pred))
    else:
        logger.warning("No test data available for evaluation.")
        print("\nWARNING: No test data available for evaluation.")

    # Save the trained models
    try:
        joblib.dump(vectorizer, vectorizer_path)
        joblib.dump(classifier, model_path)
        logger.info(f"Trained vectorizer saved to: {vectorizer_path}")
        logger.info(f"Trained classifier saved to: {model_path}")
        print(f"\nSUCCESS: AI model and vectorizer saved to '{model_dir}'")
    except Exception as e:
        logger.error(f"Error saving trained models: {e}")
        print(f"\nERROR: Failed to save trained models: {e}")

if __name__ == "__main__":
    train_ai_model()
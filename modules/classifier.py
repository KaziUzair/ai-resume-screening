
from pathlib import Path
import joblib

BASE_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = BASE_DIR / "models" / "talentiq_resume_classifier.pkl"

_classifier_bundle = None


def load_classifier():
    """Load the trained TalentIQ resume classifier."""
    global _classifier_bundle

    if _classifier_bundle is None:
        if not MODEL_PATH.exists():
            raise FileNotFoundError(
                f"Trained model not found: {MODEL_PATH}"
            )

        _classifier_bundle = joblib.load(MODEL_PATH)

    return _classifier_bundle


def classify_resume(resume_text, skills=""):
    """
    Predict the resume's job category.

    Returns the predicted category and model name.
    This is a category prediction, not a job suitability score.
    """
    if not isinstance(resume_text, str) or not resume_text.strip():
        raise ValueError("Resume text cannot be empty.")

    if not isinstance(skills, str):
        skills = str(skills)

    combined_text = (
        resume_text.strip() + " " + skills.strip()
    )

    bundle = load_classifier()
    model = bundle["model"]

    prediction = model.predict([combined_text])[0]

    return {
        "predicted_category": prediction,
        "model_name": bundle["model_name"]
    }

import os
class Config:
    SECRET_KEY = os.environ.get("FLASK_SECRET", "dev-secret")
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", "sqlite:///instance/marks.db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), "uploads")
    MAX_CONTENT_LENGTH = 20 * 1024 * 1024
os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)
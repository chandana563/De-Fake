import os
from datetime import datetime
from flask import Flask, render_template, request, jsonify, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_bcrypt import Bcrypt
from backend.predict import predict_image

app = Flask(
    __name__,
    template_folder="frontend",
    static_folder="frontend"
)

app.config['SECRET_KEY'] = 'super-secret-key-for-college-project'
# Use PostgreSQL if DATABASE_URL exists, otherwise fallback to local SQLite
# Render sets DATABASE_URL automatically when a Postgres DB is attached!
db_url = os.environ.get('DATABASE_URL', 'sqlite:///database.db')
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql://", 1)
app.config['SQLALCHEMY_DATABASE_URI'] = db_url
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'info'

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ==========================================================
# DATABASE MODELS
# ==========================================================
class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(20), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(60), nullable=False)
    predictions = db.relationship('Prediction', backref='author', lazy=True)

class Prediction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(100), nullable=False)
    result = db.Column(db.String(20), nullable=False)
    confidence = db.Column(db.String(20), nullable=False)
    date_posted = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Create database tables if they don't exist
with app.app_context():
    db.create_all()

# ==========================================================
# ROUTES
# ==========================================================

@app.route("/")
def home():
    if not current_user.is_authenticated:
        return redirect(url_for('login'))
    return render_template("index.html")

@app.route("/detect")
@login_required
def detect():
    return render_template("detect.html")

@app.route("/register", methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('home'))
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        
        # Check if user exists
        if User.query.filter_by(email=email).first() or User.query.filter_by(username=username).first():
            return jsonify({"error": "User or Email already exists"})
            
        hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
        user = User(username=username, email=email, password=hashed_password)
        db.session.add(user)
        db.session.commit()
        login_user(user)
        return redirect(url_for('dashboard'))
    return render_template("register.html")

@app.route("/login", methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('home'))
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        user = User.query.filter_by(email=email).first()
        if user and bcrypt.check_password_hash(user.password, password):
            login_user(user)
            return redirect(url_for('dashboard'))
        else:
            return render_template("login.html", error="Login Unsuccessful. Please check email and password.")
    return render_template("login.html")

@app.route("/logout")
def logout():
    logout_user()
    return redirect(url_for('home'))

@app.route("/dashboard")
@login_required
def dashboard():
    # Fetch all predictions for the current user, newest first
    user_predictions = Prediction.query.filter_by(author=current_user).order_by(Prediction.date_posted.desc()).all()
    total_predictions = len(user_predictions)
    fakes_detected = sum(1 for p in user_predictions if p.result == 'FAKE')
    return render_template("dashboard.html", predictions=user_predictions, total=total_predictions, fakes=fakes_detected)


# ==========================================================
# API ROUTE: /predict
# ==========================================================
@app.route("/predict", methods=["POST"])
def predict():
    if "image" not in request.files:
        return jsonify({"error": "No image uploaded"})

    file = request.files["image"]
    if file.filename == "":
        return jsonify({"error": "No image selected"})

    filepath = os.path.join(UPLOAD_FOLDER, file.filename)
    file.save(filepath)

    result, confidence, heatmap_b64, embedding_b64, inference_time = predict_image(filepath)

    # Save to database if user is logged in
    if current_user.is_authenticated:
        prediction_record = Prediction(
            filename=file.filename,
            result=result,
            confidence=confidence,
            author=current_user
        )
        db.session.add(prediction_record)
        db.session.commit()

    return jsonify({
        "prediction": result,
        "confidence": confidence,
        "heatmap": heatmap_b64,
        "embedding": embedding_b64,
        "inference_time": inference_time
    })

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=7860, debug=False)
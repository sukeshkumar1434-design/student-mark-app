import os
from flask import Flask, render_template, request, redirect, url_for, flash, send_file
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, login_user, login_required, logout_user, current_user, UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import pandas as pd
from config import Config

app = Flask(__name__, instance_relative_config=True)
app.config.from_object(Config)

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "admin_login"

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Student(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    register_no = db.Column(db.String(20), unique=True, nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    department = db.Column(db.String(50), nullable=False)
    batch = db.Column(db.String(10), nullable=False)
    results = db.relationship("Result", backref="student", lazy=True)

class Subject(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    credits = db.Column(db.Float, nullable=True)
    results = db.relationship("Result", backref="subject", lazy=True)

class Exam(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    semester = db.Column(db.Integer, nullable=True)
    batch = db.Column(db.String(10), nullable=True)
    results = db.relationship("Result", backref="exam", lazy=True)

class Result(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student.id"), nullable=False)
    subject_id = db.Column(db.Integer, db.ForeignKey("subject.id"), nullable=False)
    exam_id = db.Column(db.Integer, db.ForeignKey("exam.id"), nullable=False)
    max_marks = db.Column(db.Float, nullable=False, default=100.0)
    marks_obtained = db.Column(db.Float, nullable=False)
    grade = db.Column(db.String(5), nullable=True)
    status = db.Column(db.String(10), nullable=True)

def grade_from_marks(marks, max_marks=100):
    if max_marks <= 0:
        return "NA"
    pct = (marks / max_marks) * 100.0
    if pct >= 90: return "O"
    if pct >= 80: return "A+"
    if pct >= 70: return "A"
    if pct >= 60: return "B+"
    if pct >= 50: return "B"
    if pct >= 40: return "C"
    return "F"

def status_from_grade(grade):
    return "Pass" if grade != "F" and grade != "NA" else "Fail"

def gpa_from_results(results):
    grade_points_map = {"O":10, "A+":9, "A":8, "B+":7, "B":6, "C":5, "F":0}
    total_points, total_credits = 0.0, 0.0
    count = 0
    for r in results:
        gp = grade_points_map.get(r.grade, 0)
        credits = r.subject.credits if r.subject and r.subject.credits else 1.0
        total_points += gp * credits
        total_credits += credits
        count += 1
    if total_credits > 0:
        return round(total_points / total_credits, 2)
    if count > 0:
        return round(total_points / count, 2)
    return None

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

@app.before_first_request
def setup_db():
    db.create_all()
    from os import getenv
    username = getenv("ADMIN_USERNAME", "admin")
    password = getenv("ADMIN_PASSWORD", "admin123")
    if not User.query.filter_by(username=username).first():
        u = User(username=username)
        u.set_password(password)
        db.session.add(u)
        db.session.commit()

@app.get("/")
def index():
    exams = [e.name for e in Exam.query.order_by(Exam.name).all()]
    return render_template("index.html", exams=exams)

@app.get("/result")
def result():
    reg = request.args.get("reg", "").strip()
    exam_name = request.args.get("exam", "").strip()
    if not reg:
        flash("Please enter Register Number.", "warning")
        return redirect(url_for("index"))
    student = Student.query.filter_by(register_no=reg).first()
    if not student:
        flash("Register number not found.", "danger")
        return redirect(url_for("index"))
    query = Result.query.join(Exam).filter(Result.student_id == student.id)
    if exam_name:
        query = query.filter(Exam.name == exam_name)
    results = query.join(Subject).add_entity(Subject).add_entity(Exam).all()
    grouped = {}
    for r, s, e in results:
        key = e.name
        grouped.setdefault(key, {"exam": e, "rows": [], "total":0, "outof":0})
        grouped[key]["rows"].append((r, s))
        grouped[key]["total"] += r.marks_obtained
        grouped[key]["outof"] += r.max_marks
    exams_blocks = []
    for k, v in grouped.items():
        gpa = gpa_from_results([rs[0] for rs in v["rows"]])
        exams_blocks.append({
            "exam": v["exam"].name,
            "semester": v["exam"].semester,
            "batch": v["exam"].batch,
            "rows": v["rows"],
            "total": v["total"],
            "outof": v["outof"],
            "gpa": gpa
        })
    return render_template("result.html", student=student, exams_blocks=exams_blocks, exam_filter=exam_name)

@app.get("/admin/login")
def admin_login():
    return render_template("admin_login.html")

@app.post("/admin/login")
def admin_login_post():
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    user = User.query.filter_by(username=username).first()
    if user and user.check_password(password):
        login_user(user)
        return redirect(url_for("admin_dashboard"))
    flash("Invalid credentials", "danger")
    return redirect(url_for("admin_login"))

@app.get("/admin/logout")
@login_required
def admin_logout():
    logout_user()
    return redirect(url_for("index"))

@app.get("/admin")
@login_required
def admin_dashboard():
    total_students = Student.query.count()
    total_subjects = Subject.query.count()
    total_exams = Exam.query.count()
    total_results = Result.query.count()
    latest_exams = Exam.query.order_by(Exam.id.desc()).limit(5).all()
    return render_template("admin_dashboard.html",
                           total_students=total_students,
                           total_subjects=total_subjects,
                           total_exams=total_exams,
                           total_results=total_results,
                           latest_exams=latest_exams)

@app.get("/admin/add-student")
@login_required
def admin_add_student():
    return render_template("add_student.html")

@app.post("/admin/add-student")
@login_required
def admin_add_student_post():
    register_no = request.form.get("register_no", "").strip()
    name = request.form.get("name", "").strip()
    department = request.form.get("department", "").strip()
    batch = request.form.get("batch", "").strip()
    if not (register_no and name and department and batch):
        flash("All fields are required.", "warning")
        return redirect(url_for("admin_add_student"))
    if Student.query.filter_by(register_no=register_no).first():
        flash("Register number already exists.", "danger")
        return redirect(url_for("admin_add_student"))
    s = Student(register_no=register_no, name=name, department=department, batch=batch)
    db.session.add(s)
    db.session.commit()
    flash("Student added.", "success")
    return redirect(url_for("admin_dashboard"))

@app.get("/admin/upload")
@login_required
def admin_upload():
    return render_template("upload.html")

@app.get("/admin/template")
@login_required
def download_template():
    path = os.path.join(os.path.dirname(__file__), "sample_data", "sample_marks.csv")
    return send_file(path, as_attachment=True)

@app.post("/admin/upload")
@login_required
def admin_upload_post():
    file = request.files.get("file")
    semester = request.form.get("semester", "").strip()
    if not file:
        flash("Please choose a file.", "warning")
        return redirect(url_for("admin_upload"))
    filename = secure_filename(file.filename)
    path = os.path.join(app.config.get("UPLOAD_FOLDER", "uploads"), filename)
    file.save(path)
    try:
        if filename.lower().endswith(".xlsx"):
            df = pd.read_excel(path)
        else:
            df = pd.read_csv(path)
    except Exception as e:
        flash(f"Failed to read file: {e}", "danger")
        return redirect(url_for("admin_upload"))
    colmap = {c.lower(): c for c in df.columns}
    required = {"register_no","name","department","batch","semester","exam","subject_code","subject_name","max_marks","marks_obtained"}
    missing = required - set(colmap.keys())
    if missing:
        flash("Missing columns: " + ", ".join(sorted(missing)), "danger")
        return redirect(url_for("admin_upload"))
    def getv(row, key):
        return row[colmap[key]]
    added = 0
    for _, row in df.iterrows():
        try:
            reg = str(getv(row, "register_no")).strip()
            name = str(getv(row, "name")).strip()
            dept = str(getv(row, "department")).strip()
            batch = str(getv(row, "batch")).strip()
            sem = int(getv(row, "semester")) if semester == "" else int(semester)
            exam_name = str(getv(row, "exam")).strip()
            sub_code = str(getv(row, "subject_code")).strip()
            sub_name = str(getv(row, "subject_name")).strip()
            max_marks = float(getv(row, "max_marks"))
            marks_obtained = float(getv(row, "marks_obtained"))
            credits = None
            if "credits" in colmap:
                try:
                    credits = float(getv(row, "credits"))
                except Exception:
                    credits = None
            student = Student.query.filter_by(register_no=reg).first()
            if not student:
                student = Student(register_no=reg, name=name, department=dept, batch=batch)
                db.session.add(student)
            subject = Subject.query.filter_by(code=sub_code, name=sub_name).first()
            if not subject:
                subject = Subject(code=sub_code, name=sub_name, credits=credits)
                db.session.add(subject)
            else:
                if credits and not subject.credits:
                    subject.credits = credits
            exam = Exam.query.filter_by(name=exam_name, semester=sem, batch=batch).first()
            if not exam:
                exam = Exam(name=exam_name, semester=sem, batch=batch)
                db.session.add(exam)
            db.session.flush()
            grade = grade_from_marks(marks_obtained, max_marks)
            status = status_from_grade(grade)
            existing = Result.query.filter_by(student_id=student.id, subject_id=subject.id, exam_id=exam.id).first()
            if existing:
                existing.max_marks = max_marks
                existing.marks_obtained = marks_obtained
                existing.grade = grade
                existing.status = status
            else:
                result = Result(student_id=student.id, subject_id=subject.id, exam_id=exam.id,
                                max_marks=max_marks, marks_obtained=marks_obtained, grade=grade, status=status)
                db.session.add(result)
            added += 1
        except Exception as e:
            print("Row error:", e)
            continue
    db.session.commit()
    flash(f"Processed {added} rows.", "success")
    return redirect(url_for("admin_dashboard"))

if __name__ == "__main__":
    app.run(debug=True)
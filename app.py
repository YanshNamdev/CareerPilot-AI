
from flask import Flask, render_template, request
from werkzeug.utils import secure_filename
import os
import re
import uuid
import pymupdf
from auth import auth_bp
from docx import Document
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

app = Flask(__name__)
app.secret_key = "careerpilot-change-this-secret-key"

UPLOAD_FOLDER = "uploads"
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

SKILLS = [
    "python", "java", "javascript", "html", "css", "sql",
    "flask", "django", "react", "node.js", "machine learning",
    "data analysis", "pandas", "numpy", "scikit-learn",
    "git", "excel", "communication", "problem solving",
    "api", "mongodb", "mysql", "c++", "aws", "docker"
]

HEADINGS = [
    "education", "experience", "work experience",
    "projects", "skills", "certifications", "summary"
]

ACTION_VERBS = [
    "developed", "created", "built", "managed", "designed",
    "implemented", "improved", "analyzed", "worked", "led"
]


# Extract text from PDF or DOCX
def extract_resume_text(path):
    text = ""

    if path.lower().endswith(".pdf"):
        with pymupdf.open(path) as pdf:
            for page in pdf:
                text += page.get_text() + "\n"

    elif path.lower().endswith(".docx"):
        doc = Document(path)
        text = " ".join(p.text for p in doc.paragraphs)

    return text


# Find skills in text
def find_skills(text):
    text = text.lower()

    return sorted(set(
        skill for skill in SKILLS
        if re.search(
            r"(?<!\w)" + re.escape(skill) + r"(?!\w)",
            text
        )
    ))


# Calculate resume and job similarity
def calculate_match(resume, job):
    if not resume.strip() or not job.strip():
        return 0

    vectorizer = TfidfVectorizer(stop_words="english")
    vectors = vectorizer.fit_transform([resume, job])

    score = cosine_similarity(
        vectors[0:1], vectors[1:2]
    )[0][0]

    return round(score * 100)


# Calculate estimated ATS score
def calculate_ats_score(text, matched, required):
    lower_text = text.lower()
    score = 0
    checks = []

    # Contact information
    has_email = bool(
        re.search(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b", text)
    )

    has_phone = bool(
        re.search(r"(?:\+?\d[\d\s()-]{8,}\d)", text)
    )

    contact_points = (
        (10 if has_email else 0) +
        (10 if has_phone else 0)
    )

    score += contact_points

    checks.append({
        "name": "Contact information",
        "status": "Good" if contact_points == 20 else "Needs improvement",
        "detail": "Email and phone number found."
        if contact_points == 20
        else "Add a clear email address and phone number."
    })

    # Resume sections
    found_headings = [
        heading for heading in HEADINGS
        if heading in lower_text
    ]

    heading_points = min(len(found_headings) * 4, 20)
    score += heading_points

    checks.append({
        "name": "Resume sections",
        "status": "Good" if heading_points >= 16 else "Needs improvement",
        "detail": f"{len(found_headings)} common resume sections detected."
    })

    # Resume length
    word_count = len(text.split())

    if 250 <= word_count <= 1000:
        length_points = 15
    elif word_count >= 100:
        length_points = 8
    else:
        length_points = 3

    score += length_points

    checks.append({
        "name": "Resume length",
        "status": "Good" if length_points == 15 else "Review",
        "detail": f"Approximately {word_count} words detected."
    })

    # Job keyword match
    if required:
        keyword_points = round(
            (len(matched) / len(required)) * 25
        )
    else:
        keyword_points = 15

    score += keyword_points

    checks.append({
        "name": "Job keyword match",
        "status": "Good" if keyword_points >= 18 else "Needs improvement",
        "detail": f"{len(matched)} of {len(required)} required skills matched."
    })

    # Action verbs
    action_count = sum(
        1 for verb in ACTION_VERBS
        if verb in lower_text
    )

    action_points = min(action_count * 2, 10)
    score += action_points

    checks.append({
        "name": "Action words",
        "status": "Good" if action_points >= 6 else "Review",
        "detail": f"{action_count} useful action words detected."
    })

    # Accepted file format
    score += 10

    checks.append({
        "name": "File format",
        "status": "Good",
        "detail": "PDF/DOCX format accepted by this analyzer."
    })

    return min(score, 100), checks


# Generate interview questions
def generate_questions(job_title, skills):
    questions = [
        f"Tell me about yourself as a {job_title}.",
        f"Why do you want to work as a {job_title}?",
        "Explain one project you have completed.",
        "What are your biggest strengths?",
        "How do you solve a difficult problem?"
    ]

    for skill in skills[:3]:
        questions.append(
            f"What do you know about {skill}?"
        )

    return questions


# Generate personalized career roadmap
def generate_roadmap(job_title, missing):
    roadmap = []

    if missing:
        for skill in missing:
            roadmap.append({
                "title": f"Learn {skill.title()}",
                "description": (
                    f"Study the basics of {skill} "
                    "and practise with small exercises."
                )
            })
    else:
        roadmap.append({
            "title": "Strengthen your skills",
            "description": (
                "Build practical projects using the "
                "skills listed in the job description."
            )
        })

    roadmap.extend([
        {
            "title": "Build a practical project",
            "description": (
                f"Create one project related to {job_title} "
                "and upload it to GitHub."
            )
        },
        {
            "title": "Prepare your resume",
            "description": (
                "Add genuine skills, project details "
                "and measurable achievements."
            )
        },
        {
            "title": "Practise interviews",
            "description": (
                "Practise technical questions and "
                "explain your projects clearly."
            )
        }
    ])

    return roadmap


# Dashboard
app.register_blueprint(auth_bp)
@app.route("/")
def home():
    return render_template("index.html")


# Resume analysis
@app.route("/analyze", methods=["POST"])
def analyze():

    file = request.files.get("resume")
    job_title = request.form.get("job_title", "").strip()
    job_description = request.form.get(
        "job_description", ""
    ).strip()

    if not file or not file.filename:
        return "Please upload your resume."

    if not job_title or not job_description:
        return "Please fill all job details."

    filename = secure_filename(file.filename)
    extension = os.path.splitext(filename)[1].lower()

    if extension not in [".pdf", ".docx"]:
        return "Only PDF and DOCX files are allowed."

    if not filename:
        return "Invalid filename."

    unique_filename = str(uuid.uuid4()) + extension

    path = os.path.join(
        app.config["UPLOAD_FOLDER"],
        unique_filename
    )

    file.save(path)

    try:
        resume_text = extract_resume_text(path)

        if not resume_text.strip():
            return (
                "Resume text could not be extracted. "
                "Try another file."
            )

        # Skill analysis
        resume_skills = find_skills(resume_text)
        required_skills = find_skills(job_description)

        matched = [
            skill for skill in required_skills
            if skill in resume_skills
        ]

        missing = [
            skill for skill in required_skills
            if skill not in resume_skills
        ]

        # Scores
        match_score = calculate_match(
            resume_text,
            job_description
        )

        ats_score, ats_checks = calculate_ats_score(
            resume_text,
            matched,
            required_skills
        )

        # Interview questions
        questions = generate_questions(
            job_title,
            required_skills
        )

        # Career roadmap
        roadmap = generate_roadmap(
            job_title,
            missing
        )

        # Recommendations
        recommendations = []

        if not missing:
            recommendations.append(
                "Your resume includes all detected job skills."
            )
        else:
            recommendations.append(
                "If you genuinely know them, add these "
                "missing skills to your resume: "
                + ", ".join(missing)
            )

        if not re.search(
            r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b",
            resume_text
        ):
            recommendations.append(
                "Add a professional email address."
            )

        if not re.search(
            r"(?:\+?\d[\d\s()-]{8,}\d)",
            resume_text
        ):
            recommendations.append(
                "Add your contact phone number."
            )

        if len(resume_text.split()) < 250:
            recommendations.append(
                "Consider adding relevant projects and experience."
            )

        return render_template(
            "result.html",
            score=match_score,
            ats_score=ats_score,
            ats_checks=ats_checks,
            matched=matched,
            missing=missing,
            questions=questions,
            recommendations=recommendations,
            roadmap=roadmap,
            job_title=job_title
        )

    finally:
        if os.path.exists(path):
            os.remove(path)


# File size error
@app.errorhandler(413)
def file_too_large(error):
    return "File too large. Maximum size is 5 MB.", 413


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)


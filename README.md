# AI CV Generator & Resume Builder
Programming for AI, final term project.

## Run
Windows: install Python 3.8+ (3.8.10 on Windows 7), then double-click `run.bat`. The first run needs internet (libraries and dataset).
To make `dist/CVBuilder.exe`, run `run.bat` once, then double-click `build_exe.bat`.

Manual:
    python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
    pip install -r requirements.txt -r requirements-extra.txt
    python app.py                                        # open http://127.0.0.1:5000
    python dataset/analyze.py                            # optional: dataset skill suggestions
    pytest tests

Environment variables are read from the shell (`.env.example` lists them; the file is not loaded automatically).

## Features
Signup/login with hashed passwords, private CVs, duplicate versions, autosave, completion bar, three templates,
live preview, multi-page PDF, summary/bullet/grammar/skill/missing-section suggestions.

## Architecture
Browser (`templates/index.html`, plain JavaScript) -> Flask REST API (`app.py`) -> SQLite via SQLAlchemy.
Tables: `user`, `cv` (sections stored as JSON in `cv.data`).

## Libraries
Flask (API), Flask-Login (sessions), Flask-SQLAlchemy (ORM), Werkzeug (hashing), ReportLab (PDF),
pandas and datasets (analysis), pytest (tests).

## Dataset
[uhfew/resumes](https://huggingface.co/datasets/uhfew/resumes): MIT license, about 4.82k rows, one train split, tagged synthetic and real-world.
Fields: personal_info, experience, education, skills, projects, certifications, publications, internships,
achievements, workshops, teaching_experience. `analyze.py` drops personal_info, ignores placeholder values
("Unknown", "Not Provided") and counts skills per job title. Add its printed size, types and samples here.

## Testing
`tests/test_app.py`: five fictional profiles (suggestions, three templates, PDF export) and access control.

## Limitations
- Without an API key, suggestions are simple rules, not a language model.
- PDF fonts cover Latin characters only (no Urdu).
- The preview is one continuous page; page breaks appear in the PDF.
- No DOCX export. No React, Tailwind or Scikit-learn.

## Screenshots
Add after running.

import io, os, re, sys, json, secrets, webbrowser, threading, urllib.request
from datetime import datetime, timezone
from xml.sax.saxutils import escape
from flask import Flask, request, jsonify, send_file, render_template, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, KeepInFrame
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.pagesizes import A4

HERE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))  # bundled files
HOME = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else HERE  # saved data
def dataset_file(name):
    try:
        with open(os.path.join(HERE, "dataset", name), encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError): return {}
app = Flask(__name__, template_folder=os.path.join(HERE, "templates"), instance_path=os.path.join(HOME, "instance"))
app.config.update(SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_hex(32),
    SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", "sqlite:///cv.db"),
    SESSION_COOKIE_SAMESITE="Lax", MAX_CONTENT_LENGTH=200_000)
db = SQLAlchemy(app)
login = LoginManager(app)

def now(): return datetime.now(timezone.utc)
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    created_at = db.Column(db.DateTime, default=now)
class CV(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    title = db.Column(db.String(100), default="My CV")
    target_role = db.Column(db.String(80), default="Software Developer")
    template_name = db.Column(db.String(20), default="modern")
    color = db.Column(db.String(7), default="#3b3486")
    data = db.Column(db.JSON, default=dict)
    created_at = db.Column(db.DateTime, default=now)
    updated_at = db.Column(db.DateTime, default=now, onupdate=now)
    def out(self):
        return {**{k: getattr(self, k) for k in ("id","title","target_role","template_name","color","data")}, "updated_at": self.updated_at.isoformat()}

@login.user_loader
def load_user(i): return db.session.get(User, int(i))
@login.unauthorized_handler
def unauth(): return jsonify(error="Please log in."), 401
@app.before_request
def json_only():  # blocks cross-site form posts
    if request.method in ("POST","PUT","DELETE") and not request.is_json: abort(415)
def body():
    d = request.get_json(silent=True)
    return d if isinstance(d, dict) else {}
def fail(msg, code=400): return jsonify(error=msg), code

@app.get("/")
def index(): return render_template("index.html")

@app.post("/api/signup")
def signup():
    d = body()
    name, email, pw = str(d.get("name","")).strip(), str(d.get("email","")).strip().lower(), str(d.get("password",""))
    if not name: return fail("Enter your name.")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email): return fail("Enter a valid email address.")
    if len(pw) < 8 or not re.search(r"\d", pw) or not re.search(r"[A-Za-z]", pw):
        return fail("Use at least 8 characters with a letter and a number.")
    if User.query.filter_by(email=email).first(): return fail("That email is already registered.")
    u = User(name=name[:80], email=email[:120], password_hash=generate_password_hash(pw))
    db.session.add(u); db.session.commit(); login_user(u)
    return jsonify(name=u.name)
@app.post("/api/login")
def do_login():
    d = body(); u = User.query.filter_by(email=str(d.get("email","")).strip().lower()).first()
    if not u or not check_password_hash(u.password_hash, str(d.get("password",""))): return fail("Email or password is incorrect.", 401)
    login_user(u); return jsonify(name=u.name)
@app.post("/api/logout")
def logout(): logout_user(); return jsonify(ok=True)
@app.get("/api/me")
@login_required
def me(): return jsonify(name=current_user.name, email=current_user.email)

def mine(i): return CV.query.filter_by(id=i, user_id=current_user.id).first_or_404()
def apply(cv, d):
    for k, n in (("title",100),("target_role",80)):
        if k in d: setattr(cv, k, str(d[k])[:n])
    if d.get("template_name") in ("modern","classic","creative"): cv.template_name = d["template_name"]
    if re.fullmatch(r"#[0-9a-fA-F]{6}", str(d.get("color",""))): cv.color = d["color"]
    if isinstance(d.get("data"), dict): cv.data = d["data"]

@app.route("/api/cvs", methods=["GET","POST"])
@login_required
def cvs():
    if request.method == "GET":
        return jsonify([c.out() for c in CV.query.filter_by(user_id=current_user.id).order_by(CV.updated_at.desc())])
    cv = CV(user_id=current_user.id, data={}); apply(cv, body()); db.session.add(cv); db.session.commit()
    return jsonify(cv.out()), 201
@app.route("/api/cvs/<int:i>", methods=["PUT","DELETE"])
@login_required
def one(i):
    cv = mine(i)
    if request.method == "DELETE": db.session.delete(cv)
    else: apply(cv, body())
    db.session.commit()
    return jsonify(ok=True)

@app.get("/api/dataset")
@login_required
def dataset_info():
    return jsonify(source="https://huggingface.co/datasets/uhfew/resumes", license="MIT", summary=dataset_file("summary.json"))

# ---------- shared CV layout ----------
SECTIONS = [("education","Education",["degree","field","institution"],["start","end","gpa"],["coursework"]),
 ("experience","Work experience",["position","company"],["duration"],["description"]),
 ("internships","Internships",["position","organization"],["duration"],["description"]),
 ("projects","Projects",["title"],["technologies"],["description"]),
 ("certifications","Certifications",["name","organization"],["date"],[]),
 ("achievements","Achievements",["title"],[],["description"])]
def rows(d, k): return [r for r in (d.get(k) or []) if isinstance(r, dict)]
def text(v): return str(v or "").strip()

# ---------- AI ----------
ROLES = {"software developer":"Python,Java,Git,SQL,Data Structures,REST APIs,Unit Testing",
 "web developer":"HTML,CSS,JavaScript,React,Git,REST APIs,Responsive Design",
 "frontend developer":"HTML,CSS,JavaScript,React,Tailwind CSS,Accessibility,Git",
 "python developer":"Python,Flask,Django,SQL,Git,REST APIs",
 "data analyst":"SQL,Excel,Python,Pandas,Power BI,Statistics,Data Visualization",
 "data scientist":"Python,Pandas,Scikit-learn,Statistics,SQL,Machine Learning",
 "machine learning engineer":"Python,Scikit-learn,TensorFlow,PyTorch,Docker,Git",
 "ai engineer":"Python,Machine Learning,NLP,PyTorch,LLM APIs,Git",
 "cybersecurity analyst":"Networking,Linux,SIEM,Wireshark,Risk Assessment,Python",
 "ui/ux designer":"Figma,Wireframing,Prototyping,User Research,Design Systems"}
def llm(task):
    key = os.getenv("ANTHROPIC_API_KEY")
    if not key: return None
    try:
        req = urllib.request.Request("https://api.anthropic.com/v1/messages",
            json.dumps({"model": os.getenv("AI_MODEL","claude-haiku-5-5"), "max_tokens": 500,
              "system": "You edit CVs. Use only facts given. Never invent skills, numbers, degrees or experience. Return only the text.",
              "messages":[{"role":"user","content":task[:6000]}]}).encode(),
            {"x-api-key": key, "anthropic-version":"2023-06-01", "content-type":"application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return "".join(b.get("text","") for b in json.load(r)["content"]).strip() or None
    except Exception:
        app.logger.warning("AI API failed; using rules"); return None
def skills_of(d): return [s.strip() for v in (d.get("skills") or {}).values() for s in str(v).split(",") if s.strip()]
def improve(line):
    line = line.strip(" -•\t")
    for weak, strong in (("worked on","Developed"),("was responsible for","Managed"),("responsible for","Managed"),("helped with","Supported"),("helped to","Helped"),("did","Completed"),("made","Built")):
        line = re.sub(rf"^(i )?{weak}\b", strong, line, flags=re.I)
    line = re.sub(r"^i ", "", line, flags=re.I)
    return line[:1].upper() + line[1:].rstrip(".") + "." if line else ""

@app.post("/api/ai/<action>")
@login_required
def ai(action):
    b = body(); d = b.get("data") if isinstance(b.get("data"), dict) else {}
    role = text(b.get("role")) or "the target role"; t = text(b.get("text"))[:3000]; have = skills_of(d)
    if action == "summary":
        facts = {k: d.get(k) for k in ("education","skills","projects","experience","internships")}
        if not any(facts.values()): return fail("Add education, skills or projects first.")
        out = llm(f"Write a 2-3 sentence CV summary for {role} from: {json.dumps(facts)}")
        src = "AI"
        if not out:
            src, ed = "rules", rows(d,"education")
            out = f"Candidate for {role} roles"
            if ed: out += " with study in " + (text(ed[0].get("field")) or text(ed[0].get("degree")) or "a relevant field")
            if have: out += ". Skills include " + ", ".join(have[:6])
            names = [text(p.get("title")) for p in rows(d,"projects") if text(p.get("title"))]
            if names: out += ". Projects include " + ", ".join(names[:3])
            out += "."
    elif action in ("bullets","grammar"):
        if not t: return fail("Type some text first.")
        out = llm(("Improve these CV bullets" if action=="bullets" else "Fix grammar and clarity") + ":\n" + t); src = "AI"
        if not out:
            src = "rules"
            if action == "bullets": out = "\n".join(filter(None, map(improve, t.splitlines())))
            else:
                out = re.sub(r"[ \t]+", " ", t); out = re.sub(r"\bi\b", "I", out)
                out = re.sub(r"\b(\w+) \1\b", r"\1", out, flags=re.I)
                out = re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m[1]+m[2].upper(), out)
    elif action == "skills":
        pool = ROLES.get(role.lower(), "Communication,Teamwork,Problem Solving").split(",")
        pool += dataset_file("role_skills.json").get(role.lower(), [])
        low = {s.lower() for s in have}
        out = ", ".join(dict.fromkeys(s for s in pool if s.lower() not in low)); src = "role list and dataset"
    elif action == "missing":
        miss = [label for k,label,*_ in SECTIONS if not rows(d,k)]
        if not text(d.get("summary")): miss.insert(0,"Summary")
        if not have: miss.insert(0,"Skills")
        out = "Consider adding (only if true for you): " + ", ".join(miss) if miss else "All main sections are filled."; src = "rules"
    else: abort(404)
    return jsonify(suggestion=out, source=src)

# ---------- PDF ----------
@app.get("/api/cvs/<int:i>/pdf")
@login_required
def pdf(i):
    cv = mine(i); d = cv.data or {}; p = d.get("personal") or {}
    if not text(p.get("name")): return fail("Add your full name before downloading.")
    tpl = cv.template_name; accent = "#000000" if tpl=="classic" else cv.color
    font, bold = ("Times-Roman","Times-Bold") if tpl=="classic" else ("Helvetica","Helvetica-Bold")
    base = ParagraphStyle("b", fontName=font, fontSize=10, leading=14, spaceAfter=2, splitLongWords=1)
    head = ParagraphStyle("h", base, fontName=bold, fontSize=12, textColor=accent, spaceBefore=9, spaceAfter=4, keepWithNext=1)
    title = ParagraphStyle("t", base, fontName=bold, fontSize=20, leading=24, textColor=accent, alignment=1 if tpl=="classic" else 0)
    sub = ParagraphStyle("s", base, alignment=title.alignment)
    def P(s, st=base): return Paragraph(escape(s).replace("\n","<br/>"), st)
    contact = [text(p.get(k)) for k in ("email","phone","location","linkedin","github","portfolio") if text(p.get(k))]
    skills = [(k.title(), text(v)) for k,v in (d.get("skills") or {}).items() if text(v)]
    top = [P(text(p["name"]), title), P(cv.target_role, sub)]
    story, side = [], []
    if tpl == "creative":
        w = ParagraphStyle("w", base, textColor="#ffffff"); wh = ParagraphStyle("wh", head, textColor="#ffffff")
        side = [P("Contact", wh)] + [P(c, w) for c in contact] + ([P("Skills", wh)] if skills else []) + [P(f"{k}: {v}", w) for k,v in skills]
        story = top
    else: story = top + [P(" | ".join(contact), sub)]
    if text(d.get("summary")): story += [P("Summary", head), P(text(d["summary"]))]
    if skills and tpl != "creative": story += [P("Skills", head)] + [P(f"{k}: {v}") for k,v in skills]
    for key,label,main,meta,long in SECTIONS:
        items = [r for r in rows(d,key) if any(map(text, r.values()))]
        if items: story.append(P(label, head))
        for r in items:
            story.append(P(", ".join(text(r.get(f)) for f in main if text(r.get(f))), ParagraphStyle("m", base, fontName=bold)))
            m = " | ".join(text(r.get(f)) for f in meta if text(r.get(f)))
            if m: story.append(P(m))
            story += [P(text(r.get(f))) for f in long if text(r.get(f))] + [Spacer(1,4)]
    buf = io.BytesIO(); H = A4[1]
    def sidebar(c, doc):
        if tpl != "creative": return
        c.saveState(); c.setFillColor(cv.color); c.rect(0,0,170,H,fill=1,stroke=0)
        if doc.page == 1:
            box = KeepInFrame(140, H-70, side, mode="shrink")
            _, h = box.wrapOn(c, 140, H-70); box.drawOn(c, 15, H-35-h)
        c.restoreState()
    try:
        SimpleDocTemplate(buf, pagesize=A4, leftMargin=188 if tpl=="creative" else 48, rightMargin=40,
            topMargin=42, bottomMargin=42, title=cv.title).build(story, onFirstPage=sidebar, onLaterPages=sidebar)
    except Exception:
        app.logger.exception("PDF failed")
        return fail("Could not build the PDF. Shorten very long entries and try again.", 500)
    buf.seek(0)
    return send_file(buf, mimetype="application/pdf", as_attachment=True, download_name="cv.pdf")

with app.app_context(): db.create_all()
if __name__ == "__main__":
    threading.Timer(1.5, webbrowser.open, ["http://127.0.0.1:5000"]).start()
    app.run(debug=False)

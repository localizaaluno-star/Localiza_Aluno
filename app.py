"""
Localiza-se Aluno - UnB  |  Backend completo em arquivo único
Sem subpastas para evitar problemas de import no Render/Python 3.14
"""

import os, sys, hashlib, json
from datetime import datetime, timedelta, timezone, date
from functools import wraps

from flask import Flask, request, jsonify
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
import jwt

# ══════════════════════════════════════════
#  CONFIG
# ══════════════════════════════════════════

app = Flask(__name__)

SECRET  = os.environ.get("SECRET_KEY", "localiza-se-unb-secret-2024")
DB_URL  = os.environ.get("DATABASE_URL", "sqlite:///localiza.db")

# Render às vezes retorna postgres:// mas SQLAlchemy precisa de postgresql://
if DB_URL.startswith("postgres://"):
    DB_URL = DB_URL.replace("postgres://", "postgresql://", 1)

app.config["SECRET_KEY"]                  = SECRET
app.config["SQLALCHEMY_DATABASE_URI"]     = DB_URL
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

FRONTEND = os.environ.get("FRONTEND_URL", "*")
CORS(app, resources={r"/api/*": {"origins": FRONTEND}})

db = SQLAlchemy(app)

# ══════════════════════════════════════════
#  MODELS
# ══════════════════════════════════════════

class User(db.Model):
    __tablename__ = "users"
    id         = db.Column(db.Integer, primary_key=True)
    name       = db.Column(db.String(120), nullable=False)
    email      = db.Column(db.String(120), unique=True, nullable=False)
    password   = db.Column(db.String(256), nullable=False)
    role       = db.Column(db.String(20), default="user")
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    def to_dict(self):
        return {"id": self.id, "name": self.name, "email": self.email, "role": self.role}


class Building(db.Model):
    __tablename__ = "buildings"
    id   = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    code = db.Column(db.String(30),  nullable=False)
    desc = db.Column(db.String(255), default="")
    lat  = db.Column(db.Float, default=-15.7634)
    lng  = db.Column(db.Float, default=-47.8692)
    fa   = db.Column(db.Integer, default=1)
    fb   = db.Column(db.Integer, default=0)

    def to_dict(self):
        return {"id": self.id, "name": self.name, "code": self.code,
                "desc": self.desc, "lat": self.lat, "lng": self.lng,
                "fa": self.fa, "fb": self.fb}


class Room(db.Model):
    __tablename__ = "rooms"
    id          = db.Column(db.Integer, primary_key=True)
    building_id = db.Column(db.Integer, db.ForeignKey("buildings.id", ondelete="CASCADE"), nullable=False)
    number      = db.Column(db.String(20), nullable=False)
    name        = db.Column(db.String(120), default="")
    floor       = db.Column(db.Integer, default=0)
    type        = db.Column(db.String(30), default="classroom")
    capacity    = db.Column(db.Integer, default=0)

    def to_dict(self):
        return {"id": self.id, "buildingId": self.building_id, "number": self.number,
                "name": self.name, "floor": self.floor, "type": self.type, "capacity": self.capacity}


class Schedule(db.Model):
    __tablename__ = "schedules"
    id          = db.Column(db.Integer, primary_key=True)
    user_id     = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    subject     = db.Column(db.String(120), nullable=False)
    code        = db.Column(db.String(30), default="")
    day         = db.Column(db.Integer, nullable=False)
    start       = db.Column(db.String(5),  nullable=False)
    end         = db.Column(db.String(5),  nullable=False)
    building_id = db.Column(db.Integer, db.ForeignKey("buildings.id", ondelete="SET NULL"), nullable=True)
    room        = db.Column(db.String(30), default="")

    def to_dict(self):
        return {"id": self.id, "userId": self.user_id, "subject": self.subject,
                "code": self.code, "day": self.day, "start": self.start, "end": self.end,
                "buildingId": self.building_id, "room": self.room}


class Event(db.Model):
    __tablename__ = "events"
    id          = db.Column(db.Integer, primary_key=True)
    user_id     = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    author_name = db.Column(db.String(120), default="")
    title       = db.Column(db.String(200), nullable=False)
    desc        = db.Column(db.Text, default="")
    start       = db.Column(db.String(10), nullable=False)
    end         = db.Column(db.String(10), nullable=True)
    no_expiry   = db.Column(db.Boolean, default=False)
    locs        = db.Column(db.Text, default="")

    def to_dict(self):
        return {"id": self.id, "userId": self.user_id, "authorName": self.author_name,
                "title": self.title, "desc": self.desc, "start": self.start,
                "end": self.end, "noExpiry": self.no_expiry, "locs": self.locs}


class FloorPlan(db.Model):
    __tablename__ = "floor_plans"
    id          = db.Column(db.Integer, primary_key=True)
    building_id = db.Column(db.Integer, db.ForeignKey("buildings.id", ondelete="CASCADE"), nullable=False)
    floor       = db.Column(db.Integer, nullable=False)
    data        = db.Column(db.Text, default="{}")
    __table_args__ = (db.UniqueConstraint("building_id", "floor"),)

    def to_dict(self):
        return {"buildingId": self.building_id, "floor": self.floor,
                "data": json.loads(self.data)}


# ══════════════════════════════════════════
#  AUTH HELPERS
# ══════════════════════════════════════════

def hash_pw(plain):
    return hashlib.sha256(plain.encode()).hexdigest()

def make_token(user_id, role):
    payload = {"sub": user_id, "role": role,
                "exp": datetime.now(timezone.utc) + timedelta(days=30)}
    return jwt.encode(payload, SECRET, algorithm="HS256")

def decode_token(token):
    try:
        return jwt.decode(token, SECRET, algorithms=["HS256"])
    except Exception:
        return None

def current_user():
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    return decode_token(auth[7:])

def login_required(f):
    @wraps(f)
    def wrap(*a, **kw):
        u = current_user()
        if not u:
            return jsonify({"error": "Autenticação necessária"}), 401
        return f(*a, **kw, cu=u)
    return wrap

def admin_required(f):
    @wraps(f)
    def wrap(*a, **kw):
        u = current_user()
        if not u:
            return jsonify({"error": "Autenticação necessária"}), 401
        if u.get("role") != "admin":
            return jsonify({"error": "Permissão negada"}), 403
        return f(*a, **kw, cu=u)
    return wrap

# ══════════════════════════════════════════
#  SEED
# ══════════════════════════════════════════

DEFAULT_BUILDINGS = [
    {"name":"ICC Norte","code":"ICC-N","desc":"Instituto Central de Ciências - Ala Norte","lat":-15.7634,"lng":-47.8712,"fa":1,"fb":0},
    {"name":"ICC Sul","code":"ICC-S","desc":"Instituto Central de Ciências - Ala Sul","lat":-15.7645,"lng":-47.8698,"fa":1,"fb":0},
    {"name":"CIC/EST","code":"CIC","desc":"Departamento de Ciência da Computação","lat":-15.7658,"lng":-47.8742,"fa":3,"fb":1},
    {"name":"FT","code":"FT","desc":"Faculdade de Tecnologia","lat":-15.7621,"lng":-47.8678,"fa":4,"fb":0},
    {"name":"BCE","code":"BCE","desc":"Biblioteca Central","lat":-15.7656,"lng":-47.8721,"fa":2,"fb":0},
    {"name":"RU","code":"RU","desc":"Restaurante Universitário","lat":-15.7648,"lng":-47.8731,"fa":1,"fb":0},
    {"name":"FD","code":"FD","desc":"Faculdade de Direito","lat":-15.7631,"lng":-47.8664,"fa":2,"fb":0},
    {"name":"CAUB","code":"CAUB","desc":"Centro Atlético","lat":-15.7612,"lng":-47.8695,"fa":1,"fb":0},
]

def seed():
    if not User.query.filter_by(email="admin@unb.br").first():
        db.session.add(User(name="Administrador UnB", email="admin@unb.br",
                            password=hash_pw("admin123"), role="admin"))
    if Building.query.count() == 0:
        for b in DEFAULT_BUILDINGS:
            db.session.add(Building(**b))
    db.session.commit()

# ══════════════════════════════════════════
#  ROUTES — AUTH
# ══════════════════════════════════════════

@app.get("/")
def health():
    return jsonify({"status": "ok", "app": "Localiza-se Aluno API"})

@app.post("/api/auth/register")
def register():
    d = request.get_json(silent=True) or {}
    name  = (d.get("name") or "").strip()
    email = (d.get("email") or "").strip().lower()
    pw    = (d.get("password") or "").strip()
    if not name or not email or not pw:
        return jsonify({"error": "Preencha todos os campos"}), 400
    if len(pw) < 6:
        return jsonify({"error": "Senha precisa ter pelo menos 6 caracteres"}), 400
    if User.query.filter_by(email=email).first():
        return jsonify({"error": "E-mail já cadastrado"}), 409
    u = User(name=name, email=email, password=hash_pw(pw))
    db.session.add(u); db.session.commit()
    return jsonify({"token": make_token(u.id, u.role), "user": u.to_dict()}), 201

@app.post("/api/auth/login")
def login():
    d = request.get_json(silent=True) or {}
    email = (d.get("email") or "").strip().lower()
    pw    = (d.get("password") or "").strip()
    u = User.query.filter_by(email=email).first()
    if not u:
        return jsonify({"error": "E-mail não encontrado"}), 404
    if u.password != hash_pw(pw):
        return jsonify({"error": "Senha incorreta"}), 401
    return jsonify({"token": make_token(u.id, u.role), "user": u.to_dict()})

@app.get("/api/auth/me")
@login_required
def me(cu):
    u = User.query.get(cu["sub"])
    return jsonify(u.to_dict()) if u else (jsonify({"error": "Não encontrado"}), 404)

# ══════════════════════════════════════════
#  ROUTES — BUILDINGS
# ══════════════════════════════════════════

@app.get("/api/buildings/")
def list_buildings():
    return jsonify([b.to_dict() for b in Building.query.all()])

@app.post("/api/buildings/")
@admin_required
def add_building(cu):
    d = request.get_json(silent=True) or {}
    name = (d.get("name") or "").strip()
    code = (d.get("code") or "").strip()
    if not name or not code:
        return jsonify({"error": "Nome e código são obrigatórios"}), 400
    b = Building(name=name, code=code, desc=d.get("desc",""),
                 lat=float(d.get("lat",-15.7634)), lng=float(d.get("lng",-47.8692)),
                 fa=int(d.get("fa",1)), fb=int(d.get("fb",0)))
    db.session.add(b); db.session.commit()
    return jsonify(b.to_dict()), 201

@app.delete("/api/buildings/<int:bid>")
@admin_required
def delete_building(bid, cu):
    b = Building.query.get_or_404(bid)
    db.session.delete(b); db.session.commit()
    return jsonify({"ok": True})

# ══════════════════════════════════════════
#  ROUTES — ROOMS
# ══════════════════════════════════════════

@app.get("/api/rooms/")
def list_rooms():
    bid = request.args.get("buildingId", type=int)
    q = Room.query.filter_by(building_id=bid) if bid else Room.query
    return jsonify([r.to_dict() for r in q.all()])

@app.post("/api/rooms/")
@admin_required
def add_room(cu):
    d = request.get_json(silent=True) or {}
    number = (d.get("number") or "").strip()
    bid    = d.get("buildingId")
    if not number or not bid:
        return jsonify({"error": "Número e prédio são obrigatórios"}), 400
    r = Room(building_id=int(bid), number=number, name=d.get("name",""),
             floor=int(d.get("floor",0)), type=d.get("type","classroom"),
             capacity=int(d.get("capacity",0)))
    db.session.add(r); db.session.commit()
    return jsonify(r.to_dict()), 201

@app.delete("/api/rooms/<int:rid>")
@admin_required
def delete_room(rid, cu):
    r = Room.query.get_or_404(rid)
    db.session.delete(r); db.session.commit()
    return jsonify({"ok": True})

# ══════════════════════════════════════════
#  ROUTES — SCHEDULES
# ══════════════════════════════════════════

@app.get("/api/schedules/")
@login_required
def list_schedules(cu):
    return jsonify([s.to_dict() for s in Schedule.query.filter_by(user_id=cu["sub"]).all()])

@app.post("/api/schedules/")
@login_required
def add_schedule(cu):
    d = request.get_json(silent=True) or {}
    subject = (d.get("subject") or "").strip()
    if not subject:
        return jsonify({"error": "Nome da disciplina é obrigatório"}), 400
    s = Schedule(user_id=cu["sub"], subject=subject, code=d.get("code",""),
                 day=int(d.get("day",0)), start=d.get("start","08:00"), end=d.get("end","09:50"),
                 building_id=d.get("buildingId") or None, room=d.get("room",""))
    db.session.add(s); db.session.commit()
    return jsonify(s.to_dict()), 201

@app.delete("/api/schedules/<int:sid>")
@login_required
def delete_schedule(sid, cu):
    s = Schedule.query.get_or_404(sid)
    if s.user_id != cu["sub"] and cu["role"] != "admin":
        return jsonify({"error": "Permissão negada"}), 403
    db.session.delete(s); db.session.commit()
    return jsonify({"ok": True})

# ══════════════════════════════════════════
#  ROUTES — EVENTS
# ══════════════════════════════════════════

@app.get("/api/events/")
def list_events():
    today = date.today().isoformat()
    active = [e for e in Event.query.all() if e.no_expiry or not e.end or e.end >= today]
    return jsonify([e.to_dict() for e in active])

@app.post("/api/events/")
@login_required
def add_event(cu):
    d = request.get_json(silent=True) or {}
    title = (d.get("title") or "").strip()
    if not title:
        return jsonify({"error": "Título é obrigatório"}), 400
    u = User.query.get(cu["sub"])
    no_exp = bool(d.get("noExpiry", False))
    ev = Event(user_id=cu["sub"], author_name=u.name if u else "",
               title=title, desc=d.get("desc",""),
               start=d.get("start") or date.today().isoformat(),
               end=None if no_exp else d.get("end"),
               no_expiry=no_exp, locs=d.get("locs",""))
    db.session.add(ev); db.session.commit()
    return jsonify(ev.to_dict()), 201

@app.delete("/api/events/<int:eid>")
@login_required
def delete_event(eid, cu):
    ev = Event.query.get_or_404(eid)
    if ev.user_id != cu["sub"] and cu["role"] != "admin":
        return jsonify({"error": "Permissão negada"}), 403
    db.session.delete(ev); db.session.commit()
    return jsonify({"ok": True})

# ══════════════════════════════════════════
#  ROUTES — FLOOR PLANS
# ══════════════════════════════════════════

@app.get("/api/plans/<int:bid>/<int:floor>")
def get_plan(bid, floor):
    p = FloorPlan.query.filter_by(building_id=bid, floor=floor).first()
    if not p:
        return jsonify({"buildingId": bid, "floor": floor,
                        "data": {"rooms": [], "doors": [], "walls": []}})
    return jsonify(p.to_dict())

@app.put("/api/plans/<int:bid>/<int:floor>")
@admin_required
def save_plan(bid, floor, cu):
    d = request.get_json(silent=True) or {}
    p = FloorPlan.query.filter_by(building_id=bid, floor=floor).first()
    if p:
        p.data = json.dumps(d)
    else:
        p = FloorPlan(building_id=bid, floor=floor, data=json.dumps(d))
        db.session.add(p)
    db.session.commit()
    return jsonify(p.to_dict())

# ══════════════════════════════════════════
#  STARTUP
# ══════════════════════════════════════════

with app.app_context():
    db.create_all()
    seed()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"[Localiza-se] porta {port}", flush=True)
    app.run(host="0.0.0.0", port=port, debug=False)

from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timezone
import hashlib

db = SQLAlchemy()


# ──────────────────────────────────────────
#  MODELS
# ──────────────────────────────────────────

class User(db.Model):
    __tablename__ = "users"
    id         = db.Column(db.Integer, primary_key=True)
    name       = db.Column(db.String(120), nullable=False)
    email      = db.Column(db.String(120), unique=True, nullable=False)
    password   = db.Column(db.String(256), nullable=False)   # SHA-256 hex
    role       = db.Column(db.String(20), default="user")     # "user" | "admin"
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    def to_dict(self):
        return {"id": self.id, "name": self.name, "email": self.email, "role": self.role}


class Building(db.Model):
    __tablename__ = "buildings"
    id   = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    code = db.Column(db.String(30), nullable=False)
    desc = db.Column(db.String(255), default="")
    lat  = db.Column(db.Float, default=-15.7634)
    lng  = db.Column(db.Float, default=-47.8692)
    fa   = db.Column(db.Integer, default=1)    # andares acima do térreo
    fb   = db.Column(db.Integer, default=0)    # subsolos

    def to_dict(self):
        return {
            "id": self.id, "name": self.name, "code": self.code,
            "desc": self.desc, "lat": self.lat, "lng": self.lng,
            "fa": self.fa, "fb": self.fb,
        }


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
        return {
            "id": self.id, "buildingId": self.building_id,
            "number": self.number, "name": self.name,
            "floor": self.floor, "type": self.type, "capacity": self.capacity,
        }


class Schedule(db.Model):
    __tablename__ = "schedules"
    id          = db.Column(db.Integer, primary_key=True)
    user_id     = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    subject     = db.Column(db.String(120), nullable=False)
    code        = db.Column(db.String(30), default="")
    day         = db.Column(db.Integer, nullable=False)   # 0=Mon … 5=Sat
    start       = db.Column(db.String(5), nullable=False)  # "HH:MM"
    end         = db.Column(db.String(5), nullable=False)
    building_id = db.Column(db.Integer, db.ForeignKey("buildings.id", ondelete="SET NULL"), nullable=True)
    room        = db.Column(db.String(30), default="")

    def to_dict(self):
        return {
            "id": self.id, "userId": self.user_id,
            "subject": self.subject, "code": self.code,
            "day": self.day, "start": self.start, "end": self.end,
            "buildingId": self.building_id, "room": self.room,
        }


class Event(db.Model):
    __tablename__ = "events"
    id          = db.Column(db.Integer, primary_key=True)
    user_id     = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    author_name = db.Column(db.String(120), default="")
    title       = db.Column(db.String(200), nullable=False)
    desc        = db.Column(db.Text, default="")
    start       = db.Column(db.String(10), nullable=False)   # "YYYY-MM-DD"
    end         = db.Column(db.String(10), nullable=True)
    no_expiry   = db.Column(db.Boolean, default=False)
    locs        = db.Column(db.Text, default="")             # CSV of locations
    created_at  = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    def to_dict(self):
        return {
            "id": self.id, "userId": self.user_id, "authorName": self.author_name,
            "title": self.title, "desc": self.desc,
            "start": self.start, "end": self.end, "noExpiry": self.no_expiry,
            "locs": self.locs,
        }


class FloorPlan(db.Model):
    """Stores JSON plan data for a building+floor pair."""
    __tablename__ = "floor_plans"
    id          = db.Column(db.Integer, primary_key=True)
    building_id = db.Column(db.Integer, db.ForeignKey("buildings.id", ondelete="CASCADE"), nullable=False)
    floor       = db.Column(db.Integer, nullable=False)
    data        = db.Column(db.Text, default="{}")   # JSON: {rooms, doors, walls}
    updated_at  = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    __table_args__ = (db.UniqueConstraint("building_id", "floor"),)

    def to_dict(self):
        import json
        return {
            "buildingId": self.building_id, "floor": self.floor,
            "data": json.loads(self.data),
        }


# ──────────────────────────────────────────
#  SEED
# ──────────────────────────────────────────

DEFAULT_BUILDINGS = [
    {"name": "ICC Norte",  "code": "ICC-N",  "desc": "Instituto Central de Ciências - Ala Norte", "lat": -15.7634, "lng": -47.8712, "fa": 1, "fb": 0},
    {"name": "ICC Sul",    "code": "ICC-S",  "desc": "Instituto Central de Ciências - Ala Sul",   "lat": -15.7645, "lng": -47.8698, "fa": 1, "fb": 0},
    {"name": "CIC/EST",    "code": "CIC",    "desc": "Departamento de Ciência da Computação",      "lat": -15.7658, "lng": -47.8742, "fa": 3, "fb": 1},
    {"name": "FT",         "code": "FT",     "desc": "Faculdade de Tecnologia",                    "lat": -15.7621, "lng": -47.8678, "fa": 4, "fb": 0},
    {"name": "BCE",        "code": "BCE",    "desc": "Biblioteca Central",                         "lat": -15.7656, "lng": -47.8721, "fa": 2, "fb": 0},
    {"name": "RU",         "code": "RU",     "desc": "Restaurante Universitário",                  "lat": -15.7648, "lng": -47.8731, "fa": 1, "fb": 0},
    {"name": "FD",         "code": "FD",     "desc": "Faculdade de Direito",                       "lat": -15.7631, "lng": -47.8664, "fa": 2, "fb": 0},
    {"name": "CAUB",       "code": "CAUB",   "desc": "Centro Atlético",                            "lat": -15.7612, "lng": -47.8695, "fa": 1, "fb": 0},
]


def hash_password(plain: str) -> str:
    return hashlib.sha256(plain.encode()).hexdigest()


def init_db():
    """Seed admin user and default buildings if the DB is empty."""
    if not User.query.filter_by(email="admin@unb.br").first():
        admin = User(
            name="Administrador UnB",
            email="admin@unb.br",
            password=hash_password("admin123"),
            role="admin",
        )
        db.session.add(admin)

    if Building.query.count() == 0:
        for b in DEFAULT_BUILDINGS:
            db.session.add(Building(**b))

    db.session.commit()

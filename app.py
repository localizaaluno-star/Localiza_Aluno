from flask import Flask
from flask_cors import CORS
from database import db, init_db
from routes.auth import auth_bp
from routes.buildings import buildings_bp
from routes.rooms import rooms_bp
from routes.schedules import schedules_bp
from routes.events import events_bp
from routes.plans import plans_bp
import os

def create_app():
    app = Flask(__name__)

    # Config
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "localiza-se-unb-secret-2024")
    app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///localiza.db")
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    # CORS — allow the frontend origin (set FRONTEND_URL in Render env vars)
    frontend = os.environ.get("FRONTEND_URL", "*")
    CORS(app, resources={r"/api/*": {"origins": frontend}})

    # DB
    db.init_app(app)

    # Blueprints
    app.register_blueprint(auth_bp,      url_prefix="/api/auth")
    app.register_blueprint(buildings_bp, url_prefix="/api/buildings")
    app.register_blueprint(rooms_bp,     url_prefix="/api/rooms")
    app.register_blueprint(schedules_bp, url_prefix="/api/schedules")
    app.register_blueprint(events_bp,    url_prefix="/api/events")
    app.register_blueprint(plans_bp,     url_prefix="/api/plans")

    @app.route("/")
    def health():
        return {"status": "ok", "app": "Localiza-se Aluno API"}

    with app.app_context():
        db.create_all()
        init_db()   # seed default data

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"[Localiza-se] Iniciando na porta {port}", flush=True)
    app.run(host="0.0.0.0", port=port, debug=False)

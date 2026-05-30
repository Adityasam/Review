from __future__ import annotations

import os

from dotenv import load_dotenv
from flask import Flask, render_template

from .config import BaseConfig, TestConfig
from .extensions import csrf, db, migrate


def create_app(testing: bool = False) -> Flask:
    load_dotenv()
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(TestConfig if testing else BaseConfig)

    os.makedirs(app.instance_path, exist_ok=True)

    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)

    from .admin.routes import admin_bp
    from .public.routes import public_bp

    app.register_blueprint(admin_bp)
    app.register_blueprint(public_bp)

    @app.errorhandler(400)
    def bad_request(_e):
        return render_template("errors/400.html"), 400

    @app.errorhandler(404)
    def not_found(_e):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(_e):
        return render_template("errors/500.html"), 500

    @app.cli.command("init-db")
    def init_db_command():
        with app.app_context():
            db.create_all()

    return app

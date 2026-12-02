
from flask import Flask
from dotenv import load_dotenv
import os


def create_app():
    load_dotenv()

    app = Flask(__name__)

    secret_key = os.getenv("SECRET_KEY")

    if not secret_key:
        raise RuntimeError(
            "SECRET_KEY must be configured before starting AVI BOT."
        )

    app.config["SECRET_KEY"] = secret_key

    app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

    from analysis.observation_store import (
        initialize_all_observation_databases
    )

    initialize_all_observation_databases()

    from app.routes import main

    app.register_blueprint(main)

    return app

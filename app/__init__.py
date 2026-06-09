from app.models import db

__all__ = ["create_app", "db"]


def create_app():
    """
    Return the singleton Flask app instance defined in ``app.main``.
    """
    from app.main import app as flask_app

    return flask_app

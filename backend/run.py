import os

from app import create_app
from app.services.reminders import start_reminders

app = create_app()

if __name__ == "__main__":
    # The reloader starts this file twice. Reminders run in the process that serves requests.
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true" or not app.config["DEBUG"]:
        start_reminders(app)
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=app.config["PORT"], debug=app.config["DEBUG"])

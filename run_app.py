import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))

def _run_dev_server():
    from app.main import app
    from config import Config

    debug = bool(Config.FLASK_DEBUG)
    os.environ['FLASK_DEBUG'] = '1' if debug else '0'
    app.config['DEBUG'] = debug

    print("Starting Data Detection Application...")
    print(f"Access the application at: http://localhost:{Config.FLASK_PORT}")
    print(f"FLASK_DEBUG={debug} (reloader={'on' if debug else 'off'})")
    print(f"FLASK_API_REQUEST_LOG={bool(Config.FLASK_API_REQUEST_LOG)}")
    app.run(
        host=Config.FLASK_HOST,
        port=Config.FLASK_PORT,
        debug=debug,
        use_reloader=debug,
        load_dotenv=False,
    )


if __name__ == '__main__':
    _run_dev_server()

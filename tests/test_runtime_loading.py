import os
import subprocess
import sys


def test_importing_web_app_does_not_load_ml_model_modules():
    env = os.environ.copy()
    env["REDIS_URL"] = "redis://localhost:6379/0"
    code = (
        "import sys; import app.main; "
        "assert 'app.text_detector' not in sys.modules; "
        "assert 'app.object_detector' not in sys.modules; "
        "assert 'paddleocr' not in sys.modules; "
        "assert 'ultralytics' not in sys.modules"
    )

    subprocess.run(
        [sys.executable, "-c", code],
        check=True,
        cwd=os.path.abspath(os.path.join(os.path.dirname(__file__), "..")),
        env=env,
        capture_output=True,
        text=True,
    )

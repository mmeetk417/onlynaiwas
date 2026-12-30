"""Two independent sessions against the built UI and a disposable test database."""
import io
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from fastapi.staticfiles import StaticFiles
from PIL import Image

base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(base))
with tempfile.TemporaryDirectory() as folder, socket.socket() as sock:
    root = Path(folder)
    os.environ.update(NAI_ROOT=folder, NAI_CONFIG=folder, NAI_DB="sqlite:///" + str(root / "local.db"))
    for key in list(os.environ):
        if key.endswith(("_API_KEY", "_API_KEY_FILE")):
            del os.environ[key]
    from app import main
    from app.admin import provision
    from app.db import engine, migrate, Session
    from app.sync import accept

    migrate()
    password = secrets.token_urlsafe(24)
    with Session(engine) as db:
        provision(db, password)
    for i, name in enumerate(("fixture", "ui-frog-front", "ui-egg-front")):
        buf = io.BytesIO()
        Image.new("RGB", (144, 112), (25, 145 + i, 220)).save(buf, "PNG")
        accept(dict(stableID=name, title={"zh":"测试"}, series={"label":{"zh":"测试"}},
                    ui=name.startswith("ui-")), buf.getvalue(), "test")
    main.catalog.reload()
    main.app.mount("/", StaticFiles(directory=base / "dist", html=True))
    sock.bind(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config(main.app, log_level="error", lifespan="off"))
    thread = threading.Thread(target=server.run, kwargs={"sockets":[sock]}, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        assert server.started
        subprocess.run(["node", "tests/client_roundtrip.cjs", str(sock.getsockname()[1]), folder],
                       env={**os.environ, "TEST_ADMIN_PASSWORD": password},
                       cwd=base, timeout=70, check=True)
    finally:
        server.should_exit = True
        thread.join(5)
        engine.dispose()

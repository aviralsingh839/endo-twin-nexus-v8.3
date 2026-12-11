"""ENDO-TWIN NEXUS — Native Desktop Application (PySide6 QtWebEngine + FastAPI).

Launches the 100%-offline, pixel-identical Stitch Bio-Telemetry Twin Core UI
inside a standalone native desktop window (no browser chrome required), while
simultaneously exposing the local LAN server so mobile devices on the same
Wi-Fi/hotspot can open the exact same responsive dashboard offline.
"""
from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import time
from pathlib import Path

# Ensure repo root precedes src/ (matches pytest.ini: pythonpath = . src)
_REPO_ROOT = Path(__file__).resolve().parents[2]
_SRC_DIR = _REPO_ROOT / "src"
for _p in (str(_SRC_DIR), str(_REPO_ROOT)):
    if _p in sys.path:
        sys.path.remove(_p)
    sys.path.insert(0, _p)

import uvicorn
from PySide6.QtCore import QUrl
from PySide6.QtGui import QIcon
from PySide6.QtWebEngineCore import QWebEngineDownloadRequest
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow

from desktop.stitch_ui.backend import create_app, get_lan_ip
from desktop.workstation_runtime import ModeConfig


def _find_available_port(preferred: int = 8765) -> int:
    for port in (preferred, preferred + 1, preferred + 2, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("0.0.0.0", port))
                return s.getsockname()[1]
            except OSError:
                continue
    return 8765


class StitchDesktopWindow(QMainWindow):
    """Native standalone desktop window hosting the pixel-exact offline Stitch UI."""

    def __init__(self, url: str, lan_url: str, title: str = "ENDO-TWIN NEXUS — Bio-Telemetry Workstation"):
        super().__init__()
        self.setWindowTitle(title)
        self.resize(1480, 920)
        self.setMinimumSize(1024, 680)
        self.lan_url = lan_url

        logo_path = Path(__file__).resolve().parent / "static" / "assets" / "logo.svg"
        if logo_path.exists():
            self.setWindowIcon(QIcon(str(logo_path)))

        self.web = QWebEngineView(self)
        self.web.page().profile().downloadRequested.connect(self._on_download_requested)
        self.web.setUrl(QUrl(url))
        self.setCentralWidget(self.web)

    def _on_download_requested(self, download: QWebEngineDownloadRequest):
        suggested = download.downloadFileName() or "endotwin_export.bin"
        dest, _ = QFileDialog.getSaveFileName(self, "Save ENDO-TWIN Export", suggested)
        if dest:
            download.setDownloadDirectory(str(Path(dest).parent))
            download.setDownloadFileName(Path(dest).name)
            download.accept()
        else:
            download.cancel()


def _start_backend_thread(app, host: str, port: int, tls_args: dict | None = None) -> tuple[uvicorn.Server, threading.Thread]:
    config = uvicorn.Config(app, host=host, port=port, log_level="warning", **(tls_args or {}))
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    # Wait briefly until port accepts connections
    deadline = time.time() + 8.0
    while time.time() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                break
        time.sleep(0.05)
    return server, thread


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="ENDO-TWIN NEXUS — Native Stitch Bio-Telemetry Desktop App")
    parser.add_argument(
        "--role",
        choices=("patient", "doctor", "self-learning"),
        default="patient",
        help="Launch Patient, Doctor, or Self-Learning Calibration Studio",
    )
    parser.add_argument("--demo", action="store_true", help="Launch with explicitly labeled Demo Simulation stream")
    parser.add_argument("--port", default="", help="ESP32-S3 USB Serial port (e.g. /dev/ttyACM0 or COM4)")
    parser.add_argument("--baud", type=int, default=115200, help="Serial baud rate")
    parser.add_argument("--wifi", default="", help="ESP32-S3 Wi-Fi TCP host IP")
    parser.add_argument("--tcp-port", type=int, default=7777, help="ESP32-S3 Wi-Fi TCP port")
    parser.add_argument("--listen-port", type=int, default=8765, help="Local FastAPI/WebSocket port")
    parser.add_argument("--server-only", action="store_true", help="Run backend server only (for headless/mobile LAN)")
    parser.add_argument("--tls", action="store_true", help="Serve HTTPS with a generated self-signed cert (needed off-loopback)")
    parser.add_argument("--no-auth", action="store_true", help="Disable the login gate (single-user demo only)")
    parser.add_argument("--invite", default="", help="Invite code required to register additional accounts")
    args = parser.parse_args(argv)

    if args.demo:
        mode = ModeConfig(mode="demo")
    elif args.wifi:
        mode = ModeConfig(mode="wifi", host=args.wifi, tcp_port=args.tcp_port)
    else:
        mode = ModeConfig(mode="live", port=args.port, baud=args.baud)

    listen_port = _find_available_port(args.listen_port)
    lan_ip = get_lan_ip()
    route_map = {
        "patient": "/",
        "doctor": "/doctor",
        "self-learning": "/self-learning",
    }
    title_map = {
        "patient": "ENDO-TWIN NEXUS — Bio-Telemetry Patient Workstation",
        "doctor": "ENDO-TWIN NEXUS — Doctor Clinical Workstation",
        "self-learning": "ENDO-TWIN NEXUS — Self-Learning & Calibration Studio",
    }
    route = route_map.get(args.role, "/")
    scheme = "https" if args.tls else "http"
    local_url = f"{scheme}://127.0.0.1:{listen_port}{route}"
    lan_url = f"{scheme}://{lan_ip}:{listen_port}{route}"
    title = title_map.get(args.role, "ENDO-TWIN NEXUS")

    tls_args = {}
    if args.tls:
        from desktop.stitch_ui.security import ensure_self_signed_cert

        cert, key = ensure_self_signed_cert(_REPO_ROOT / "data" / "auth" / "tls", [lan_ip])
        tls_args = {"ssl_certfile": str(cert), "ssl_keyfile": str(key)}

    fastapi_app = create_app(
        initial_mode=mode,
        require_auth=not args.no_auth,
        invite_code=args.invite or None,
    )
    if fastapi_app.state.auth is not None:
        print(f"Login gate: ON   Invite code: {fastapi_app.state.auth.invite_code}")

    if args.server_only:
        print(f"ENDO-TWIN NEXUS ({args.role.title()} Offline Server) running at:\n  Local:  {local_url}\n  Mobile: {lan_url}")
        uvicorn.run(fastapi_app, host="0.0.0.0", port=listen_port, log_level="info", **tls_args)
        return 0

    server, _ = _start_backend_thread(fastapi_app, host="0.0.0.0", port=listen_port, tls_args=tls_args)
    print(f"ENDO-TWIN NEXUS {args.role.title()} Desktop App started (100% offline)\n  Desktop: {local_url}\n  Mobile (same Wi-Fi): {lan_url}")

    qt_app = QApplication.instance() or QApplication(sys.argv)
    win = StitchDesktopWindow(url=local_url, lan_url=lan_url, title=title)
    if args.tls:
        try:  # the cert is ours and pinned to this machine, so accept it in the bundled window only
            win.web.page().certificateError.connect(
                lambda err: err.acceptCertificate()
                if err.url().host() in ("127.0.0.1", "localhost", get_lan_ip())
                else None
            )
        except Exception:
            pass
    win.show()
    rc = qt_app.exec()

    try:
        fastapi_app.state.hub.stop_stream()
        server.should_exit = True
    except Exception:
        pass
    return rc


if __name__ == "__main__":
    raise SystemExit(main())

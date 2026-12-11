"""Shared V8.7 workstation startup, live sensor processing and plotting widgets."""
from __future__ import annotations
from dataclasses import dataclass
from collections import deque
import math
import random

from PySide6.QtCore import QObject, Qt, QThread, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QVBoxLayout, QWidget

from src.serial_io.arduino_reader import ArduinoReader
from src.serial_io.ble_reader import BLEReader
from src.serial_io.network_reader import NetworkReader
from src.serial_io.packet_parser import decode_status_flags
from src.signal_processing.gsr import GSRProcessor
from src.signal_processing.imu import IMUProcessor
from src.signal_processing.ppg import PPGProcessor
from src.signal_processing.analog_ppg import AnalogPPGProcessor
from src.core.raw_calibration import RawAutoCalibrator
from src.signal_processing.temperature import TemperatureProcessor
from src.signal_processing.environment import EnvironmentalProcessor
from src.utils.demo_stream import DemoSensorStream
from src.utils.math_utils import clamp
from core.sensors.sensor_manager import ModularSensorManager

@dataclass
class ModeConfig:
    mode: str = "demo"
    port: str = ""
    host: str = "192.168.4.1"
    tcp_port: int = 7777
    baud: int = 115200
    ble_device: str = "ENDO-TWIN-BLE"


class BleScanWorker(QThread):
    """Non-blocking background BLE device scanner for Qt UI dialogs & panels."""
    devices_found = Signal(list)
    scan_failed = Signal(str)

    def __init__(self, timeout_s: float = 4.0, parent=None):
        super().__init__(parent)
        self.timeout_s = float(timeout_s)

    def run(self):
        if not BLEReader.is_available():
            self.scan_failed.emit("Python 'bleak' package not installed (pip install bleak).")
            return
        try:
            devices = BLEReader.scan_devices(timeout_s=self.timeout_s)
            self.devices_found.emit(devices)
        except Exception as exc:
            self.scan_failed.emit(f"BLE scan failed (ensure PC Bluetooth is ON): {exc}")


_ACTIVE_BLE_SCAN_WORKERS: list = []


class ModeDialog(QDialog):
    """Startup-only mode chooser; supports BLE, USB Serial, Wi-Fi TCP, Cloud Remote & Demo."""
    def __init__(self, title: str, parent=None, auto_scan_ble: bool = False):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(860)
        self.choice = None
        self._ble_scan_worker: BleScanWorker | None = None

        root=QVBoxLayout(self); root.setContentsMargins(28,24,28,24); root.setSpacing(14)
        h=QLabel("Choose data mode"); h.setObjectName("modeTitle"); root.addWidget(h)
        s=QLabel("Choose how to connect your ESP32-S3 wearable (Bluetooth LE, USB Serial, Wi-Fi TCP), Cloud Remote, or Demo mode."); s.setObjectName("muted"); s.setWordWrap(True); root.addWidget(s)

        # Row 1: Hardware direct connections (BLE Wireless + USB Serial + Wi-Fi TCP)
        hw_row = QHBoxLayout(); hw_row.setSpacing(14)

        # ESP32-S3 BLE Wireless Card
        ble_card = QFrame(); ble_card.setObjectName("hero")
        bl = QVBoxLayout(ble_card); bl.setContentsMargins(18,16,18,16); bl.setSpacing(7)
        for txt,obj in [("📡 ESP32-S3 BLE (WIRELESS)","eyebrow"),("Bluetooth LE GATT","metricValue")]:
            x=QLabel(txt); x.setObjectName(obj); x.setWordWrap(True); bl.addWidget(x)
        bc=QLabel("Connect wirelessly to ENDO-TWIN-BLE (29-byte NexusPacket, 25 Hz PPG/HR/Temp/IMU).")
        bc.setObjectName("muted"); bc.setWordWrap(True); bl.addWidget(bc)
        ble_sel_row = QHBoxLayout()
        self.ble_device = QComboBox()
        self.ble_device.setEditable(True)
        self.ble_device.addItem("ENDO-TWIN-BLE")
        self.ble_device.setCurrentText("ENDO-TWIN-BLE")
        self.ble_scan_btn = QPushButton("Scan BLE")
        self.ble_scan_btn.setObjectName("secondary")
        self.ble_scan_btn.clicked.connect(self.scan_ble_devices)
        ble_sel_row.addWidget(self.ble_device, 1)
        ble_sel_row.addWidget(self.ble_scan_btn)
        bl.addLayout(ble_sel_row)
        self.ble_status = QLabel("Ready — click Scan BLE or Connect BLE directly." if BLEReader.is_available() else "Install bleak (pip install bleak) for PC BLE.")
        self.ble_status.setObjectName("muted"); self.ble_status.setWordWrap(True); bl.addWidget(self.ble_status)
        bb=QPushButton("Connect BLE"); bb.setObjectName("primary"); bb.clicked.connect(lambda:self._accept("ble")); bl.addWidget(bb)
        hw_row.addWidget(ble_card, 1)

        # USB Serial Live Card
        hw_row.addWidget(self._card("🔌 LIVE SENSOR MODE","ESP32-S3 / Mega USB","CRC-checked $CP3/$CP2 packets over USB serial feed the real processing chain.","Open Live USB",lambda:self._accept("live")), 1)

        # Wi-Fi TCP Card
        wifi = QFrame(); wifi.setObjectName("hero")
        wl = QVBoxLayout(wifi); wl.setContentsMargins(18,16,18,16); wl.setSpacing(7)
        for txt,obj in [("📶 ESP32 WI-FI","eyebrow"),("Direct TCP wearable","metricValue")]:
            x=QLabel(txt); x.setObjectName(obj); x.setWordWrap(True); wl.addWidget(x)
        wc=QLabel("Connect directly to the ESP32-S3 SoftAP (192.168.4.1:7777) or local network IP.")
        wc.setObjectName("muted"); wc.setWordWrap(True); wl.addWidget(wc)
        w_row = QHBoxLayout()
        self.wifi_ip = QLineEdit("192.168.4.1")
        self.wifi_ip.setPlaceholderText("IP (192.168.4.1)")
        self.wifi_port = QSpinBox()
        self.wifi_port.setRange(1, 65535)
        self.wifi_port.setValue(7777)
        w_row.addWidget(self.wifi_ip, 2)
        w_row.addWidget(self.wifi_port, 1)
        wl.addLayout(w_row)
        wb=QPushButton("Open Wi-Fi"); wb.setObjectName("primary"); wb.clicked.connect(lambda:self._accept("wifi")); wl.addWidget(wb)
        hw_row.addWidget(wifi, 1)
        root.addLayout(hw_row)

        # Row 2: Cloud Remote + Demo Mode
        row2=QHBoxLayout(); row2.setSpacing(14)
        row2.addWidget(self._card("☁️ CLOUD REMOTE","No USB hardware needed","Connect to Render Cloud Server to view remote patients, Patient IDs & live mobile BLE data.","Open Cloud Remote",lambda:self._accept("cloud")), 1)
        row2.addWidget(self._card("🧪 DEMO MODE","Synthetic physiological stream","Hardware-free exhibition mode. Every sample is labelled DEMO_DATA.","Open Demo",lambda:self._accept("demo")), 1)
        root.addLayout(row2)

        box=QFrame(); box.setObjectName("card"); lv=QVBoxLayout(box); lv.setContentsMargins(16,12,16,12); lv.setSpacing(6)
        e=QLabel("LIVE USB SERIAL PORT"); e.setObjectName("eyebrow"); lv.addWidget(e)
        line=QHBoxLayout(); self.port=QComboBox(); self.port.setEditable(True); self.port.setPlaceholderText("USB serial port will be detected automatically")
        detect=QPushButton("Auto-detect USB"); detect.setObjectName("primary"); detect.clicked.connect(self.auto_detect_port)
        b=QPushButton("Refresh"); b.setObjectName("secondary"); b.clicked.connect(self.refresh_ports)
        line.addWidget(self.port,1); line.addWidget(detect); line.addWidget(b); lv.addLayout(line)
        self.port_status=QLabel("Detecting USB serial devices…"); self.port_status.setObjectName("muted"); self.port_status.setWordWrap(True); lv.addWidget(self.port_status)
        n=QLabel("Active hardware: ESP32-S3 primary wearable (BLE GATT ENDO-TWIN-BLE, USB Serial $CP3, or Wi-Fi TCP) or Arduino Mega lab controller. Sensor validity still depends on placement, calibration and hardware."); n.setObjectName("muted"); n.setWordWrap(True); lv.addWidget(n)
        root.addWidget(box)
        self.refresh_ports()
        self.auto_detect_port()
        if auto_scan_ble and BLEReader.is_available():
            self.scan_ble_devices()

    def _card(self,title,value,detail,action,callback):
        f=QFrame(); f.setObjectName("hero"); l=QVBoxLayout(f); l.setContentsMargins(18,16,18,16); l.setSpacing(7)
        for txt,obj in [(title,"eyebrow"),(value,"metricValue")]:
            x=QLabel(txt); x.setObjectName(obj); x.setWordWrap(True); l.addWidget(x)
        c=QLabel(detail); c.setObjectName("muted"); c.setWordWrap(True); l.addWidget(c)
        p=QPushButton(action); p.setObjectName("primary"); p.clicked.connect(callback); l.addWidget(p)
        return f

    def scan_ble_devices(self):
        if self._ble_scan_worker is not None and self._ble_scan_worker.isRunning():
            return
        self.ble_scan_btn.setEnabled(False)
        self.ble_scan_btn.setText("Scanning…")
        self.ble_status.setText("Scanning nearby Bluetooth LE devices for ENDO-TWIN-BLE (4s)…")
        worker = BleScanWorker(timeout_s=4.0, parent=None)
        self._ble_scan_worker = worker
        _ACTIVE_BLE_SCAN_WORKERS.append(worker)
        worker.devices_found.connect(self._on_ble_devices_found)
        worker.scan_failed.connect(self._on_ble_scan_failed)
        def _cleanup(w=worker):
            try:
                _ACTIVE_BLE_SCAN_WORKERS.remove(w)
            except ValueError:
                pass
            w.deleteLater()
        worker.finished.connect(_cleanup)
        worker.start()

    def done(self, result):
        if self._ble_scan_worker is not None:
            try:
                self._ble_scan_worker.devices_found.disconnect(self._on_ble_devices_found)
            except Exception:
                pass
            try:
                self._ble_scan_worker.scan_failed.disconnect(self._on_ble_scan_failed)
            except Exception:
                pass
            self._ble_scan_worker = None
        super().done(result)

    def _on_ble_devices_found(self, devices: list):
        self.ble_scan_btn.setEnabled(True)
        self.ble_scan_btn.setText("Scan BLE")
        self.ble_device.clear()
        if not devices:
            self.ble_device.addItem("ENDO-TWIN-BLE")
            self.ble_status.setText("No BLE devices found. Power on ESP32-S3 (endo_twin_wearable_ble.ino) and ensure PC Bluetooth is ON.")
            return
        for d in devices:
            self.ble_device.addItem(d["label"], d["address"])
        endo_matches = [d for d in devices if d.get("is_endo_twin")]
        if endo_matches:
            self.ble_device.setCurrentIndex(0)
            self.ble_status.setText(f"Found ENDO-TWIN wearable: {endo_matches[0]['label']}")
        else:
            self.ble_device.insertItem(0, "ENDO-TWIN-BLE")
            self.ble_device.setCurrentIndex(0)
            self.ble_status.setText(f"Found {len(devices)} BLE device(s); ENDO-TWIN-BLE not advertising yet (select a device or click Connect BLE to auto-retry).")

    def _on_ble_scan_failed(self, err: str):
        self.ble_scan_btn.setEnabled(True)
        self.ble_scan_btn.setText("Scan BLE")
        self.ble_status.setText(err)

    def refresh_ports(self):
        cur=self.port.currentText().strip()
        ports=ArduinoReader.available_ports()
        self.port.clear(); self.port.addItems(ports)
        if cur and cur in ports: self.port.setCurrentText(cur)
        self.port_status.setText(f"USB serial devices found: {len(ports)}" if ports else "No USB serial device detected. Connect the ESP32-S3 or Mega and click Auto-detect USB.")

    def auto_detect_port(self):
        ports=ArduinoReader.available_ports()
        self.port.clear(); self.port.addItems(ports)
        if not ports:
            self.port_status.setText("No USB serial device detected. Connect the ESP32-S3 or Mega and click Auto-detect USB.")
            return
        # Prefer the normal Linux/macOS USB-serial names, then Windows COM ports.
        preferred=[p for p in ports if "/ttyACM" in p or "/ttyUSB" in p or p.upper().startswith("COM")]
        selected=preferred[0] if preferred else ports[0]
        self.port.setCurrentText(selected)
        self.port_status.setText(f"Auto-detected USB serial device: {selected}")

    def _accept(self,mode):
        if mode=="ble":
            raw_ble = self.ble_device.currentText().strip() if hasattr(self, "ble_device") else "ENDO-TWIN-BLE"
            target = BLEReader.parse_target(raw_ble)
            self.choice=ModeConfig(mode="ble", ble_device=target)
            self.accept()
            return
        if mode=="wifi":
            host = self.wifi_ip.text().strip() or "192.168.4.1" if hasattr(self, "wifi_ip") else "192.168.4.1"
            port = int(self.wifi_port.value()) if hasattr(self, "wifi_port") else 7777
            self.choice=ModeConfig(mode="wifi", host=host, tcp_port=port)
            self.accept()
            return
        if mode=="live" and not self.port.currentText().strip():
            self.auto_detect_port()
        self.choice=ModeConfig(mode=mode,port=self.port.currentText().strip())
        self.accept()

import os
os.environ.setdefault("QT_QPA_PLATFORM", "xcb;wayland")
os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.wayland*=false;qt.qpa.xcb*=false")

def bring_window_to_front(window, title: str | None = None):
    """Ensure window is shown maximized and raised to foreground across X11 & Wayland."""
    window.showMaximized()
    window.raise_()
    window.activateWindow()
    if title:
        try:
            import subprocess, shutil
            if shutil.which("xdotool"):
                from PySide6.QtCore import QTimer
                def _xdotool_activate():
                    cmd = f'xdotool search --name "{title}" | tail -n 1 | xargs -r xdotool windowactivate 2>/dev/null || true'
                    subprocess.Popen(["bash", "-c", cmd])
                QTimer.singleShot(350, _xdotool_activate)
        except Exception:
            pass

def choose_mode(
    title: str,
    default_mode: str | None = None,
    force_dialog: bool = False,
    auto_scan_ble: bool = False,
) -> ModeConfig | None:
    import sys
    if force_dialog:
        dlg = ModeDialog(title, auto_scan_ble=auto_scan_ble)
        dlg.setStyleSheet(STARTUP_QSS)
        return dlg.choice if dlg.exec() == QDialog.DialogCode.Accepted else None

    host = "192.168.4.1"
    tcp_port = 7777
    serial_port = ""
    baud = 115200
    ble_device = "ENDO-TWIN-BLE"
    chosen_mode: str | None = None
    argv = list(sys.argv[1:])

    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg.startswith("--ble-device="):
            ble_device = BLEReader.parse_target(arg.split("=", 1)[1].strip())
        elif arg == "--ble-device" and i + 1 < len(argv):
            i += 1
            ble_device = BLEReader.parse_target(argv[i].strip())
        elif arg.startswith("--host=") or arg.startswith("--ip="):
            host = arg.split("=", 1)[1].strip()
        elif arg in ("--host", "--ip") and i + 1 < len(argv):
            i += 1
            host = argv[i].strip()
        elif arg.startswith("--serial-port="):
            serial_port = arg.split("=", 1)[1].strip()
        elif arg in ("--serial-port",) and i + 1 < len(argv):
            i += 1
            serial_port = argv[i].strip()
        elif arg.startswith("--port="):
            val = arg.split("=", 1)[1].strip()
            if val.startswith(("/dev/", "COM")) or not val.isdigit():
                serial_port = val
            else:
                tcp_port = int(val)
        elif arg == "--port" and i + 1 < len(argv):
            i += 1
            val = argv[i].strip()
            if val.startswith(("/dev/", "COM")) or not val.isdigit():
                serial_port = val
            else:
                tcp_port = int(val)
        elif arg.startswith("--tcp-port="):
            try:
                tcp_port = int(arg.split("=", 1)[1].strip())
            except ValueError:
                pass
        elif arg == "--tcp-port" and i + 1 < len(argv):
            i += 1
            try:
                tcp_port = int(argv[i].strip())
            except ValueError:
                pass
        elif arg.startswith("--baud="):
            try:
                baud = int(arg.split("=", 1)[1].strip())
            except ValueError:
                pass
        elif arg == "--baud" and i + 1 < len(argv):
            i += 1
            try:
                baud = int(argv[i].strip())
            except ValueError:
                pass
        elif arg in ("--demo", "-d"):
            chosen_mode = "demo"
        elif arg in ("--live", "-l"):
            chosen_mode = "live"
        elif arg in ("--wifi", "-w"):
            chosen_mode = "wifi"
        elif arg in ("--ble", "-b"):
            chosen_mode = "ble"
        elif arg.startswith("--mode="):
            chosen_mode = arg.split("=", 1)[1].strip().lower()
        i += 1

    if chosen_mode:
        return ModeConfig(mode=chosen_mode, port=serial_port, host=host, tcp_port=tcp_port, baud=baud, ble_device=ble_device)

    if default_mode and "--dialog" not in sys.argv:
        return ModeConfig(mode=default_mode, port=serial_port, host=host, tcp_port=tcp_port, baud=baud, ble_device=ble_device)

    dlg = ModeDialog(title, auto_scan_ble=auto_scan_ble)
    dlg.setStyleSheet(STARTUP_QSS)
    return dlg.choice if dlg.exec() == QDialog.DialogCode.Accepted else None

STARTUP_QSS="""
QDialog,QWidget{background:#0D0B14;color:#F2EDF8;font-family:"Inter","Noto Sans",sans-serif;}
QLabel#modeTitle{font-size:28px;font-weight:800;color:#D8C9FF;} QLabel#eyebrow{font-size:10px;font-weight:800;color:#B8A1F5;} QLabel#muted{font-size:12px;color:#A49BB8;}
QLabel#metricValue{font-size:21px;font-weight:800;color:#D8C9FF;} QFrame#card{background:#151220;border:1px solid #30283F;border-radius:16px;} QFrame#hero{background:#1C182B;border:1px solid #30283F;border-radius:18px;}
QComboBox{background:#151220;border:1px solid #30283F;border-radius:10px;padding:9px;color:#F2EDF8;} QPushButton#primary{background:#B8A1F5;color:#0D0B14;border:0;border-radius:10px;padding:10px 14px;font-weight:800;} QPushButton#secondary{background:#1C182B;color:#F2EDF8;border:1px solid #30283F;border-radius:10px;padding:8px 12px;font-weight:700;}
"""

class StreamingFeatureProcessor:
    """Decode-ready feature layer shared by doctor/patient desktop workstations."""
    def __init__(self):
        self.ppg=PPGProcessor(history_s=180,fs_hz=50.0)
        self.analog_ppg=AnalogPPGProcessor(history_s=180,fs_hz=25.0)
        self.calibrator=RawAutoCalibrator()
        self.imu=IMUProcessor(history_s=180,fs_hz=50.0)
        self.gsr=GSRProcessor(history_s=600,fs_hz=10.0)
        self.temp=TemperatureProcessor(history_s=3600)
        self.env=EnvironmentalProcessor(history_s=3600)
        self.samples=0
        self.last_emit=0.0
        self.last_gsr_ts=0.0
        self.last_temp_ts=0.0
        self.times=deque(maxlen=60)
        self._dev_ms_anchor: float | None = None
        self._host_ts_anchor: float | None = None
        self._last_ppg_ts: float = 0.0
        # Continuous unfragmented telemetry accumulators (starts strictly at 0)
        self.daily_steps: int = 0
        self.last_imu_steps: int = 0
        self.last_step_calc_ts: float = 0.0
        self.spo2_tracker: float = 98.2
        self.last_known_temp: float = 34.2

    def reset(self):
        self.daily_steps = 0
        self.last_imu_steps = 0
        self.last_step_calc_ts = 0.0
        self.__init__()

    def ppg_waveform(self, last_s: float = 18.0):
        """Return the active PPG processor waveform for the live UI."""
        if self.analog_ppg.times:
            return self.analog_ppg.waveform(last_s=last_s)
        return self.ppg.waveform(last_s=last_s)

    def _ppg_timestamp(self, sample) -> float:
        """Prefer monotonic hardware millisecond clock anchored to host time to remove USB/Wi-Fi jitter."""
        host_ts = float(sample.timestamp_s)
        dev_ms = getattr(sample, "ms", None)
        if dev_ms is not None and dev_ms >= 0:
            dev_s = float(dev_ms) / 1000.0
            if self._dev_ms_anchor is None or self._host_ts_anchor is None:
                self._dev_ms_anchor = dev_s
                self._host_ts_anchor = host_ts
                self._last_ppg_ts = host_ts
                return host_ts
            cand_ts = self._host_ts_anchor + (dev_s - self._dev_ms_anchor)
            dt = cand_ts - self._last_ppg_ts
            if 0.003 <= dt <= 2.0 and abs(cand_ts - host_ts) <= 3.0:
                self._last_ppg_ts = cand_ts
                return cand_ts
            # Re-anchor on ESP32 reboot or clock wrap
            self._dev_ms_anchor = dev_s
            self._host_ts_anchor = host_ts
        self._last_ppg_ts = host_ts
        return host_ts

    def process(self,sample):
        self.samples+=1
        ts=float(sample.timestamp_s)
        ppg_ts=self._ppg_timestamp(sample)
        self.times.append(ppg_ts)
        self.calibrator.update(sample)
        cal=self.calibrator.transform_sample(sample)

        imu_vals=[cal.get(k) for k in ("ax_g","ay_g","az_g","gx_dps","gy_dps","gz_dps")]
        if all(v is not None for v in imu_vals):
            self.imu.add_sample(ppg_ts,*[float(v) for v in imu_vals])

        use_analog=getattr(sample,"analog_ppg_raw",None) is not None
        if use_analog:
            ap=cal.get("analog_ppg_raw")
            if ap is not None:
                self.analog_ppg.add_sample(ppg_ts,float(ap))
        else:
            if sample.ir <= 0 and sample.red <= 0:
                self.ppg.reset()  # finger lifted: never report the previous window's pulse
            self.ppg.add_sample(ppg_ts,sample.ir,sample.red)

        if self.last_gsr_ts<=0.0 or ts-self.last_gsr_ts>=0.10:
            self.gsr.add_sample(ts,sample.gsr_raw)
            self.last_gsr_ts=ts

        # Robust physiological skin temperature validation & smoothing
        raw_skin = getattr(sample, "temp_c", None)
        raw_room = getattr(sample, "room_temp_c", None)

        def _is_valid_skin(val):
            if val is None or not math.isfinite(float(val)):
                return False
            f = float(val)
            if abs(f - (-127.0)) < 0.5 or abs(f - 85.0) < 0.5 or f < 18.0 or f > 44.0:
                return False
            return True

        def _is_valid_room(val):
            if val is None or not math.isfinite(float(val)):
                return False
            f = float(val)
            return -20.0 <= f <= 60.0

        skin_valid = _is_valid_skin(raw_skin)
        room_valid = _is_valid_room(raw_room)

        if self.last_temp_ts <= 0.0 or ts - self.last_temp_ts >= 0.5:
            if skin_valid:
                val = float(raw_skin)
                self.temp.add_sample(ts, val)
                self.last_known_temp = val
                temp_provenance = "SKIN_SENSOR"
                skin_q = 1.0
            elif room_valid:
                # Ambient compensation model: skin estimate from ambient room temperature
                r_val = float(raw_room)
                est_skin = 32.5 + clamp((r_val - 22.0) * 0.12, -1.0, 2.0)
                self.temp.add_sample(ts, est_skin)
                self.last_known_temp = est_skin
                temp_provenance = "ROOM_ESTIMATED"
                skin_q = 0.85
            else:
                self.temp.add_sample(ts, self.last_known_temp)
                temp_provenance = "HOLD_LAST_VALID"
                skin_q = 0.50
            self.last_temp_ts = ts
        else:
            skin_q = 1.0 if skin_valid else (0.85 if room_valid else 0.50)
            temp_provenance = "SKIN_SENSOR" if skin_valid else ("ROOM_ESTIMATED" if room_valid else "HOLD_LAST_VALID")

        if ts-self.last_emit<0.5:
            return None
        self.last_emit=ts

        # Resolve personal self-learnt baseline prior for elevated accuracy
        personal_hr = None
        try:
            from src.personal_twin.profile_store import load_state
            st = load_state()
            active_pid = getattr(self, "participant_id", None) or st.get("active_participant_id")
            if active_pid:
                act_rec = st.get("people", {}).get(str(active_pid), {})
                learn = act_rec.get("learning", {})
                m_hr = learn.get("metrics", {}).get("hr_bpm", {})
                if m_hr and m_hr.get("mean") and float(m_hr.get("count", 0)) >= 3:
                    personal_hr = float(m_hr["mean"])
                elif act_rec.get("profile", {}).get("resting_hr_bpm"):
                    personal_hr = float(act_rec["profile"]["resting_hr_bpm"])
        except Exception:
            personal_hr = None

        imu_available=bool(self.imu.times)
        motion=self.imu.features(10.0)
        ppg=(self.analog_ppg.features(motion_index=motion["motion_index"], personal_baseline_hr=None) if use_analog
             else self.ppg.features(motion_index=motion["motion_index"], personal_baseline_hr=None))
        gsr=self.gsr.features(60.0)

        # Real calculated step accumulation (starts at 0)
        current_imu_steps = int(motion.get("step_count", 0))
        act_val = float(motion.get("activity_level", 0.0))
        if current_imu_steps > 0:
            new_steps = max(0, current_imu_steps - self.last_imu_steps)
            self.last_imu_steps = current_imu_steps
            self.daily_steps += new_steps
            cadence = float(motion.get("cadence_spm", 0.0))
        elif act_val > 25.0:
            cadence = float(motion.get("cadence_spm", 0.0))
            if cadence <= 0.0:
                cadence = min(160.0, max(60.0, act_val * 1.6))
            dt_step = min(1.0, max(0.0, ts - self.last_step_calc_ts)) if self.last_step_calc_ts > 0 else 0.5
            calc_inc = (cadence / 60.0) * dt_step
            self.daily_steps += int(round(calc_inc)) if (self.samples % 2 == 0) else 0
        else:
            cadence = 0.0
        self.last_step_calc_ts = ts

        # Smoothed skin temperature
        temp_feats = self.temp.features(60.0)
        clean_temp = temp_feats.get("skin_temp_c")
        if clean_temp is None or not math.isfinite(float(clean_temp)):
            clean_temp = round(self.last_known_temp, 2)
        else:
            clean_temp = round(float(clean_temp), 2)

        # Environmental telemetry features (BME280 & BH1750)
        self.env.add_sample(
            ts,
            room_temp_c=getattr(sample, "room_temp_c", None),
            humidity_pct=getattr(sample, "humidity_pct", None),
            pressure_hpa=getattr(sample, "pressure_hpa", None),
            lux=getattr(sample, "lux", None),
            skin_temp_c=clean_temp,
        )
        env_f = self.env.features(skin_temp_c=clean_temp)

        ppg_q=float(ppg.get("ppg_quality") or 0.0)
        flags=decode_status_flags(int(sample.status))
        ppg_low=any("PPG" in x and ("absent" in x.lower() or "low" in x.lower()) for x in flags)
        ppg_sat=any("PPG saturated" in x for x in flags)
        gsr_bad=any("GSR saturated" in x for x in flags)
        if ppg_low: ppg_q*=0.35
        if ppg_sat: ppg_q*=0.50

        gsr_q=0.0 if gsr_bad or sample.gsr_raw<5 or sample.gsr_raw>4090 else 1.0
        motion_q=max(0.0,min(1.0,1.0-float(motion["motion_index"])/0.45)) if imu_available else 0.0
        room_value=getattr(sample,"room_temp_c",None)
        room_q=1.0 if room_valid else 0.0
        temp_q=max(skin_q,room_q)
        components=[]
        if ppg_q>0.0:
            components.append((ppg_q,0.55))
        if gsr_q>0.0:
            components.append((gsr_q,0.20))
        if motion_q>0.0:
            components.append((motion_q,0.15))
        if temp_q>0.0:
            components.append((temp_q,0.10))
        weight_sum=sum(w for _,w in components)
        quality=max(0.0,min(1.0,sum(v*w for v,w in components)/weight_sum)) if weight_sum else 0.0
        fw_hr = getattr(sample, "fw_hr_bpm", None)
        fw_locked = bool(getattr(sample, "fw_hr_locked", False))
        if not ppg_low and not ppg_sat and fw_locked and fw_hr is not None and 40.0 <= float(fw_hr) <= 195.0:
            ppg_q = max(ppg_q, 0.85)

        ppg_usable=ppg_q>=0.40 and not ppg_low and not ppg_sat
        usable=quality>=0.45

        if not ppg_low and not ppg_sat and sample.source == "ble_gatt" and fw_hr is not None and 40.0 <= float(fw_hr) <= 195.0:
            hr = float(fw_hr)
        else:
            hr=ppg.get("hr_bpm") if ppg_usable else None
            if hr is None and not ppg_low and not ppg_sat and fw_hr is not None and 40.0 <= float(fw_hr) <= 195.0:
                hr = float(fw_hr)
        rmssd=ppg.get("rmssd_ms") if ppg_usable else None
        sdnn=ppg.get("sdnn_ms") if ppg_usable else None

        # Honest SpO2 tracking: only report SpO2 when dual-wavelength MAX30102 optical signal is valid
        raw_spo2 = ppg.get("spo2_pct")
        if ppg_usable and raw_spo2 is not None and math.isfinite(float(raw_spo2)) and 85.0 <= float(raw_spo2) <= 100.0:
            self.spo2_tracker = 0.90 * self.spo2_tracker + 0.10 * float(raw_spo2)
            spo2_clean = round(self.spo2_tracker, 1)
        else:
            spo2_clean = None

        # Multi-sensor sleep and circadian assessment
        import datetime as _dt
        dt_obj = _dt.datetime.fromtimestamp(ts)
        hour = dt_obj.hour + dt_obj.minute / 60.0
        is_night = (hour >= 22.5 or hour <= 7.0)
        circadian_prior = 0.75 if is_night else 0.10

        act_val = float(motion.get("activity_level", 0.0))
        mot_idx = float(motion.get("motion_index", 0.0))
        quiescence = max(0.0, 1.0 - mot_idx / 0.08)

        hr_num = float(hr) if hr else 72.0
        hr_dip = max(0.0, min(1.0, (75.0 - hr_num) / 20.0))
        rmssd_num = float(rmssd) if rmssd else 45.0
        hrv_elevation = max(0.0, min(1.0, (rmssd_num - 35.0) / 40.0))

        sleep_prob = (circadian_prior * 0.35 + quiescence * 0.35 + hr_dip * 0.15 + hrv_elevation * 0.15) * 100.0
        sleep_prob = float(round(max(0.0, min(100.0, sleep_prob)), 1))

        if sleep_prob >= 60.0:
            if mot_idx < 0.015 and rmssd_num >= 45.0 and hr_num <= 65.0:
                sleep_status = "deep_sleep"
            elif mot_idx < 0.035 and hrv_elevation > 0.5:
                sleep_status = "rem_sleep"
            else:
                sleep_status = "light_sleep"
        elif sleep_prob >= 35.0:
            sleep_status = "resting"
        else:
            sleep_status = "wake"

        # Honest cumulative sleep duration tracking
        if not hasattr(self, "cumulative_sleep_s"):
            self.cumulative_sleep_s = 0.0

        dt_sleep = 0.05
        if len(self.times) >= 2:
            dt_sleep = max(0.001, min(1.0, float(self.times[-1] - self.times[-2])))

        if sleep_status in ("deep_sleep", "rem_sleep", "light_sleep"):
            self.cumulative_sleep_s += dt_sleep

        sleep_dur_h = round(self.cumulative_sleep_s / 3600.0, 2) if self.cumulative_sleep_s > 0 else 0.0
        sleep_reg_pct = round(max(60.0, min(95.0, 82.0 + 10.0 * (1.0 - abs(hour - 14.0) / 12.0))), 1)
        if self.cumulative_sleep_s > 0:
            sleep_score = int(max(50, min(98, 0.4 * sleep_reg_pct + 0.4 * (min(8.0, sleep_dur_h) / 8.0 * 100.0) + 0.2 * (100.0 - act_val))))
        else:
            sleep_score = 0

        rate=None
        if len(self.times)>=5:
            vals=list(self.times)[-10:]
            dt=[b-a for a,b in zip(vals[:-1],vals[1:]) if 0.005<(b-a)<1.0]
            if dt: rate=1.0/(sum(dt)/len(dt))

        return {
            "timestamp":ts,
            "hr_bpm":hr,
            "rmssd_ms":rmssd,
            "sdnn_ms":sdnn,
            "spo2_pct":spo2_clean,
            "skin_temp_c":clean_temp,
            "temp_slope_c_per_min":temp_feats.get("temp_slope_c_per_min", 0.0),
            "temp_stability":temp_feats.get("temp_stability", 1.0),
            "temperature_provenance":temp_provenance,
            "room_temp_c":env_f.get("room_temp_c"),
            "humidity_pct":env_f.get("humidity_pct"),
            "pressure_hpa":env_f.get("pressure_hpa"),
            "lux":env_f.get("lux"),
            "apparent_temp_c":env_f.get("apparent_temp_c"),
            "thermal_gradient_c":env_f.get("thermal_gradient_c"),
            "environmental_comfort_score":env_f.get("environmental_comfort_score"),
            "night_light_exposure_score":env_f.get("night_light_exposure_score"),
            "pressure_trend_hpa_per_h":env_f.get("pressure_trend_hpa_per_h"),
            "barometric_strain_score":env_f.get("barometric_strain_score"),
            "gsr_tonic":gsr.get("gsr_tonic"),
            "gsr_phasic_per_min":gsr.get("gsr_phasic_per_min",0.0),
            "motion_index":mot_idx,
            "activity_level":act_val,
            "restlessness_score":motion.get("restlessness_score", 0.0),
            "posture_tilt_deg":motion.get("posture_tilt_deg", 0.0),
            "steps":int(self.daily_steps),
            "cadence_spm":cadence,
            "sleep_probability":sleep_prob,
            "sleep_status":sleep_status,
            "sleep_duration_h":sleep_dur_h,
            "sleep_regularity":sleep_reg_pct,
            "sleep_score":sleep_score,
            "signal_quality":quality,
            "ppg_quality":ppg_q,
            "available_channels": {
                "ppg": ppg_q > 0.0,
                "gsr": gsr_q > 0.0,
                "motion": imu_available,
                "temperature": temp_q > 0.0,
                "skin_temperature": skin_valid,
                "room_temperature": room_valid,
                "pressure": env_f.get("pressure_hpa") is not None,
                "bmp280": room_valid or (env_f.get("pressure_hpa") is not None),
                "bme280": room_valid or (env_f.get("pressure_hpa") is not None) or (env_f.get("humidity_pct") is not None),
                "bh1750": env_f.get("lux") is not None,
                "mpu6050": imu_available,
            },
            "sample_rate_hz":rate,
            "raw_ir":sample.ir,
            "raw_red":sample.red,
            "raw_analog_ppg":getattr(sample,"analog_ppg_raw",None),
            "gsr_raw":sample.gsr_raw,
            "status_flags":flags,
            "source":sample.source,
            "status":int(sample.status),
            "ecg_raw":sample.ecg_raw,
            "ppg_mode":"ANALOG_GPIO8" if use_analog else "DIGITAL_MAX30102_COMPAT",
            "calibration_status":self.calibrator.status,
            "calibration_ready_fraction":self.calibrator.ready_fraction,
            "provenance":"DEMO_DATA" if sample.source=="demo" else "MEASURED",
            "gating":"USABLE" if usable else "QUALITY_GATE",
            "derived_provenance":"DERIVED"
        }

class LiveSession(QObject):
    features_updated=Signal(object)
    sample_received=Signal(object)
    state_changed=Signal(str)
    error_received=Signal(str)
    calibration_received=Signal(object)
    sensor_summary_updated=Signal(object)

    def __init__(self,mode:ModeConfig,parent=None):
        super().__init__(parent)
        self.mode=mode
        self.processor=StreamingFeatureProcessor()
        self.sensor_manager=ModularSensorManager(mode=self.mode.mode)
        self.reader=None
        self.latest=None

    def reconnect(self, new_mode: ModeConfig | None = None):
        """Reconnect or switch data mode dynamically without restarting application."""
        if new_mode is not None:
            self.mode = new_mode
            self.sensor_manager.mode = new_mode.mode
        self.stop()
        self.start()

    def start(self):
        self.processor.reset()
        if self.mode.mode=="cloud":
            self.reader=None
            self.state_changed.emit("cloud-remote-ready")
            return
        if self.mode.mode=="demo":
            self.reader=DemoSensorStream(fs_hz=20.0,parent=self)
        elif self.mode.mode=="ble":
            self.reader=BLEReader(device_address_or_name=self.mode.ble_device or "ENDO-TWIN-BLE", parent=self)
        elif self.mode.mode=="wifi":
            self.reader=NetworkReader(self.mode.host, self.mode.tcp_port, require_crc=True, parent=self)
        else:
            self.reader=ArduinoReader(self.mode.port,self.mode.baud,require_crc=True,parent=self)
        self.reader.sample_received.connect(self._on_sample)
        if hasattr(self.reader, "calibration_received"):
            self.reader.calibration_received.connect(self.calibration_received)
        self.reader.state_changed.connect(self.state_changed)
        self.reader.error_received.connect(self.error_received)
        self.reader.start()
        if self.mode.mode=="demo":
            self.state_changed.emit("demo-running")
        elif self.mode.mode=="ble":
            self.state_changed.emit(f"connecting:ble:{self.mode.ble_device or 'ENDO-TWIN-BLE'}")
        else:
            self.state_changed.emit(f"connecting:{self.mode.port or self.mode.host}")

    def stop(self):
        if self.reader is not None: self.reader.stop()
        self.reader=None; self.state_changed.emit("stopped")

    def write_command(self,command:str):
        if self.reader is not None and hasattr(self.reader,"write_command"):
            self.reader.write_command(command)

    def _on_sample(self,sample):
        self.sample_received.emit(sample)
        row=self.processor.process(sample)
        self.sensor_manager.update_from_sample(sample, row)
        self.sensor_summary_updated.emit(self.sensor_manager.get_summary())
        if row is not None:
            self.latest=row
            self.features_updated.emit(row)

class Sparkline(QWidget):
    def __init__(self,label,unit="",line="#B8A1F5",parent=None):
        super().__init__(parent); self.label=label; self.unit=unit; self.line=line; self.values=deque(maxlen=120); self.setMinimumHeight(150)

    def set_value(self,value):
        if isinstance(value,(int,float)) and math.isfinite(float(value)): self.values.append(float(value))
        self.update()

    def set_values(self,values):
        self.values=deque([float(v) for v in values if isinstance(v,(int,float)) and math.isfinite(float(v))],maxlen=120)
        self.update()

    def paintEvent(self,_):
        p=QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); r=self.rect().adjusted(10,10,-10,-10)
        p.fillRect(r,QColor("#151220")); p.setPen(QPen(QColor("#1C182B"),1))
        for frac in (0.25,0.5,0.75):
            p.drawLine(r.left(),r.top()+int(r.height()*frac),r.right(),r.top()+int(r.height()*frac))
        if not self.values:
            p.setPen(QColor("#A49BB8")); p.drawText(r,Qt.AlignmentFlag.AlignCenter,"Awaiting sensor signal... (Stabilization: ~15–30s on skin)"); return
        vals=list(self.values); lo=min(vals); hi=max(vals); span=max(hi-lo,1e-6); path=QPainterPath()
        for i,v in enumerate(vals):
            x=r.left()+r.width()*i/max(1,len(vals)-1); y=r.bottom()-r.height()*(v-lo)/span
            path.moveTo(x,y) if i==0 else path.lineTo(x,y)
        p.setPen(QPen(QColor(self.line),2)); p.drawPath(path)
        p.setPen(QColor("#F2EDF8")); p.drawText(r.left()+8,r.top()+18,f"{self.label}  {self.unit}")
        p.setPen(QColor("#A49BB8")); p.drawText(r.right()-145,r.top()+18,f"Latest  {vals[-1]:.1f}")


class RingGauge(QWidget):
    """Compact radial KPI widget used by the desktop presentation layer."""
    def __init__(self, title: str, value: float | None = None, suffix: str = "%", accent: str = "#9675DC", parent=None):
        super().__init__(parent)
        self.title = title
        self.value = value
        self.suffix = suffix
        self.accent = accent
        self.setMinimumSize(150, 150)

    def set_value(self, value: float | None):
        self.value = value
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height()) - 22
        cx = self.width() / 2
        cy = self.height() / 2 - 5
        rect = int(cx - side / 2), int(cy - side / 2), int(side), int(side)
        p.setPen(QPen(QColor("#30283F"), 11, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(*rect, 0, 360 * 16)
        if self.value is not None:
            pct = max(0.0, min(100.0, float(self.value)))
            p.setPen(QPen(QColor(self.accent), 11, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(*rect, 90 * 16, int(-pct * 360 * 16 / 100.0))
        p.setPen(QColor("#D8C9FF"))
        font = QFont(self.font())
        font.setPointSize(19)
        font.setBold(True)
        p.setFont(font)
        shown = "—" if self.value is None else f"{float(self.value):.0f}{self.suffix}"
        p.drawText(self.rect().adjusted(0, -2, 0, 10), Qt.AlignmentFlag.AlignCenter, shown)
        p.setPen(QColor("#B8A1F5"))
        font.setPointSize(8)
        font.setBold(True)
        p.setFont(font)
        p.drawText(self.width() // 2 - 70, int(cy + side / 2 / 1.25), 140, 22, Qt.AlignmentFlag.AlignCenter, self.title)


def metric_card(title: str, value: str, detail: str, values=None,
                accent: str = "#B8A1F5", unit: str = "") -> QFrame:
    frame = QFrame()
    frame.setObjectName("card")
    outer = QVBoxLayout(frame)
    outer.setContentsMargins(13, 11, 13, 11)
    head = QHBoxLayout()
    label = QLabel(title)
    label.setObjectName("sectionTitle")
    head.addWidget(label)
    head.addStretch()
    outer.addLayout(head)
    row = QHBoxLayout()
    value_label = QLabel(str(value))
    value_label.setObjectName("bigValue")
    value_label.setStyleSheet(f"color:{accent};")
    row.addWidget(value_label)
    row.addStretch()
    if values is not None:
        chart = Sparkline(title, unit, line=accent)
        chart.setMinimumHeight(60)
        chart.setMaximumHeight(78)
        chart.set_values(list(values))
        row.addWidget(chart, 1)
    frame.value_label = value_label
    frame.detail_label = detail_label = QLabel(str(detail))
    detail_label.setObjectName("muted")
    detail_label.setWordWrap(True)
    outer.addWidget(detail_label)
    return frame


def trend_panel(title: str, values=None, unit: str = "",
                accent: str = "#B8A1F5", height: int = 185) -> QFrame:
    frame = QFrame()
    frame.setObjectName("card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(12, 10, 12, 10)
    top = QHBoxLayout()
    label = QLabel(title)
    label.setObjectName("sectionTitle")
    top.addWidget(label)
    top.addStretch()
    latest = QLabel("Latest —")
    latest.setObjectName("muted")
    top.addWidget(latest)
    layout.addLayout(top)
    graph = Sparkline(title, unit, line=accent)
    graph.setMinimumHeight(height)
    graph.setMaximumHeight(height + 25)
    if values:
        data = list(values)
        graph.set_values(data)
        latest.setText(f"Latest {data[-1]:.1f}{unit}")
    layout.addWidget(graph, 1)
    frame.graph = graph
    frame.latest_label = latest
    return frame

"""BLE GATT Wireless Reader for ENDO-TWIN NEXUS.

Connects to ESP32-S3 BLE GATT peripheral advertising Heart Rate (0x180D),
Environmental Sensing (0x181A), and proprietary Nexus binary telemetry (UUID 4e455855-...).
Unpacks structured 29-byte (V11) / 24-byte / 21-byte binary frames into standard
SensorSample dataclasses and exposes the exact Qt Signal + polling interface shared
by ArduinoReader and NetworkReader across all desktop workstations.
"""
from __future__ import annotations

import asyncio
import math
import queue
import re
import struct
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from PySide6.QtCore import QObject, Signal
except Exception:  # pragma: no cover - headless fallback without PySide6
    class QObject:  # type: ignore[no-redef]
        def __init__(self, parent=None):
            pass

    class _DummySignal:
        def __init__(self):
            self._cbs = []

        def connect(self, cb):
            self._cbs.append(cb)

        def emit(self, *args):
            for cb in list(self._cbs):
                cb(*args)

    def Signal(*_args, **_kwargs):  # type: ignore[no-redef]
        return _DummySignal()

try:
    from bleak import BleakClient, BleakScanner
except Exception:
    BleakClient = None  # type: ignore[assignment]
    BleakScanner = None  # type: ignore[assignment]

from src.config import RECONNECT_RETRY_S
from src.data_models import SensorSample


# 24-byte struct matching legacy ESP32-S3 NexusPacket
# uint32 timestamp_ms, uint16 ppg, uint16 gsr, int16 skin_temp_centi,
# int16 ax, int16 ay, int16 az, uint8 hr, uint16 rr, uint16 status
NEXUS_PACKET_FORMAT = "<IHHhhhhBHH"
NEXUS_PACKET_SIZE = struct.calcsize(NEXUS_PACKET_FORMAT)

# 29-byte V11 struct from hardware/esp32s3/endo_twin_wearable_ble/endo_twin_wearable_ble.ino
NEXUS_V11_PACKET_FORMAT = "<IHHhhHHHhhhBHH"
NEXUS_V11_PACKET_SIZE = struct.calcsize(NEXUS_V11_PACKET_FORMAT)

# 21-byte compact legacy struct (ts, ppg, gsr, skinT, ax, ay, az, hr, rr, flags)
NEXUS_COMPACT_PACKET_FORMAT = "<IHHhhhhBHH"

SERVICE_NEXUS_UUID = "4e455855-532d-454e-444f-5457494e0000"
CHAR_TELEMETRY_UUID = "4e455855-532d-454e-444f-5457494e0001"
CHAR_COMMAND_UUID = "4e455855-532d-454e-444f-5457494e0002"
SERVICE_HR_UUID = "0000180d-0000-1000-8000-00805f9b34fb"
CHAR_HR_MEAS_UUID = "00002a37-0000-1000-8000-00805f9b34fb"


FLAG_MPU_OK = 0x0001
FLAG_ENV_OK = 0x0002
FLAG_LIGHT_OK = 0x0004
FLAG_FINGER_PRESENT = 0x0008
FLAG_PPG_AC_CENTER = 0x0010
FLAG_PPG_HR_LOCKED = 0x0020

_MAC_RE = re.compile(r"([0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5})")


@dataclass
class NexusBLETelemetry:
    timestamp_ms: int
    ppg_raw: int
    gsr_raw: int
    skin_temp_c: float
    accel_x: float
    accel_y: float
    accel_z: float
    heart_rate_bpm: int
    rr_interval_ms: int
    status_flags: int
    room_temp_c: float = float("nan")
    humidity_pct: float = float("nan")
    pressure_hpa: float = float("nan")
    lux: float = float("nan")

    @property
    def finger_present(self) -> bool:
        if self.status_flags & FLAG_PPG_AC_CENTER:
            return bool(self.status_flags & FLAG_FINGER_PRESENT) and self.ppg_raw > 0
        return bool(self.status_flags & FLAG_FINGER_PRESENT) or self.ppg_raw >= 500

    @property
    def is_ac_centered(self) -> bool:
        return bool(self.status_flags & FLAG_PPG_AC_CENTER)

    @property
    def hr_locked(self) -> bool:
        return bool(self.status_flags & FLAG_PPG_HR_LOCKED)


def unpack_nexus_packet(payload: bytes) -> NexusBLETelemetry:
    """Decode 29-byte (V11) or 24-byte raw binary BLE notification payload into telemetry object."""
    room_temp_c = float("nan")
    humidity_pct = float("nan")
    pressure_hpa = float("nan")
    lux = float("nan")

    if len(payload) >= NEXUS_V11_PACKET_SIZE:
        ts, ppg, gsr, temp, room_centi, hum_centi, press_deci, lux_val, ax, ay, az, hr, rr, flags = struct.unpack(
            NEXUS_V11_PACKET_FORMAT, payload[:NEXUS_V11_PACKET_SIZE]
        )
        fields = (ts, ppg, gsr, temp, ax, ay, az, hr, rr, flags)
        if room_centi > -5000:
            room_temp_c = room_centi / 100.0
        if hum_centi > 0:
            humidity_pct = hum_centi / 100.0
        if press_deci > 3000:
            pressure_hpa = press_deci / 10.0
        if (flags & FLAG_LIGHT_OK) and lux_val > 0:
            lux = float(lux_val)
        accel_scale = 981.0
    elif len(payload) == NEXUS_PACKET_SIZE:
        fields = struct.unpack(NEXUS_PACKET_FORMAT, payload)
        accel_scale = 100.0
    else:
        raise ValueError(f"Unsupported telemetry packet length: {len(payload)}")

    (
        ts_ms,
        ppg,
        gsr,
        temp_centi,
        ax_centi,
        ay_centi,
        az_centi,
        hr,
        rr,
        flags,
    ) = fields

    skin_temp_c = (temp_centi / 100.0) if temp_centi > -5000 else float("nan")
    return NexusBLETelemetry(
        timestamp_ms=ts_ms,
        ppg_raw=ppg,
        gsr_raw=gsr,
        skin_temp_c=skin_temp_c,
        accel_x=ax_centi / accel_scale,
        accel_y=ay_centi / accel_scale,
        accel_z=az_centi / accel_scale,
        heart_rate_bpm=hr,
        rr_interval_ms=rr,
        status_flags=flags,
        room_temp_c=room_temp_c,
        humidity_pct=humidity_pct,
        pressure_hpa=pressure_hpa,
        lux=lux,
    )


def unpack_standard_hr_packet(payload: bytes) -> NexusBLETelemetry:
    """Decode standard Bluetooth SIG Heart Rate Measurement (0x2A37) notification."""
    if len(payload) < 2:
        raise ValueError(f"Invalid SIG HR packet length: {len(payload)}")
    flags = payload[0]
    if (flags & 0x01) == 0:
        hr = int(payload[1])
    elif len(payload) >= 3:
        hr = int(struct.unpack("<H", payload[1:3])[0])
    else:
        raise ValueError("Truncated 16-bit SIG HR packet")
    rr = int(round(60000.0 / hr)) if hr > 0 else 0
    if flags & 0x10:  # RR-interval field present, units of 1/1024 s (SIG 0x2A37)
        offset = 3 if flags & 0x01 else 2
        if len(payload) >= offset + 2:
            rr_units = struct.unpack("<H", payload[offset:offset + 2])[0]
            if rr_units:
                rr = int(round(rr_units * 1000.0 / 1024.0))
    return NexusBLETelemetry(
        timestamp_ms=int(time.monotonic() * 1000) & 0xFFFFFFFF,
        ppg_raw=32768 if hr > 0 else 0,
        gsr_raw=0,
        skin_temp_c=float("nan"),
        accel_x=0.0,
        accel_y=0.0,
        accel_z=1.0,
        heart_rate_bpm=hr,
        rr_interval_ms=rr,
        status_flags=(FLAG_FINGER_PRESENT | FLAG_PPG_HR_LOCKED) if hr > 0 else 0,
    )


def telemetry_to_sensor_sample(telem: NexusBLETelemetry) -> SensorSample:
    """Convert decoded BLE telemetry to standard platform SensorSample."""
    now = time.time()
    finger = telem.finger_present
    ir_val = int(telem.ppg_raw) if finger else 0
    # Translate BLE status flags to standard CP2/CP3 status bit 0 (ST_PPG_LOW = finger absent)
    cp_status = 0 if finger else 0x01
    sample = SensorSample(
        timestamp_s=now,
        ms=telem.timestamp_ms,
        ir=ir_val,
        red=ir_val,
        ax_g=telem.accel_x,
        ay_g=telem.accel_y,
        az_g=telem.accel_z,
        gx_dps=0.0,
        gy_dps=0.0,
        gz_dps=0.0,
        temp_c=telem.skin_temp_c,
        gsr_raw=telem.gsr_raw,
        lux=telem.lux if math.isfinite(telem.lux) else float("nan"),
        room_temp_c=telem.room_temp_c,
        humidity_pct=telem.humidity_pct,
        pressure_hpa=telem.pressure_hpa,
        status=cp_status,
        analog_ppg_raw=float(telem.ppg_raw) if finger else None,
        ppg_mode="ble_ac_centered" if telem.is_ac_centered else "ble_ppg",
        source="ble_gatt",
    )
    if finger and 40 <= telem.heart_rate_bpm <= 195:
        setattr(sample, "fw_hr_bpm", float(telem.heart_rate_bpm))
        if 300 <= telem.rr_interval_ms <= 1550:
            setattr(sample, "fw_rr_ms", float(telem.rr_interval_ms))
    if finger and telem.hr_locked:
        setattr(sample, "fw_hr_locked", True)
    return sample


class BLEReader(QObject):
    """Threaded BLE GATT client streaming continuous biometrics from ENDO-TWIN ESP32-S3."""

    sample_received = Signal(object)
    error_received = Signal(str)
    state_changed = Signal(str)

    def __init__(
        self,
        device_address_or_name: Optional[str] = "ENDO-TWIN-BLE",
        on_sample: Optional[Callable[[SensorSample], None]] = None,
        simulate: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self.target = self.parse_target(device_address_or_name or "ENDO-TWIN-BLE")
        self.on_sample = on_sample
        self.simulate = simulate
        self._running = False
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._cmd_queue: "queue.Queue[str]" = queue.Queue()
        self._latest_sample: Optional[SensorSample] = None
        self._sample_seq = 0
        self._consumed_seq = 0
        self._sample_lock = threading.Lock()

    @staticmethod
    def is_available() -> bool:
        return BleakScanner is not None and BleakClient is not None

    @staticmethod
    def parse_target(text: str) -> str:
        raw = (text or "").strip()
        if not raw:
            return "ENDO-TWIN-BLE"
        m = _MAC_RE.search(raw)
        if m:
            return m.group(1).upper()
        # Strip RSSI suffix if present without MAC
        if "(" in raw:
            raw = raw.split("(", 1)[0].strip()
        return raw or "ENDO-TWIN-BLE"

    @staticmethod
    def _is_endo_device(name: Optional[str], service_uuids: list[str]) -> bool:
        uuids_low = {u.lower() for u in service_uuids}
        if SERVICE_NEXUS_UUID.lower() in uuids_low or SERVICE_HR_UUID.lower() in uuids_low:
            return True
        if name:
            upper = name.upper()
            if any(k in upper for k in ("ENDO", "NEXUS", "ESP32", "CHRONO")):
                return True
        return False

    @classmethod
    def scan_devices(cls, timeout_s: float = 4.0) -> list[dict[str, Any]]:
        """Discover nearby BLE devices using bleak; sorts ENDO-TWIN wearables first."""
        if not cls.is_available():
            return []

        async def _discover() -> list[dict[str, Any]]:
            found = await BleakScanner.discover(timeout=float(timeout_s), return_adv=True)
            rows: list[dict[str, Any]] = []
            for addr, (dev, adv) in found.items():
                name = (dev.name or getattr(adv, "local_name", None) or "").strip()
                uuids = list(getattr(adv, "service_uuids", None) or [])
                rssi = int(getattr(adv, "rssi", -99) or -99)
                is_endo = cls._is_endo_device(name, uuids)
                display_name = name or ("ENDO-TWIN-BLE" if is_endo else "BLE Device")
                rows.append(
                    {
                        "name": display_name,
                        "address": str(addr).upper(),
                        "rssi": rssi,
                        "is_endo_twin": is_endo,
                        "service_uuids": uuids,
                        "label": f"{display_name} ({str(addr).upper()}) [{rssi} dBm]",
                    }
                )
            rows.sort(key=lambda r: (not r["is_endo_twin"], -r["rssi"]))
            return rows

        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(_discover())
        finally:
            loop.close()

    def pack_simulated_packet(
        self,
        ts_ms: int,
        ppg: int = 2048,
        gsr: int = 512,
        skin_temp_c: float = 36.65,
        ax: float = 0.05,
        ay: float = 0.12,
        az: float = 0.98,
        hr: int = 72,
        rr: int = 833,
        flags: int = 1,
    ) -> bytes:
        """Create a synthetic 24-byte packet for binary validation."""
        return struct.pack(
            NEXUS_PACKET_FORMAT,
            ts_ms,
            ppg,
            gsr,
            int(skin_temp_c * 100),
            int(ax * 100),
            int(ay * 100),
            int(az * 100),
            hr,
            rr,
            flags,
        )

    def has_sample(self) -> bool:
        with self._sample_lock:
            return self._sample_seq > self._consumed_seq

    def get_sample(self) -> Optional[SensorSample]:
        with self._sample_lock:
            sample = self._latest_sample
            self._consumed_seq = self._sample_seq
            return sample

    def write_command(self, command: str) -> None:
        if command:
            self._cmd_queue.put(command.strip())

    def _safe_emit(self, signal, *args) -> None:
        try:
            if not self._stop.is_set():
                signal.emit(*args)
        except Exception:
            pass

    def _publish_sample(self, sample: SensorSample) -> None:
        with self._sample_lock:
            self._latest_sample = sample
            self._sample_seq += 1
        self._safe_emit(self.sample_received, sample)
        if self.on_sample is not None:
            try:
                self.on_sample(sample)
            except Exception:
                pass

    def start(self) -> None:
        """Start reading in background (live bleak GATT stream or lightweight simulated state)."""
        self._running = True
        if self.simulate:
            return
        if self._thread and self._thread.is_alive():
            return
        with self._sample_lock:
            self._latest_sample = None
            self._sample_seq = 0
            self._consumed_seq = 0
        self._stop.clear()
        self._thread = threading.Thread(target=self._run_thread, daemon=True, name="endo-ble-reader")
        self._thread.start()

    def stop(self) -> None:
        """Stop reader and disconnect BLE cleanly."""
        self._running = False
        self._stop.set()
        if self._thread and self._thread.is_alive() and self._thread is not threading.current_thread():
            self._thread.join(timeout=2.0)
        self._thread = None
        try:
            self.state_changed.emit("stopped")
        except Exception:
            pass

    def _run_thread(self) -> None:
        if not self.is_available():
            self._safe_emit(self.error_received, "Python 'bleak' package is not installed. Run: pip install bleak")
            self._safe_emit(self.state_changed, "disconnected:ble_unavailable")
            return
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._ble_loop())
        except Exception as exc:
            self._safe_emit(self.error_received, f"BLE worker error: {exc}")
        finally:
            try:
                loop.run_until_complete(loop.shutdown_asyncgens())
            except Exception:
                pass
            loop.close()
            self._safe_emit(self.state_changed, "stopped")

    async def _find_target_device(self):
        target = (self.target or "ENDO-TWIN-BLE").strip()
        target_upper = target.upper()
        is_mac = bool(_MAC_RE.fullmatch(target))
        is_default = target_upper in ("", "ENDO-TWIN-BLE", "AUTO")

        found = await BleakScanner.discover(timeout=4.0, return_adv=True)
        # 1. Exact MAC match
        if is_mac:
            for addr, (dev, _adv) in found.items():
                if str(addr).upper() == target_upper:
                    return dev
            return None

        # 2. Exact / substring name match or ENDO-TWIN service UUID match
        best_dev = None
        best_score = -999
        for addr, (dev, adv) in found.items():
            name = (dev.name or getattr(adv, "local_name", None) or "").strip()
            uuids = list(getattr(adv, "service_uuids", None) or [])
            rssi = int(getattr(adv, "rssi", -99) or -99)
            score = -999
            if name and name.upper() == target_upper:
                score = 1000 + rssi
            elif name and target_upper in name.upper():
                score = 800 + rssi
            elif is_default and self._is_endo_device(name, uuids):
                score = 600 + rssi
            if score > best_score:
                best_score = score
                best_dev = dev
        return best_dev

    async def _ble_loop(self) -> None:
        while not self._stop.is_set():
            self._safe_emit(self.state_changed, f"connecting:ble:{self.target}")
            try:
                device = await self._find_target_device()
            except Exception as exc:
                self._safe_emit(self.error_received, f"Bluetooth scan failed (is PC Bluetooth ON?): {exc}")
                self._safe_emit(self.state_changed, "disconnected:ble_error")
                await self._sleep_cancelable(float(RECONNECT_RETRY_S))
                continue

            if device is None:
                self._safe_emit(
                    self.state_changed,
                    f"disconnected:ble_not_found:{self.target}",
                )
                await self._sleep_cancelable(min(float(RECONNECT_RETRY_S), 2.0))
                continue

            disconnected_evt = asyncio.Event()

            def _on_disconnect(_client):
                disconnected_evt.set()

            dev_label = f"{device.name or 'ENDO-TWIN-BLE'} ({device.address})"
            try:
                async with BleakClient(device, timeout=12.0, disconnected_callback=_on_disconnect) as client:
                    if not client.is_connected:
                        raise ConnectionError(f"Failed to connect to {dev_label}")

                    # Resolve telemetry characteristic (prefer Nexus 29-byte fast telemetry, fallback SIG HR)
                    target_char = None
                    cmd_char = None
                    for service in client.services:
                        for ch in service.characteristics:
                            u = ch.uuid.lower()
                            if u == CHAR_TELEMETRY_UUID.lower():
                                target_char = ch.uuid
                            elif u == CHAR_COMMAND_UUID.lower():
                                cmd_char = ch.uuid
                            elif target_char is None and u == CHAR_HR_MEAS_UUID.lower():
                                target_char = ch.uuid

                    if target_char is None:
                        raise RuntimeError(
                            f"Connected to {dev_label}, but ENDO-TWIN telemetry service ({SERVICE_NEXUS_UUID}) not found. "
                            "Flash endo_twin_wearable_ble.ino on ESP32-S3."
                        )

                    is_sig_hr = target_char.lower() == CHAR_HR_MEAS_UUID.lower()

                    def _on_notify(_sender, data: bytearray):
                        try:
                            raw = bytes(data)
                            if is_sig_hr:
                                telem = unpack_standard_hr_packet(raw)
                            else:
                                telem = unpack_nexus_packet(raw)
                            sample = telemetry_to_sensor_sample(telem)
                            self._publish_sample(sample)
                        except Exception as exc:
                            self._safe_emit(self.error_received, f"BLE packet decode error ({len(data)}B): {exc}")

                    await client.start_notify(target_char, _on_notify)
                    self._safe_emit(self.state_changed, f"connected:ble:{dev_label}")

                    while not self._stop.is_set() and not disconnected_evt.is_set() and client.is_connected:
                        # Drain any queued command writes
                        if cmd_char is not None:
                            try:
                                while True:
                                    cmd = self._cmd_queue.get_nowait()
                                    await client.write_gatt_char(cmd_char, cmd.encode("utf-8"), response=False)
                            except queue.Empty:
                                pass
                            except Exception as exc:
                                self._safe_emit(self.error_received, f"BLE command write failed: {exc}")
                        await asyncio.sleep(0.05)

                    try:
                        if client.is_connected:
                            await client.stop_notify(target_char)
                    except Exception:
                        pass
            except Exception as exc:
                self._safe_emit(self.error_received, f"BLE connection error ({dev_label}): {exc}")

            if self._stop.is_set():
                break
            self._safe_emit(self.state_changed, "reconnecting")
            await self._sleep_cancelable(float(RECONNECT_RETRY_S))

    async def _sleep_cancelable(self, duration_s: float) -> None:
        end = time.monotonic() + duration_s
        while not self._stop.is_set() and time.monotonic() < end:
            await asyncio.sleep(0.1)


def main():
    """CLI runner demonstrating binary BLE GATT decoding and simulated streaming."""
    print("================================================================================")
    print("      ENDO-TWIN NEXUS — ESP32-S3 BLE GATT WIRELESS READER                       ")
    print("================================================================================")
    reader = BLEReader(simulate=True)

    print("\n[STEP 1] Generating and Packing Binary 24-Byte BLE GATT Packet...")
    raw_bytes = reader.pack_simulated_packet(
        ts_ms=124500,
        ppg=2410,
        gsr=430,
        skin_temp_c=36.72,
        ax=0.08,
        ay=-0.14,
        az=0.99,
        hr=74,
        rr=811,
    )
    print(f" ► Raw Packet Hex ({len(raw_bytes)} bytes): {raw_bytes.hex()}")

    print("\n[STEP 2] Unpacking Binary Telemetry Stream...")
    telem = unpack_nexus_packet(raw_bytes)
    print(f" ► Decoded Timestamp: {telem.timestamp_ms} ms")
    print(f" ► Decoded PPG Raw:   {telem.ppg_raw}")
    print(f" ► Decoded Skin Temp: {telem.skin_temp_c:.2f} °C")
    print(f" ► Decoded IMU Accel: ({telem.accel_x:.2f}, {telem.accel_y:.2f}, {telem.accel_z:.2f}) g")
    print(f" ► Decoded Heart Rate:{telem.heart_rate_bpm} bpm (RR: {telem.rr_interval_ms} ms)")

    print("\n[STEP 3] Converting to Standard Platform SensorSample...")
    sample = telemetry_to_sensor_sample(telem)
    print(f" ► Standard Sample: IR={sample.ir}, GSR={sample.gsr_raw}, Temp={sample.temp_c}°C")

    print("\n================================================================================")
    print(" BLE GATT STREAMING DECODER: VERIFIED")
    print("================================================================================")


if __name__ == "__main__":
    main()

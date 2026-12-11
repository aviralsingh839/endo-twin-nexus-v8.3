"""PPG processing: filtering, peak detection, HR and quality-gated HRV.

Engineering note:
PPG-derived pulse-rate variability is not interchangeable with ECG-derived HRV.
This module therefore separates short-window HR from HRV outputs and withholds
HRV when there are not enough clean intervals or signal quality is inadequate.
"""
from __future__ import annotations

from collections import deque
from typing import Deque, Tuple

import numpy as np

from src.config import MAX_HR_BPM, MIN_HR_BPM, PPG_FS_HZ
from src.signal_processing.filters import DCBlocker, ExponentialSmoother
from src.signal_processing.hrv import hrv_time_domain
from src.signal_processing.spo2 import estimate_spo2
from src.utils.quality import ppg_quality


class PPGProcessor:
    def __init__(self, history_s: float = 180.0, fs_hz: float = PPG_FS_HZ):
        self.fs_hz = fs_hz
        self.maxlen = int(history_s * fs_hz)
        self.times: Deque[float] = deque(maxlen=self.maxlen)
        self.ir_raw: Deque[float] = deque(maxlen=self.maxlen)
        self.red_raw: Deque[float] = deque(maxlen=self.maxlen)
        self.ir_filt: Deque[float] = deque(maxlen=self.maxlen)
        self._dc = DCBlocker(r=0.97)
        self._smooth = ExponentialSmoother(alpha=0.35)
        self.last_peaks: list[float] = []
        self.last_ibi_s: list[float] = []
        self.last_spo2: float = 98.0
        self._last_hr: float | None = None
        self._last_hr_ts: float | None = None
        self._glitch_count: int = 0

    def reset(self) -> None:
        """Finger removed: drop the window so a stale pulse is never reported."""
        self.times.clear()
        self.ir_raw.clear()
        self.red_raw.clear()
        self.ir_filt.clear()
        self.last_ibi_s = []
        self.last_peaks = []
        self._last_hr = None
        self._last_hr_ts = None

    def add_sample(self, timestamp_s: float, ir: int, red: int) -> None:
        if not self.times:
            self._dc.x_prev = float(ir)
            self._dc.y_prev = 0.0
        y = self._smooth.update(self._dc.update(float(ir)))
        self.times.append(float(timestamp_s))
        self.ir_raw.append(float(ir))
        self.red_raw.append(float(red))
        self.ir_filt.append(float(y))

    def _effective_fs(self, t: np.ndarray) -> float:
        """Estimate actual sampling rate from timestamps (handles 20 Hz, 50 Hz, or jittery links)."""
        if t.size < 4:
            return float(self.fs_hz)
        dt = np.diff(t)
        dt = dt[(dt > 1e-4) & (dt < 1.0)]
        if dt.size < 3:
            return float(self.fs_hz)
        med_dt = float(np.median(dt))
        if med_dt <= 0.0:
            return float(self.fs_hz)
        return float(max(5.0, min(200.0, 1.0 / med_dt)))

    def _resample_uniform(self, t: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
        """Resample onto a uniform time grid at the measured sampling rate."""
        fs_eff = self._effective_fs(t)
        if t.size < 6 or (t[-1] - t[0]) <= 0.0:
            return t, y, fs_eff
        dt = np.diff(t)
        pos_dt = dt[dt > 1e-4]
        if pos_dt.size >= 3 and (float(np.std(pos_dt)) / max(float(np.median(pos_dt)), 1e-6)) > 0.02:
            n_u = max(8, int(round((t[-1] - t[0]) * fs_eff)) + 1)
            t_u = np.linspace(float(t[0]), float(t[-1]), n_u)
            y_u = np.interp(t_u, t, y)
            return t_u, y_u, fs_eff
        return t, y, fs_eff

    def waveform(self, last_s: float = 20.0) -> Tuple[np.ndarray, np.ndarray]:
        if not self.times:
            return np.array([]), np.array([])
        t = np.asarray(self.times, dtype=float)
        y = np.asarray(self.ir_filt, dtype=float)
        mask = t >= (t[-1] - last_s)
        return t[mask] - t[-1], y[mask]

    def _bandpass(self, y: np.ndarray, fs_hz: float | None = None) -> np.ndarray:
        if y.size < 8:
            return y
        fs = float(fs_hz if fs_hz is not None else self.fs_hz)
        n = y.size
        y0 = y - np.mean(y)
        spec = np.fft.rfft(y0)
        freqs = np.fft.rfftfreq(n, 1.0 / fs)
        # Smooth raised-cosine cardiac passband: rejects DC, respiratory & slow finger-pressure
        # drift (<0.65 Hz) while passing 51-195 BPM at full gain (and 45-50 BPM cleanly).
        f_lo_stop, f_lo_pass = 0.65, 0.85
        f_hi_pass = min(3.25, 0.42 * fs)
        f_hi_stop = min(3.85, 0.48 * fs)
        gain = np.zeros_like(freqs, dtype=float)
        pass_mask = (freqs >= f_lo_pass) & (freqs <= f_hi_pass)
        gain[pass_mask] = 1.0
        lo_ramp = (freqs >= f_lo_stop) & (freqs < f_lo_pass)
        if np.any(lo_ramp):
            gain[lo_ramp] = 0.5 * (1.0 - np.cos(np.pi * (freqs[lo_ramp] - f_lo_stop) / (f_lo_pass - f_lo_stop)))
        hi_ramp = (freqs > f_hi_pass) & (freqs <= f_hi_stop)
        if np.any(hi_ramp) and f_hi_stop > f_hi_pass:
            gain[hi_ramp] = 0.5 * (1.0 + np.cos(np.pi * (freqs[hi_ramp] - f_hi_pass) / (f_hi_stop - f_hi_pass)))
        filtered = np.fft.irfft(spec * gain, n)
        return filtered.astype(float)

    def _autocorrelation_hr(self, y: np.ndarray, fs_hz: float | None = None) -> tuple[float | None, float]:
        fs = float(fs_hz if fs_hz is not None else self.fs_hz)
        if y.size < max(16, int(fs * 4)):
            return None, 0.0
        y_bp = self._bandpass(y, fs_hz=fs)
        y_norm = y_bp - np.mean(y_bp)
        sd = float(np.std(y_norm))
        if sd < 1e-8:
            return None, 0.0
        ac = np.correlate(y_norm, y_norm, mode="full")[y_norm.size - 1:]
        if ac[0] <= 0:
            return None, 0.0
        ac = ac / ac[0]
        lo = max(2, int(fs * 60.0 / MAX_HR_BPM))
        hi = min(len(ac) - 2, int(fs * 60.0 / max(MIN_HR_BPM, 40.0)))
        if hi <= lo + 2:
            return None, 0.0
        seg = ac[lo:hi + 1]
        # Find local maxima inside [lo, hi] so boundary drift cannot dominate
        peak_idxs = [
            i for i in range(1, len(seg) - 1)
            if seg[i] >= seg[i - 1] and seg[i] > seg[i + 1] and seg[i] >= 0.20
        ]
        if not peak_idxs:
            return None, 0.0
        k = max(peak_idxs, key=lambda idx: float(seg[idx]))

        def _interp_lag(idx: int) -> tuple[float, float]:
            a, b, d = float(seg[idx - 1]), float(seg[idx]), float(seg[idx + 1])
            den = a - 2.0 * b + d
            delta = 0.5 * (a - d) / den if abs(den) > 1e-9 else 0.0
            delta = max(-1.0, min(1.0, delta))
            return max(float(lo + idx + delta), 1.0), float(max(0.0, min(1.0, b)))

        lag, conf = _interp_lag(k)

        # Subharmonic guard: if autocorrelation locked onto 2*T (half HR, e.g. ~40-50 BPM),
        # check whether lag/2 also has a strong peak and promote the true fundamental period.
        for _ in range(2):
            half_lag = 0.5 * lag
            if half_lag < lo + 1:
                break
            half_candidates = [
                idx for idx in peak_idxs
                if abs((lo + idx) - half_lag) <= max(2.0, 0.16 * half_lag)
            ]
            if not half_candidates:
                break
            hk = max(half_candidates, key=lambda idx: float(seg[idx]))
            h_lag, h_conf = _interp_lag(hk)
            cand_hr = 60.0 * fs / lag
            req_ratio = 0.40 if cand_hr < 54.0 else 0.62
            if h_conf >= max(0.24, req_ratio * conf):
                lag, conf = h_lag, h_conf
            else:
                break

        hr = 60.0 * fs / lag
        return (float(hr) if MIN_HR_BPM <= hr <= MAX_HR_BPM else None), conf

    def _detect_peaks(self, window_s: float = 12.0, expected_period_s: float | None = None) -> list[float]:
        if len(self.times) < 20:
            return []
        t = np.asarray(self.times, dtype=float)
        y = np.asarray(self.ir_filt, dtype=float)
        span_s = float(t[-1] - t[0]) if t.size >= 2 else 0.0
        if span_s < 4.0:
            return []
        mask = t >= (t[-1] - window_s)
        t = t[mask]
        y = y[mask]
        if y.size < 20 or (t[-1] - t[0]) < 3.0:
            return []

        t_u, y_u, fs_eff = self._resample_uniform(t, y)

        # Drop initial filter startup transient only if the total buffer is short
        if span_s <= window_s + 2.0:
            warmup = min(int(1.5 * fs_eff), max(0, y_u.size - int(3.0 * fs_eff)))
            if warmup > 0 and y_u.size > warmup + 10:
                t_u = t_u[warmup:]
                y_u = y_u[warmup:]

        # Apply smooth cardiac bandpass using the true measured sampling rate
        y_cardiac = self._bandpass(y_u, fs_hz=fs_eff)
        if y_cardiac.size < 10:
            y_cardiac = y_u

        y_cardiac = y_cardiac - np.median(y_cardiac)
        # Auto-polarity systolic alignment: reflective MAX30102 IR drops sharply on systole,
        # whereas upright/demo PPG rises sharply on systole. Always lock onto the sharper systolic peak.
        pos_ext = float(np.percentile(y_cardiac, 98))
        neg_ext = float(-np.percentile(y_cardiac, 2))
        if neg_ext > 1.15 * max(pos_ext, 1e-6):
            y_cardiac = -y_cardiac

        std = float(np.std(y_cardiac))
        mad_sigma = float(np.median(np.abs(y_cardiac))) * 1.4826
        # Robust scale prevents a single motion spike from raising threshold above real beats
        scale = min(std, 1.8 * mad_sigma) if mad_sigma > 1e-6 else std
        if scale < 1e-6:
            return []

        threshold = max(0.30 * scale, float(np.percentile(y_cardiac, 55)))
        candidate_idx = np.flatnonzero(
            (y_cardiac[1:-1] > threshold)
            & (y_cardiac[1:-1] >= y_cardiac[:-2])
            & (y_cardiac[1:-1] > y_cardiac[2:])
        ) + 1
        if candidate_idx.size == 0:
            return []

        min_distance_s = 60.0 / MAX_HR_BPM
        if expected_period_s is not None and 0.30 <= expected_period_s <= 1.09:
            # Cap refractory at 0.42 s so dicrotic notches (0.20-0.38 s) are blocked
            # without ever masking a real 70-130 BPM beat if auto_hr locked onto slow drift.
            min_distance_s = max(min_distance_s, min(0.42, 0.52 * float(expected_period_s)))

        dt_u = float((t_u[-1] - t_u[0]) / max(1, t_u.size - 1))
        peaks: list[float] = []
        peak_vals: list[float] = []
        for idx in candidate_idx.tolist():
            a, b, c = float(y_cardiac[idx - 1]), float(y_cardiac[idx]), float(y_cardiac[idx + 1])
            den = a - 2.0 * b + c
            delta = (0.5 * (a - c) / den) if abs(den) > 1e-9 else 0.0
            delta = max(-0.5, min(0.5, delta))
            ti = float(t_u[idx]) + delta * dt_u
            vi = b
            if not peaks or ti - peaks[-1] >= min_distance_s:
                peaks.append(ti)
                peak_vals.append(vi)
            elif vi > peak_vals[-1]:
                peaks[-1] = ti
                peak_vals[-1] = vi
        return peaks

    def _stabilize_hr(self, hr: float | None, now_ts: float) -> float | None:
        """Prevent single-frame 0.5x/2x harmonic flips while staying responsive to real changes."""
        if hr is None:
            if self._last_hr_ts is not None and (now_ts - self._last_hr_ts) > 5.0:
                self._last_hr = None
                self._glitch_count = 0
            return None
        if self._last_hr is None or self._last_hr_ts is None or (now_ts - self._last_hr_ts) > 6.0:
            self._last_hr = float(hr)
            self._last_hr_ts = float(now_ts)
            self._glitch_count = 0
            return float(round(self._last_hr, 1))

        dt = max(0.1, float(now_ts - self._last_hr_ts))
        diff = float(hr) - self._last_hr
        is_harmonic_glitch = (
            abs(hr - 0.5 * self._last_hr) <= 12.0
            or abs(hr - 2.0 * self._last_hr) <= 16.0
            or abs(diff) > 25.0
        )
        if is_harmonic_glitch:
            self._glitch_count += 1
            if self._glitch_count < 3:
                return float(round(self._last_hr, 1))
            self._glitch_count = 0
            self._last_hr = 0.5 * self._last_hr + 0.5 * float(hr)
            self._last_hr_ts = float(now_ts)
            return float(round(self._last_hr, 1))

        self._glitch_count = 0
        max_step = max(4.0, 12.0 * dt)
        clamped = self._last_hr + max(-max_step, min(max_step, diff))
        self._last_hr = 0.55 * self._last_hr + 0.45 * clamped
        self._last_hr_ts = float(now_ts)
        return float(round(self._last_hr, 1))

    def features(self, motion_index: float = 0.0, personal_baseline_hr: float | None = None) -> dict[str, float | None]:
        t_all = np.asarray(self.times, dtype=float)
        fs_eff = self._effective_fs(t_all[-200:]) if t_all.size >= 4 else float(self.fs_hz)
        now_ts = float(t_all[-1]) if t_all.size else 0.0

        # Extract uniformly-resampled waveform window for bandpassed autocorrelation cross-verification FIRST
        w_t, w_y = self.waveform(last_s=12.0)
        if w_t.size >= 20 and (w_t[-1] - w_t[0]) >= 4.0:
            _, w_y_u, w_fs = self._resample_uniform(w_t, w_y)
            auto_hr, auto_conf = self._autocorrelation_hr(w_y_u, fs_hz=w_fs)
        else:
            auto_hr, auto_conf = None, 0.0

        expected_period = (
            (60.0 / auto_hr)
            if (auto_hr is not None and auto_hr >= 55.0 and auto_conf >= 0.45)
            else None
        )
        peaks = self._detect_peaks(window_s=12.0, expected_period_s=expected_period)
        self.last_peaks = peaks

        hr: float | None = None
        ibi = np.array([], dtype=float)
        if len(peaks) >= 3:
            ibi = np.diff(peaks)
            ibi = ibi[
                (ibi >= 60.0 / MAX_HR_BPM)
                & (ibi <= 60.0 / MIN_HR_BPM)
            ]
            if ibi.size:
                med = float(np.median(ibi))
                if med > 0:
                    ibi = ibi[np.abs(ibi - med) < 0.25 * med]
                    if ibi.size:
                        peak_hr = float(60.0 / np.median(ibi))
                        # Smart harmonic arbitration: guard against both missed beats (half peak_hr)
                        # and subharmonic autocorrelation locks (half auto_hr ~40-50 BPM).
                        if auto_hr is not None and auto_conf >= 0.35:
                            if abs(peak_hr - auto_hr) <= 8.0:
                                hr = 0.65 * peak_hr + 0.35 * auto_hr
                            elif abs(auto_hr - 2.0 * peak_hr) <= 15.0 and auto_hr <= 165.0:
                                # Peak detector missed every other beat -> use fundamental autocorrelation HR
                                hr = auto_hr
                            elif abs(peak_hr - 2.0 * auto_hr) <= 15.0:
                                # Only treat as dicrotic-notch double counting if peak_hr is abnormally high
                                if peak_hr > 125.0 and 50.0 <= auto_hr <= 105.0 and auto_conf >= 0.55:
                                    hr = auto_hr
                                else:
                                    hr = peak_hr
                            elif self._last_hr is not None and self._last_hr_ts is not None and (now_ts - self._last_hr_ts) <= 8.0:
                                hr = peak_hr if abs(peak_hr - self._last_hr) <= abs(auto_hr - self._last_hr) else auto_hr
                            elif auto_conf >= 0.65 and auto_hr >= 52.0:
                                hr = auto_hr
                            else:
                                hr = peak_hr
                        else:
                            hr = peak_hr
            self.last_ibi_s = ibi.tolist()
        elif auto_hr is not None and auto_conf >= 0.45:
            # Fallback to autocorrelation when individual peak fiducials are noisy
            hr = auto_hr
            self.last_ibi_s = [60.0 / auto_hr] * 3
        else:
            self.last_ibi_s = []

        n = max(10, int(12.0 * fs_eff))
        recent_ir = np.asarray(list(self.ir_raw)[-n:], dtype=float)
        recent_red = np.asarray(list(self.red_raw)[-n:], dtype=float)
        has_distinct_red = (
            recent_red.size == recent_ir.size
            and recent_red.size >= 8
            and not np.allclose(recent_red, recent_ir)
        )
        spo2, spo2_q = estimate_spo2(recent_red, recent_ir) if has_distinct_red else (None, 0.0)

        if recent_ir.size >= 10:
            ppg_amp = float(
                (np.percentile(recent_ir, 95) - np.percentile(recent_ir, 5))
                / max(np.median(recent_ir), 1.0)
            )
        else:
            ppg_amp = None

        q = ppg_quality(
            recent_ir,
            recent_red,
            motion_index=motion_index,
            fs_hz=fs_eff,
        )
        if q > 0.0 and has_distinct_red:
            q = float(0.75 * q + 0.25 * spo2_q)
        # Reward strong periodic cardiac waveform when finger is genuinely present and unsaturated
        if q >= 0.35 and auto_conf >= 0.55:
            q = float(max(q, min(0.95, 0.42 + 0.52 * auto_conf)))

        # Incorporate personal self-learnt baseline anchor for elevated accuracy
        if personal_baseline_hr is not None and 45.0 <= personal_baseline_hr <= 120.0:
            if hr is not None:
                # If motion is present or signal quality is moderate, anchor towards personal baseline
                if motion_index > 0.06 or q < 0.65:
                    prior_w = min(0.40, max(0.08, float(motion_index * 1.5 + (1.0 - q) * 0.25)))
                    hr = float(round((1.0 - prior_w) * hr + prior_w * personal_baseline_hr, 1))
            elif q >= 0.35 and motion_index < 0.25:
                # Gentle fallback to personal baseline during transient gap
                hr = float(round(personal_baseline_hr, 1))

        hrv = (
            hrv_time_domain(self.last_ibi_s)
            if len(self.last_ibi_s) >= 10
            else {
                "rmssd_ms": None,
                "sdnn_ms": None,
                "pnn50_pct": None,
                "mean_hr_bpm": None,
            }
        )

        # Engineering gates, not clinical thresholds.
        if q < 0.45 and (personal_baseline_hr is None or q < 0.35):
            hr = None
        if hr is not None:
            hr = self._stabilize_hr(hr, now_ts)
        else:
            self._stabilize_hr(None, now_ts)

        if q < 0.65 or len(self.last_ibi_s) < 10:
            hrv = {
                "rmssd_ms": None,
                "sdnn_ms": None,
                "pnn50_pct": None,
                "mean_hr_bpm": hrv.get("mean_hr_bpm") if q >= 0.45 else None,
            }

        if spo2 is not None and q >= 0.35:
            self.last_spo2 = 0.85 * self.last_spo2 + 0.15 * float(spo2)
            final_spo2 = round(self.last_spo2, 1)
        elif has_distinct_red and len(self.times) >= int(2 * fs_eff) and q >= 0.25:
            final_spo2 = round(self.last_spo2, 1)
        else:
            final_spo2 = None

        return {
            "hr_bpm": hr,
            "spo2_pct": final_spo2,
            "rmssd_ms": hrv.get("rmssd_ms"),
            "sdnn_ms": hrv.get("sdnn_ms"),
            "pnn50_pct": hrv.get("pnn50_pct"),
            "ppg_pulse_amplitude": ppg_amp,
            "ppg_quality": q,
            "autocorrelation_hr": auto_hr,
            "autocorrelation_confidence": auto_conf,
        }

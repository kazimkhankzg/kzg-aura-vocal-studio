import numpy as np
from scipy import signal
from typing import Dict, Any, Tuple


def _estimate_f0_autocorr(frame: np.ndarray, sr: int, fmin: float = 75.0, fmax: float = 550.0) -> float:
    """Fast normalized autocorrelation pitch estimator for a single vocal frame."""
    energy = np.mean(frame ** 2)
    if energy < 1e-5:
        return 0.0
    frame = frame - np.mean(frame)
    ac = np.correlate(frame, frame, mode="full")[len(frame) - 1:]
    if ac[0] <= 1e-9:
        return 0.0
    ac /= ac[0]
    min_lag = max(1, int(sr / fmax))
    max_lag = min(len(ac) - 1, int(sr / fmin))
    if max_lag <= min_lag:
        return 0.0
    seg = ac[min_lag:max_lag]
    idx = int(np.argmax(seg))
    if seg[idx] < 0.35:
        return 0.0
    return float(sr / (min_lag + idx))


def _select_vocal_segments(mono: np.ndarray, sr: int, max_analyze_sec: float = 45.0) -> np.ndarray:
    """For long recordings, pick up to max_analyze_sec of the most active vocal regions."""
    max_samples = int(max_analyze_sec * sr)
    if len(mono) <= max_samples:
        return mono

    win = int(2.0 * sr)
    hop = int(2.0 * sr)
    energies = []
    for start in range(0, len(mono) - win, hop):
        seg = mono[start:start + win]
        rms = float(np.sqrt(np.mean(seg ** 2)))
        energies.append((rms, start))
    energies.sort(reverse=True, key=lambda x: x[0])

    # Take top 15 active 2-second chunks (30s) in chronological order
    chosen = sorted([s for _, s in energies[:15]])
    return np.concatenate([mono[s:s + win] for s in chosen])


def analyze_reference_audio(audio: np.ndarray, sr: int) -> Dict[str, Any]:
    """
    Analyze a reference voice recording and return both acoustic measurements
    and an editable DSP processing profile (distinguishing effects from vocal identity).
    """
    if audio.ndim == 1:
        audio = audio[:, np.newaxis]
    mono_full = np.mean(audio, axis=1)
    mono = _select_vocal_segments(mono_full, sr, max_analyze_sec=45.0)

    # 1. Loudness, RMS, Peak, Dynamic Range
    rms = float(np.sqrt(np.mean(mono ** 2)) + 1e-9)
    peak = float(np.max(np.abs(mono)) + 1e-9)
    rms_db = 20.0 * np.log10(rms)
    peak_db = 20.0 * np.log10(peak)
    crest_db = peak_db - rms_db

    # Frame-level RMS for dynamic range (10th to 95th percentile of active frames)
    frame_len = int(0.1 * sr)
    n_frames = max(1, len(mono) // frame_len)
    frame_rms_db = []
    for i in range(n_frames):
        seg = mono[i * frame_len:(i + 1) * frame_len]
        r = np.sqrt(np.mean(seg ** 2))
        if r > 1e-4:
            frame_rms_db.append(20.0 * np.log10(r))
    if len(frame_rms_db) >= 4:
        p10 = float(np.percentile(frame_rms_db, 10))
        p95 = float(np.percentile(frame_rms_db, 95))
        dynamic_range_db = max(2.0, p95 - p10)
        noise_floor_db = float(np.percentile(frame_rms_db, 5))
    else:
        dynamic_range_db = crest_db
        noise_floor_db = -60.0

    # Approximate integrated LUFS (K-weighted proxy)
    sos_k = signal.butter(2, [100.0 / (0.5 * sr), 0.9], btype="bandpass", output="sos") if sr > 4000 else None
    if sos_k is not None:
        k_sig = signal.sosfilt(sos_k, mono)
        lufs_approx = -0.691 + 10.0 * np.log10(np.mean(k_sig ** 2) + 1e-12)
    else:
        lufs_approx = rms_db - 0.7

    # 2. Stereo Width & Correlation
    if audio.shape[1] >= 2:
        # Use same active window length
        L = audio[:len(mono), 0]
        R = audio[:len(mono), 1]
        mid = 0.5 * (L + R)
        side = 0.5 * (L - R)
        mid_e = float(np.mean(mid ** 2)) + 1e-12
        side_e = float(np.mean(side ** 2))
        stereo_width = float(np.clip(np.sqrt(side_e / mid_e), 0.0, 1.5))
        corr = float(np.corrcoef(L, R)[0, 1]) if np.std(L) > 1e-6 and np.std(R) > 1e-6 else 1.0
    else:
        stereo_width = 0.0
        corr = 1.0

    # 3. Spectral Balance & Frequency Response
    freqs, psd = signal.welch(mono, fs=sr, nperseg=min(4096, len(mono)))
    def band_db(f_lo: float, f_hi: float) -> float:
        mask = (freqs >= f_lo) & (freqs < min(f_hi, 0.48 * sr))
        if not np.any(mask):
            return -90.0
        return float(10.0 * np.log10(np.mean(psd[mask]) + 1e-12))

    b_sub = band_db(40, 150)
    b_bass = band_db(150, 350)
    b_lowmid = band_db(350, 1000)
    b_pres = band_db(1000, 4000)
    b_high = band_db(4000, 10000)
    b_air = band_db(10000, 18000)

    # Relative spectral indices
    ref_mid = b_lowmid
    warmth_idx = float(np.clip((b_bass - b_lowmid + 4.0) / 12.0, 0.0, 1.0))
    presence_idx = float(np.clip((b_pres - b_lowmid + 14.0) / 14.0, 0.0, 1.0))
    brightness_idx = float(np.clip((b_high - b_pres + 18.0) / 16.0, 0.0, 1.0))

    # 4. Echo & Delay Detection via Envelope Autocorrelation
    ds = max(1, sr // 11025)
    env = np.abs(signal.hilbert(mono[::ds]))
    env_sr = sr / ds
    env_c = env - np.mean(env)
    ac = signal.correlate(env_c, env_c, mode="full")[len(env_c) - 1:]
    ac /= (ac[0] + 1e-9)

    min_lag = int(0.075 * env_sr)
    max_lag = int(0.750 * env_sr)
    echo_peaks = []
    if max_lag > min_lag + 10 and max_lag < len(ac):
        peaks, props = signal.find_peaks(
            ac[min_lag:max_lag],
            height=0.11,
            distance=int(0.055 * env_sr)
        )
        for i, p in enumerate(peaks[:4]):
            echo_peaks.append({
                "delay_ms": round(float((p + min_lag) * 1000.0 / env_sr), 1),
                "strength": round(float(props["peak_heights"][i]), 3),
            })

    has_echo = len(echo_peaks) > 0
    primary_echo_ms = echo_peaks[0]["delay_ms"] if has_echo else 240.0
    echo_strength = max([p["strength"] for p in echo_peaks], default=0.0)

    # 5. Reverb Decay & Space Estimation (Envelope tail decay after vocal bursts)
    # Estimate effective RT60-like decay from envelope autocorrelation tail between 50ms and 600ms
    lag_50 = int(0.05 * env_sr)
    lag_400 = min(len(ac) - 1, int(0.40 * env_sr))
    tail_energy = float(np.mean(np.maximum(0.0, ac[lag_50:lag_400]))) if lag_400 > lag_50 else 0.0
    reverb_amount = float(np.clip(tail_energy * 2.4 + stereo_width * 0.25, 0.0, 0.85))

    if reverb_amount < 0.12:
        reverb_type = "vocal_studio"
        est_decay = 0.6
        est_room = 0.25
    elif reverb_amount < 0.30:
        reverb_type = "plate"
        est_decay = 1.4
        est_room = 0.50
    elif reverb_amount < 0.50:
        reverb_type = "hall"
        est_decay = 2.4
        est_room = 0.72
    else:
        reverb_type = "cathedral"
        est_decay = 3.2
        est_room = 0.88

    # 6. Pitch Characteristics (for display & stability hint only — NOT voice cloning)
    pitches = []
    p_win = int(0.04 * sr)
    p_hop = int(0.08 * sr)
    for start in range(0, len(mono) - p_win, p_hop):
        f0 = _estimate_f0_autocorr(mono[start:start + p_win], sr)
        if f0 > 0:
            pitches.append(f0)
    median_f0 = float(np.median(pitches)) if pitches else 0.0
    pitch_std_cents = 0.0
    if len(pitches) >= 5:
        cents = 1200.0 * np.log2(np.array(pitches) / (median_f0 + 1e-6))
        pitch_std_cents = float(np.std(cents))

    # 7. Map acoustic analysis -> Editable DSP Profile
    # Distinguish voice timbre from effects: clamp EQ adjustments to musical +/- 5 dB range
    bass_eq_db = round(float(np.clip((warmth_idx - 0.45) * 7.0, -4.0, 5.0)), 1)
    mid_eq_db = round(float(np.clip((presence_idx - 0.50) * 5.0, -3.0, 4.0)), 1)
    treble_eq_db = round(float(np.clip((brightness_idx - 0.45) * 6.0, -4.5, 4.5)), 1)

    comp_amount = float(np.clip((18.0 - dynamic_range_db) / 14.0, 0.15, 0.85))
    comp_ratio = round(2.0 + comp_amount * 3.5, 1)
    comp_thresh = round(-14.0 - comp_amount * 10.0, 1)

    editable_profile = {
        "noise_reduction": {
            "enabled": True,
            "amount": 0.45,
            "hum_removal": True,
            "highpass_hz": 80,
        },
        "voice_enhancement": {
            "enabled": True,
            "clarity": round(float(np.clip(0.35 + presence_idx * 0.4, 0.2, 0.85)), 2),
            "warmth": round(float(np.clip(0.30 + warmth_idx * 0.45, 0.15, 0.85)), 2),
            "mud_cut": 0.35,
            "harshness_control": round(float(np.clip(0.55 - brightness_idx * 0.25, 0.2, 0.75)), 2),
        },
        "eq": {
            "enabled": True,
            "bass_db": bass_eq_db,
            "mid_db": mid_eq_db,
            "treble_db": treble_eq_db,
            "presence_db": round(float(np.clip((presence_idx - 0.4) * 5.0, -2.0, 4.5)), 1),
        },
        "compressor": {
            "enabled": True,
            "threshold_db": comp_thresh,
            "ratio": comp_ratio,
            "attack_ms": 12.0,
            "release_ms": 140.0,
            "makeup_db": round(comp_amount * 3.5, 1),
        },
        "deesser": {
            "enabled": True,
            "amount": round(float(np.clip(0.55 - brightness_idx * 0.2, 0.25, 0.75)), 2),
            "frequency_hz": 6500,
        },
        "saturation": {
            "enabled": True,
            "drive": round(float(np.clip(warmth_idx * 0.35, 0.05, 0.40)), 2),
        },
        "echo": {
            "enabled": has_echo and echo_strength > 0.13,
            "type": "stereo" if stereo_width > 0.25 else "rhythmic",
            "delay_ms": round(float(np.clip(primary_echo_ms, 80.0, 500.0)), 0),
            "feedback": round(float(np.clip(echo_strength * 1.1, 0.15, 0.48)), 2),
            "mix": round(float(np.clip(echo_strength * 0.85, 0.10, 0.38)), 2),
        },
        "delay": {
            "enabled": len(echo_peaks) >= 2,
            "mode": "stereo" if stereo_width > 0.25 else "mono",
            "delay_ms": round(float(echo_peaks[1]["delay_ms"]) if len(echo_peaks) >= 2 else 320.0, 0),
            "feedback": 0.25,
            "tempo_sync": False,
            "bpm": 100,
            "division": "1/8",
            "mix": round(float(np.clip(echo_strength * 0.5, 0.08, 0.25)), 2),
        },
        "reverb": {
            "enabled": reverb_amount > 0.08,
            "type": reverb_type,
            "amount": round(float(np.clip(reverb_amount, 0.10, 0.65)), 2),
            "decay_s": round(est_decay, 2),
            "pre_delay_ms": 25.0 if reverb_type in ("hall", "cathedral") else 12.0,
            "room_size": round(est_room, 2),
            "damping": round(float(np.clip(0.65 - brightness_idx * 0.3, 0.25, 0.80)), 2),
            "mix": round(float(np.clip(reverb_amount * 0.75, 0.10, 0.48)), 2),
        },
        "autotune": {
            "enabled": False,  # Never force pitch correction unless user enables
            "mode": "natural",
            "key": "C",
            "scale": "chromatic",
            "speed": 0.35,
            "humanize": 0.5,
            "formant_preserve": True,
        },
        "mastering": {
            "stereo_width": round(float(np.clip(1.0 + stereo_width * 0.7, 1.0, 1.6)), 2),
            "target_lufs": round(float(np.clip(lufs_approx, -20.0, -13.0)), 1),
            "limiter_ceiling_db": -0.8,
            "master_volume_db": 0.0,
        },
    }

    analysis = {
        "metrics": {
            "rms_db": round(rms_db, 2),
            "peak_db": round(peak_db, 2),
            "crest_factor_db": round(crest_db, 2),
            "dynamic_range_db": round(dynamic_range_db, 2),
            "estimated_lufs": round(float(lufs_approx), 1),
            "noise_floor_db": round(noise_floor_db, 1),
            "stereo_width": round(stereo_width, 3),
            "stereo_correlation": round(corr, 3),
            "warmth_score": round(warmth_idx * 100, 1),
            "presence_score": round(presence_idx * 100, 1),
            "brightness_score": round(brightness_idx * 100, 1),
            "space_depth_score": round(min(100.0, reverb_amount * 120.0), 1),
            "reverb_type_detected": reverb_type,
            "reverb_decay_est_s": round(est_decay, 2),
            "echo_taps_detected": echo_peaks,
            "median_pitch_hz": round(median_f0, 1),
            "pitch_spread_cents": round(pitch_std_cents, 1),
            "spectral_bands_db": {
                "sub_40_150": round(b_sub, 1),
                "bass_150_350": round(b_bass, 1),
                "lowmid_350_1k": round(b_lowmid, 1),
                "presence_1k_4k": round(b_pres, 1),
                "high_4k_10k": round(b_high, 1),
                "air_10k_18k": round(b_air, 1),
            },
        },
        "profile": editable_profile,
    }
    return analysis

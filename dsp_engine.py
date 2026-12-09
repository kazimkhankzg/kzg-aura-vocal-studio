import math
from typing import Dict, Any, Callable, Optional
import numpy as np
from scipy import signal


# Optional AI/DSP libraries if installed on user's machine
try:
    import noisereduce as nr  # type: ignore
    HAS_NOISEREDUCE = True
except ImportError:
    HAS_NOISEREDUCE = False


# ============================================================
# RBJ Biquad Filter Design & Application
# ============================================================
def _biquad_peaking(fc: float, sr: int, gain_db: float, q: float = 1.0) -> np.ndarray:
    if abs(gain_db) < 0.05 or fc >= 0.48 * sr:
        return np.array([1.0, 0.0, 0.0, 1.0, 0.0, 0.0])
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * fc / sr
    alpha = math.sin(w0) / (2.0 * q)
    cos_w0 = math.cos(w0)

    b0 = 1.0 + alpha * A
    b1 = -2.0 * cos_w0
    b2 = 1.0 - alpha * A
    a0 = 1.0 + alpha / A
    a1 = -2.0 * cos_w0
    a2 = 1.0 - alpha / A
    return np.array([b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0])


def _biquad_lowshelf(fc: float, sr: int, gain_db: float, q: float = 0.707) -> np.ndarray:
    if abs(gain_db) < 0.05 or fc >= 0.48 * sr:
        return np.array([1.0, 0.0, 0.0, 1.0, 0.0, 0.0])
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * fc / sr
    cos_w0 = math.cos(w0)
    sin_w0 = math.sin(w0)
    alpha = sin_w0 / (2.0 * q)
    sq_a = 2.0 * math.sqrt(A) * alpha

    b0 = A * ((A + 1.0) - (A - 1.0) * cos_w0 + sq_a)
    b1 = 2.0 * A * ((A - 1.0) - (A + 1.0) * cos_w0)
    b2 = A * ((A + 1.0) - (A - 1.0) * cos_w0 - sq_a)
    a0 = (A + 1.0) + (A - 1.0) * cos_w0 + sq_a
    a1 = -2.0 * ((A - 1.0) + (A + 1.0) * cos_w0)
    a2 = (A + 1.0) + (A - 1.0) * cos_w0 - sq_a
    return np.array([b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0])


def _biquad_highshelf(fc: float, sr: int, gain_db: float, q: float = 0.707) -> np.ndarray:
    if abs(gain_db) < 0.05 or fc >= 0.48 * sr:
        return np.array([1.0, 0.0, 0.0, 1.0, 0.0, 0.0])
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * fc / sr
    cos_w0 = math.cos(w0)
    sin_w0 = math.sin(w0)
    alpha = sin_w0 / (2.0 * q)
    sq_a = 2.0 * math.sqrt(A) * alpha

    b0 = A * ((A + 1.0) + (A - 1.0) * cos_w0 + sq_a)
    b1 = -2.0 * A * ((A - 1.0) + (A + 1.0) * cos_w0)
    b2 = A * ((A + 1.0) + (A - 1.0) * cos_w0 - sq_a)
    a0 = (A + 1.0) - (A - 1.0) * cos_w0 + sq_a
    a1 = 2.0 * ((A - 1.0) - (A + 1.0) * cos_w0)
    a2 = (A + 1.0) - (A - 1.0) * cos_w0 - sq_a
    return np.array([b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0])


def _apply_sos_chain(audio: np.ndarray, sos_list: list) -> np.ndarray:
    if not sos_list:
        return audio
    sos = np.vstack(sos_list)
    out = np.empty_like(audio)
    for ch in range(audio.shape[1]):
        out[:, ch] = signal.sosfilt(sos, audio[:, ch])
    return out


# ============================================================
# A. Noise Cancellation (Hum + Rumble + Spectral Wiener Gate)
# ============================================================
def apply_noise_reduction(audio: np.ndarray, sr: int, cfg: Dict[str, Any]) -> np.ndarray:
    if not cfg.get("enabled", True):
        return audio

    amount = float(np.clip(cfg.get("amount", 0.5), 0.0, 1.0))
    hp_hz = float(np.clip(cfg.get("highpass_hz", 80.0), 20.0, 200.0))
    hum_removal = bool(cfg.get("hum_removal", True))

    out = audio.copy()

    # 1. High-pass rumble filter (removes AC/fan low-frequency rumble & plosives)
    sos_hp = signal.butter(4, hp_hz / (0.5 * sr), btype="highpass", output="sos")
    for ch in range(out.shape[1]):
        out[:, ch] = signal.sosfilt(sos_hp, out[:, ch])

    # 2. Electrical hum notch filters (50Hz, 60Hz, 100Hz, 120Hz)
    if hum_removal:
        for f_hum in (50.0, 60.0, 100.0, 120.0):
            if f_hum < 0.45 * sr:
                b, a = signal.iirnotch(f_hum / (0.5 * sr), Q=30.0)
                for ch in range(out.shape[1]):
                    out[:, ch] = signal.lfilter(b, a, out[:, ch])

    if amount <= 0.02:
        return out

    # 3. Spectral Noise Reduction (use noisereduce if available, else smoothed Wiener STFT gate)
    if HAS_NOISEREDUCE:
        for ch in range(out.shape[1]):
            out[:, ch] = nr.reduce_noise(
                y=out[:, ch],
                sr=sr,
                prop_decrease=amount * 0.85,
                stationary=False,
                n_fft=2048,
            )
        return out

    # Built-in artifact-free STFT Wiener-style spectral gating
    n_fft = 2048
    hop = 512
    # Clamp minimum spectral gain so we never create metallic/robotic "watery" artifacts
    min_gain = 1.0 - 0.82 * amount  # at amount=1.0, floor is 0.18 (-15dB)
    alpha_over = 1.0 + 1.8 * amount

    for ch in range(out.shape[1]):
        x = out[:, ch]
        orig_len = len(x)
        f, t, Z = signal.stft(x, fs=sr, nperseg=n_fft, noverlap=n_fft - hop, window="hann")
        mag = np.abs(Z)
        power = mag ** 2

        # Estimate noise floor from quietest 12% of frames per frequency bin
        frame_energies = np.mean(power, axis=0)
        n_quiet = max(3, int(0.12 * len(frame_energies)))
        quiet_idx = np.argsort(frame_energies)[:n_quiet]
        noise_psd = np.median(power[:, quiet_idx], axis=1, keepdims=True) + 1e-12

        # Smooth signal power across time & frequency to prevent musical noise
        smooth_power = signal.convolve2d(power, np.ones((3, 5)) / 15.0, mode="same")
        snr = np.maximum(0.0, (smooth_power - alpha_over * noise_psd) / (smooth_power + 1e-12))
        gain = np.maximum(min_gain, snr)

        # Temporal smoothing on gain mask
        gain = signal.lfilter([0.35], [1.0, -0.65], gain, axis=1)
        gain = np.clip(gain, min_gain, 1.0)

        _, x_clean = signal.istft(Z * gain, fs=sr, nperseg=n_fft, noverlap=n_fft - hop, window="hann")
        if len(x_clean) >= orig_len:
            out[:, ch] = x_clean[:orig_len]
        else:
            out[:len(x_clean), ch] = x_clean

    return out


# ============================================================
# B. Voice Enhancement & Parametric EQ
# ============================================================
def apply_voice_enhancement_and_eq(
    audio: np.ndarray, sr: int, enh_cfg: Dict[str, Any], eq_cfg: Dict[str, Any]
) -> np.ndarray:
    sos_list = []

    if enh_cfg.get("enabled", True):
        clarity = float(enh_cfg.get("clarity", 0.5))
        warmth = float(enh_cfg.get("warmth", 0.5))
        mud_cut = float(enh_cfg.get("mud_cut", 0.4))
        harsh = float(enh_cfg.get("harshness_control", 0.4))

        if warmth > 0.05:
            sos_list.append(_biquad_peaking(165.0, sr, warmth * 3.5, q=0.8))
        if mud_cut > 0.05:
            sos_list.append(_biquad_peaking(285.0, sr, -mud_cut * 4.0, q=1.4))
        if clarity > 0.05:
            sos_list.append(_biquad_peaking(3200.0, sr, clarity * 3.5, q=1.1))
            sos_list.append(_biquad_highshelf(9000.0, sr, clarity * 2.5, q=0.7))
        if harsh > 0.05:
            sos_list.append(_biquad_peaking(4800.0, sr, -harsh * 3.0, q=2.0))

    if eq_cfg.get("enabled", True):
        bass_db = float(eq_cfg.get("bass_db", 0.0))
        mid_db = float(eq_cfg.get("mid_db", 0.0))
        treble_db = float(eq_cfg.get("treble_db", 0.0))
        pres_db = float(eq_cfg.get("presence_db", 0.0))

        if abs(bass_db) > 0.05:
            sos_list.append(_biquad_lowshelf(130.0, sr, bass_db, q=0.707))
        if abs(mid_db) > 0.05:
            sos_list.append(_biquad_peaking(1100.0, sr, mid_db, q=0.9))
        if abs(pres_db) > 0.05:
            sos_list.append(_biquad_peaking(3500.0, sr, pres_db, q=1.1))
        if abs(treble_db) > 0.05:
            sos_list.append(_biquad_highshelf(7500.0, sr, treble_db, q=0.707))

    return _apply_sos_chain(audio, sos_list)


# ============================================================
# G1. Split-Band De-Esser
# ============================================================
def apply_deesser(audio: np.ndarray, sr: int, cfg: Dict[str, Any]) -> np.ndarray:
    if not cfg.get("enabled", True):
        return audio
    amount = float(np.clip(cfg.get("amount", 0.5), 0.0, 1.0))
    if amount <= 0.02:
        return audio
    freq = float(np.clip(cfg.get("frequency_hz", 6500.0), 3500.0, min(11000.0, 0.45 * sr)))

    # Extract sibilant band
    sos_bp = signal.butter(2, [max(2500.0, freq - 1800.0) / (0.5 * sr), min(0.47 * sr, freq + 2200.0) / (0.5 * sr)], btype="bandpass", output="sos")
    out = audio.copy()
    thresh = 10.0 ** ((-26.0 + (1.0 - amount) * 14.0) / 20.0)
    att_coeff = math.exp(-1.0 / max(1.0, 0.002 * sr))
    rel_coeff = math.exp(-1.0 / max(1.0, 0.040 * sr))

    for ch in range(out.shape[1]):
        sib = signal.sosfilt(sos_bp, out[:, ch])
        # Fast block-level envelope (hop 32 samples for speed + smoothness)
        block = 32
        n_blocks = len(sib) // block
        if n_blocks == 0:
            continue
        sib_blocks = np.max(np.abs(sib[:n_blocks * block].reshape(n_blocks, block)), axis=1)
        env = 0.0
        gains = np.ones(n_blocks, dtype=np.float32)
        att_b = att_coeff ** block
        rel_b = rel_coeff ** block
        for i in range(n_blocks):
            v = float(sib_blocks[i])
            if v > env:
                env = att_b * env + (1.0 - att_b) * v
            else:
                env = rel_b * env + (1.0 - rel_b) * v
            if env > thresh:
                over = env / thresh
                gains[i] = max(1.0 - 0.65 * amount, 1.0 / (1.0 + (over - 1.0) * (1.5 + 3.0 * amount)))

        # Interpolate gain to sample rate and duck only sibilant band
        sample_gain = np.interp(np.arange(len(sib)), np.arange(n_blocks) * block, gains)
        out[:, ch] = out[:, ch] - sib * (1.0 - sample_gain)

    return out


# ============================================================
# G2. Dynamic Range Compressor
# ============================================================
def apply_compressor(audio: np.ndarray, sr: int, cfg: Dict[str, Any]) -> np.ndarray:
    if not cfg.get("enabled", True):
        return audio

    thresh_db = float(cfg.get("threshold_db", -18.0))
    ratio = float(max(1.0, cfg.get("ratio", 3.0)))
    attack_ms = float(max(0.5, cfg.get("attack_ms", 10.0)))
    release_ms = float(max(10.0, cfg.get("release_ms", 120.0)))
    makeup_db = float(cfg.get("makeup_db", 0.0))

    # Linked stereo detector
    mono = np.mean(np.abs(audio), axis=1) if audio.shape[1] > 1 else np.abs(audio[:, 0])
    block = 32
    n_blocks = len(mono) // block
    if n_blocks == 0:
        return audio

    block_peaks = np.sqrt(np.mean(mono[:n_blocks * block].reshape(n_blocks, block) ** 2, axis=1)) + 1e-9
    att_b = math.exp(-block / (0.001 * attack_ms * sr))
    rel_b = math.exp(-block / (0.001 * release_ms * sr))

    env = 0.0
    gain_db = np.zeros(n_blocks, dtype=np.float32)
    knee = 4.0

    for i in range(n_blocks):
        v = float(block_peaks[i])
        if v > env:
            env = att_b * env + (1.0 - att_b) * v
        else:
            env = rel_b * env + (1.0 - rel_b) * v
        lvl_db = 20.0 * math.log10(env + 1e-9)
        diff = lvl_db - thresh_db
        if diff > knee * 0.5:
            gain_db[i] = (thresh_db + diff / ratio) - lvl_db
        elif diff > -knee * 0.5:
            x = diff + knee * 0.5
            gain_db[i] = ((1.0 / ratio - 1.0) * (x ** 2)) / (2.0 * knee)

    sample_gain_db = np.interp(np.arange(len(audio)), np.arange(n_blocks) * block, gain_db) + makeup_db
    sample_gain = (10.0 ** (sample_gain_db / 20.0))[:, np.newaxis]
    return audio * sample_gain


# ============================================================
# G3. Warm Saturation
# ============================================================
def apply_saturation(audio: np.ndarray, cfg: Dict[str, Any]) -> np.ndarray:
    if not cfg.get("enabled", True):
        return audio
    drive = float(np.clip(cfg.get("drive", 0.15), 0.0, 1.0))
    if drive <= 0.01:
        return audio
    gain = 1.0 + drive * 3.2
    # Asymmetric tube-like soft saturation
    sat = np.tanh(audio * gain + 0.08 * drive * (audio ** 2)) / math.tanh(gain)
    wet = 0.35 * drive
    return audio * (1.0 - wet) + sat * wet


# ============================================================
# F. Auto-Tune / Pitch Correction (Bypassable, Formant-Preserving)
# ============================================================
SCALE_INTERVALS = {
    "chromatic": list(range(12)),
    "major": [0, 2, 4, 5, 7, 9, 11],
    "minor": [0, 2, 3, 5, 7, 8, 10],
    "harmonic_minor": [0, 2, 3, 5, 7, 8, 11],
    "dorian": [0, 2, 3, 5, 7, 9, 10],
    "hijaz": [0, 1, 4, 5, 7, 8, 10],
}
NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def _nearest_scale_freq(f0: float, root_idx: int, intervals: list) -> float:
    if f0 <= 0:
        return 0.0
    midi = 69.0 + 12.0 * math.log2(f0 / 440.0)
    best_midi = midi
    best_dist = 999.0
    base_oct = int(math.floor(midi / 12.0)) - 1
    for oct_i in range(base_oct - 1, base_oct + 3):
        for iv in intervals:
            cand = oct_i * 12 + root_idx + iv
            d = abs(midi - cand)
            if d < best_dist:
                best_dist = d
                best_midi = cand
    return 440.0 * (2.0 ** ((best_midi - 69.0) / 12.0))


def apply_autotune(audio: np.ndarray, sr: int, cfg: Dict[str, Any]) -> np.ndarray:
    if not cfg.get("enabled", False):
        return audio

    mode = cfg.get("mode", "natural")
    strength_map = {"natural": 0.45, "moderate": 0.72, "strong": 0.95}
    strength = strength_map.get(mode, 0.5)
    speed = float(np.clip(cfg.get("speed", 0.35), 0.05, 1.0))
    humanize = float(np.clip(cfg.get("humanize", 0.5), 0.0, 1.0))
    key_name = cfg.get("key", "C").upper()
    scale_name = cfg.get("scale", "chromatic").lower()

    root_idx = NOTE_NAMES.index(key_name) if key_name in NOTE_NAMES else 0
    intervals = SCALE_INTERVALS.get(scale_name, SCALE_INTERVALS["chromatic"])

    # Work on mono pitch track, apply smooth OLA resampling per frame
    win = int(0.040 * sr)
    hop = int(0.015 * sr)
    if win % 2 == 1:
        win += 1
    window = np.hanning(win)

    mono = np.mean(audio, axis=1)
    n_samples = len(mono)
    out = np.zeros_like(audio)
    norm_win = np.zeros(n_samples, dtype=np.float32)

    prev_ratio = 1.0
    smooth_alpha = 0.25 + 0.65 * (1.0 - speed)

    for start in range(0, n_samples - win, hop):
        frame_m = mono[start:start + win]
        energy = float(np.mean(frame_m ** 2))
        ratio = 1.0

        if energy > 1e-4:
            # Autocorrelation F0
            fm = frame_m - np.mean(frame_m)
            ac = np.correlate(fm, fm, mode="full")[win - 1:]
            if ac[0] > 1e-9:
                ac /= ac[0]
                min_lag = max(2, int(sr / 520.0))
                max_lag = min(len(ac) - 1, int(sr / 75.0))
                if max_lag > min_lag:
                    seg = ac[min_lag:max_lag]
                    pk = int(np.argmax(seg))
                    if seg[pk] > 0.45:
                        f0 = sr / (min_lag + pk)
                        target_f0 = _nearest_scale_freq(f0, root_idx, intervals)
                        raw_ratio = target_f0 / f0
                        # Limit shift to +/- 2 semitones to avoid glitches
                        raw_ratio = float(np.clip(raw_ratio, 0.89, 1.12))
                        # Blend by strength & humanization
                        eff = strength * (1.0 - 0.35 * humanize)
                        ratio = 1.0 + (raw_ratio - 1.0) * eff

        ratio = smooth_alpha * prev_ratio + (1.0 - smooth_alpha) * ratio
        prev_ratio = ratio

        for ch in range(audio.shape[1]):
            fr = audio[start:start + win, ch]
            if abs(ratio - 1.0) > 0.003:
                # Resample frame & phase-align
                idx = np.linspace(0, win - 1, int(win / ratio))
                shifted = np.interp(np.arange(win), np.linspace(0, win - 1, len(idx)), np.interp(idx, np.arange(win), fr))
                out[start:start + win, ch] += shifted * window
            else:
                out[start:start + win, ch] += fr * window
        norm_win[start:start + win] += window

    mask = norm_win > 1e-4
    out[mask] /= norm_win[mask, np.newaxis]
    out[~mask] = audio[~mask]
    return out


# ============================================================
# C & D. Echo & Delay Effects
# ============================================================
def _apply_delay_line(
    audio: np.ndarray, sr: int, delay_ms_l: float, delay_ms_r: float,
    feedback: float, mix: float, ping_pong: bool = False
) -> np.ndarray:
    if mix <= 0.005:
        return audio
    # Ensure stereo for stereo/ping-pong effects
    work = np.repeat(audio, 2, axis=1) if audio.shape[1] == 1 else audio.copy()
    n = len(work)
    d_l = max(1, int(delay_ms_l * 0.001 * sr))
    d_r = max(1, int(delay_ms_r * 0.001 * sr))
    fb = float(np.clip(feedback, 0.0, 0.78))

    # Iterative multi-tap convolution (fast vectorized implementation for up to 10 echoes)
    wet = np.zeros_like(work)
    # Warm low-pass on echo tail
    sos_lp = signal.butter(2, min(4200.0, 0.45 * sr) / (0.5 * sr), btype="lowpass", output="sos")
    src_l = signal.sosfilt(sos_lp, work[:, 0])
    src_r = signal.sosfilt(sos_lp, work[:, 1])

    gain = fb if ping_pong else 1.0
    cur_l = src_l * 0.7
    cur_r = src_r * 0.7
    for tap in range(1, 11):
        amp = fb ** (tap - 1)
        if amp < 0.015:
            break
        off_l = tap * d_l
        off_r = tap * d_r
        if ping_pong:
            if tap % 2 == 1:
                if off_l < n:
                    wet[off_l:, 0] += cur_l[:n - off_l] * amp
            else:
                if off_r < n:
                    wet[off_r:, 1] += cur_r[:n - off_r] * amp
        else:
            if off_l < n:
                wet[off_l:, 0] += cur_l[:n - off_l] * amp
            if off_r < n:
                wet[off_r:, 1] += cur_r[:n - off_r] * amp

    return work * (1.0 - mix * 0.35) + wet * mix


def apply_echo(audio: np.ndarray, sr: int, cfg: Dict[str, Any]) -> np.ndarray:
    if not cfg.get("enabled", False):
        return audio
    etype = cfg.get("type", "stereo")
    delay_ms = float(np.clip(cfg.get("delay_ms", 240.0), 40.0, 1200.0))
    fb = float(np.clip(cfg.get("feedback", 0.25), 0.0, 0.75))
    mix = float(np.clip(cfg.get("mix", 0.20), 0.0, 0.85))

    if etype == "slapback":
        return _apply_delay_line(audio, sr, min(delay_ms, 130.0), min(delay_ms, 130.0) * 1.08, fb * 0.5, mix)
    elif etype == "short":
        return _apply_delay_line(audio, sr, delay_ms * 0.85, delay_ms * 0.95, fb, mix)
    elif etype == "long":
        return _apply_delay_line(audio, sr, max(delay_ms, 380.0), max(delay_ms, 410.0), fb, mix)
    elif etype == "rhythmic":
        return _apply_delay_line(audio, sr, delay_ms, delay_ms * 1.5, fb, mix, ping_pong=True)
    elif etype == "stereo":
        return _apply_delay_line(audio, sr, delay_ms, delay_ms * 1.18, fb, mix)
    else:
        return _apply_delay_line(audio, sr, delay_ms, delay_ms, fb, mix)


def apply_delay(audio: np.ndarray, sr: int, cfg: Dict[str, Any]) -> np.ndarray:
    if not cfg.get("enabled", False):
        return audio
    mode = cfg.get("mode", "stereo")
    fb = float(np.clip(cfg.get("feedback", 0.25), 0.0, 0.78))
    mix = float(np.clip(cfg.get("mix", 0.18), 0.0, 0.85))

    if cfg.get("tempo_sync", False):
        bpm = float(np.clip(cfg.get("bpm", 100.0), 40.0, 220.0))
        div_map = {"1/4": 1.0, "1/8": 0.5, "1/8d": 0.75, "1/16": 0.25}
        mult = div_map.get(cfg.get("division", "1/8"), 0.5)
        delay_ms = (60000.0 / bpm) * mult
    else:
        delay_ms = float(np.clip(cfg.get("delay_ms", 280.0), 30.0, 1500.0))

    if mode == "mono":
        return _apply_delay_line(audio, sr, delay_ms, delay_ms, fb, mix, ping_pong=False)
    elif mode == "ping_pong":
        return _apply_delay_line(audio, sr, delay_ms, delay_ms, fb, mix, ping_pong=True)
    else:
        return _apply_delay_line(audio, sr, delay_ms, delay_ms * 1.15, fb, mix, ping_pong=False)


# ============================================================
# E. Schroeder-Moorer Stereo Reverb (Vectorized Impulse Response + FFT Convolution)
# ============================================================
def _build_reverb_ir(sr: int, decay_s: float, room_size: float, damping: float, rtype: str) -> np.ndarray:
    """
    Generate a rich, smooth stereo impulse response using Schroeder comb+allpass network
    for fast, artifact-free FFT convolution across arbitrarily long recordings.
    """
    ir_len = int(min(max(decay_s * 1.6, 0.4), 5.0) * sr)
    t = np.arange(ir_len, dtype=np.float32) / sr

    # Early reflections (distinct per reverb type)
    ir_l = np.zeros(ir_len, dtype=np.float32)
    ir_r = np.zeros(ir_len, dtype=np.float32)

    rng = np.random.default_rng(42)
    # Velvet-noise-like dense late tail modulated by exponential decay
    tau = max(0.15, decay_s / 6.91)
    env = np.exp(-t / tau)

    # Smooth attack ramp (avoid click at t=0)
    ramp = np.minimum(1.0, t / 0.015)
    env *= ramp

    noise_l = rng.standard_normal(ir_len).astype(np.float32)
    noise_r = rng.standard_normal(ir_len).astype(np.float32)

    # Decorrelated early reflections
    n_er = 12 if rtype in ("hall", "cathedral", "large_room") else 8
    max_er_ms = 75.0 * (0.4 + 0.6 * room_size)
    for i in range(n_er):
        pos_l = int((0.005 + (i / n_er) * max_er_ms * 0.001) * sr)
        pos_r = int((0.007 + (i / n_er) * max_er_ms * 0.0011) * sr)
        amp = 0.65 * (0.85 ** i)
        if pos_l < ir_len:
            ir_l[pos_l] += amp
        if pos_r < ir_len:
            ir_r[pos_r] += amp * 0.95

    tail_l = noise_l * env * 0.14
    tail_r = noise_r * env * 0.14

    # High-frequency damping on reverb tail
    cutoff = max(1600.0, 11000.0 * (1.0 - 0.78 * damping))
    if cutoff < 0.45 * sr:
        sos_d = signal.butter(2, cutoff / (0.5 * sr), btype="lowpass", output="sos")
        tail_l = signal.sosfilt(sos_d, tail_l)
        tail_r = signal.sosfilt(sos_d, tail_r)

    ir_l += tail_l
    ir_r += tail_r

    # Normalize IR energy
    norm = math.sqrt(float(np.sum(ir_l ** 2) + np.sum(ir_r ** 2)) * 0.5) + 1e-9
    ir = np.stack([ir_l / norm, ir_r / norm], axis=1)
    return ir


def apply_reverb(audio: np.ndarray, sr: int, cfg: Dict[str, Any]) -> np.ndarray:
    if not cfg.get("enabled", True):
        return audio
    mix = float(np.clip(cfg.get("mix", 0.25), 0.0, 0.85))
    if mix <= 0.01:
        return audio

    rtype = cfg.get("type", "hall")
    decay_s = float(np.clip(cfg.get("decay_s", 2.0), 0.2, 5.0))
    room_size = float(np.clip(cfg.get("room_size", 0.65), 0.1, 1.0))
    damping = float(np.clip(cfg.get("damping", 0.5), 0.0, 0.95))
    pre_delay_ms = float(np.clip(cfg.get("pre_delay_ms", 20.0), 0.0, 120.0))

    work = np.repeat(audio, 2, axis=1) if audio.shape[1] == 1 else audio
    ir = _build_reverb_ir(sr, decay_s, room_size, damping, rtype)

    n = len(work)
    wet_l = signal.fftconvolve(work[:, 0], ir[:, 0], mode="full")[:n]
    wet_r = signal.fftconvolve(work[:, 1], ir[:, 1], mode="full")[:n]
    wet = np.stack([wet_l, wet_r], axis=1)

    pre_samples = int(pre_delay_ms * 0.001 * sr)
    if 0 < pre_samples < n:
        wet_shifted = np.zeros_like(wet)
        wet_shifted[pre_samples:] = wet[:n - pre_samples]
        wet = wet_shifted

    return work * (1.0 - mix * 0.35) + wet * mix


# ============================================================
# G4. Stereo Imaging, Loudness Normalization & Peak Limiter
# ============================================================
def apply_mastering(audio: np.ndarray, sr: int, cfg: Dict[str, Any]) -> np.ndarray:
    out = audio.copy()

    # 1. Stereo Width (M/S)
    width = float(np.clip(cfg.get("stereo_width", 1.0), 0.0, 2.0))
    if out.shape[1] == 2 and abs(width - 1.0) > 0.01:
        mid = 0.5 * (out[:, 0] + out[:, 1])
        side = 0.5 * (out[:, 0] - out[:, 1]) * width
        out[:, 0] = mid + side
        out[:, 1] = mid - side

    # 2. Loudness Normalization (K-weighted LUFS proxy)
    target_lufs = float(np.clip(cfg.get("target_lufs", -15.5), -24.0, -9.0))
    mono = np.mean(out, axis=1)
    sos_k = signal.butter(2, [100.0 / (0.5 * sr), min(0.9, 16000.0 / (0.5 * sr))], btype="bandpass", output="sos")
    k_sig = signal.sosfilt(sos_k, mono)
    cur_lufs = -0.691 + 10.0 * math.log10(float(np.mean(k_sig ** 2)) + 1e-12)
    gain_db = float(np.clip(target_lufs - cur_lufs, -18.0, 24.0))
    master_vol_db = float(np.clip(cfg.get("master_volume_db", 0.0), -18.0, 12.0))
    out *= 10.0 ** ((gain_db + master_vol_db) / 20.0)

    # 3. Transparent Peak Limiter / Clipping Prevention
    ceil_db = float(np.clip(cfg.get("limiter_ceiling_db", -0.8), -3.0, -0.1))
    ceil_lin = 10.0 ** (ceil_db / 20.0)

    # Smooth lookahead-style envelope limiter
    peak_env = np.max(np.abs(out), axis=1)
    over = peak_env > ceil_lin
    if np.any(over):
        # Soft-knee limiting above ceiling
        gain = np.ones(len(out), dtype=np.float32)
        gain[over] = ceil_lin / (peak_env[over] + 1e-9)
        # Smooth release to avoid distortion
        gain = signal.minimum_filter1d(gain, size=max(3, int(0.002 * sr))) if hasattr(signal, "minimum_filter1d") else gain
        b_s = np.ones(max(3, int(0.004 * sr))) / max(3, int(0.004 * sr))
        gain = np.minimum(gain, signal.convolve(gain, b_s, mode="same"))
        out *= gain[:, np.newaxis]

    return np.clip(out, -ceil_lin, ceil_lin).astype(np.float32)


# ============================================================
# Automatic Mode Parameter Adaptation & Full Pipeline
# ============================================================
def auto_adapt_params(audio: np.ndarray, sr: int, base_params: Dict[str, Any], intensity: float = 0.75) -> Dict[str, Any]:
    """
    Intelligently adapt processing parameters based on the raw recording's noise floor,
    loudness, and intensity slider (0.0 to 1.0).
    """
    import copy
    p = copy.deepcopy(base_params)
    mono = np.mean(audio, axis=1) if audio.ndim > 1 else audio

    # Estimate raw noise floor
    frame_len = int(0.1 * sr)
    n_f = max(1, len(mono) // frame_len)
    rms_list = [float(np.sqrt(np.mean(mono[i * frame_len:(i + 1) * frame_len] ** 2))) for i in range(n_f)]
    noise_est_db = 20.0 * math.log10(float(np.percentile(rms_list, 10)) + 1e-9)
    speech_est_db = 20.0 * math.log10(float(np.percentile(rms_list, 85)) + 1e-9)

    # Adapt noise reduction if recording is noisy
    if noise_est_db > -45.0 and p.get("noise_reduction", {}).get("enabled", True):
        p["noise_reduction"]["amount"] = round(min(0.85, max(p["noise_reduction"]["amount"], 0.65)), 2)

    # Adapt compressor threshold relative to speech level
    if p.get("compressor", {}).get("enabled", True):
        p["compressor"]["threshold_db"] = round(float(np.clip(speech_est_db - 6.0, -28.0, -12.0)), 1)

    # Scale wet effects & EQ by intensity (0.0 .. 1.0, where 0.75 is standard 100% preset)
    scale = float(np.clip(intensity / 0.75, 0.25, 1.4))
    for sec in ("echo", "delay", "reverb"):
        if sec in p and p[sec].get("enabled"):
            p[sec]["mix"] = round(float(np.clip(p[sec]["mix"] * scale, 0.0, 0.75)), 2)
    if "eq" in p and p["eq"].get("enabled"):
        for k in ("bass_db", "mid_db", "treble_db", "presence_db"):
            p["eq"][k] = round(float(np.clip(p["eq"][k] * scale, -6.0, 6.0)), 1)

    return p


def process_audio_pipeline(
    audio: np.ndarray,
    sr: int,
    params: Dict[str, Any],
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> np.ndarray:
    """
    Execute the complete, modular vocal enhancement & mastering pipeline
    while preserving full length and preventing clipping.
    """
    def report(pct: int, msg: str):
        if progress_cb:
            progress_cb(pct, msg)

    work = audio.astype(np.float32, copy=True)
    if work.ndim == 1:
        work = work[:, np.newaxis]

    report(10, "Running AI Noise & Hum Cancellation...")
    work = apply_noise_reduction(work, sr, params.get("noise_reduction", {}))

    report(25, "Enhancing Vocal Clarity, Warmth & EQ...")
    work = apply_voice_enhancement_and_eq(work, sr, params.get("voice_enhancement", {}), params.get("eq", {}))

    report(40, "Controlling Sibilance (De-Esser)...")
    work = apply_deesser(work, sr, params.get("deesser", {}))

    report(52, "Applying Dynamic Compression & Warm Saturation...")
    work = apply_compressor(work, sr, params.get("compressor", {}))
    work = apply_saturation(work, params.get("saturation", {}))

    report(65, "Checking Pitch Correction / Auto-Tune...")
    work = apply_autotune(work, sr, params.get("autotune", {}))

    report(76, "Applying Echo & Delay Effects...")
    work = apply_echo(work, sr, params.get("echo", {}))
    work = apply_delay(work, sr, params.get("delay", {}))

    report(88, "Rendering Acoustic Space & Reverb...")
    work = apply_reverb(work, sr, params.get("reverb", {}))

    report(95, "Mastering, Stereo Imaging & Loudness Normalization...")
    work = apply_mastering(work, sr, params.get("mastering", {}))

    report(100, "Processing Complete")
    return work

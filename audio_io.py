import os
import subprocess
import tempfile
import wave
import struct
from typing import Tuple, Dict, Any, Optional

import numpy as np


def get_ffmpeg_bin() -> str:
    return os.environ.get("FFMPEG_PATH", "ffmpeg")


def get_ffprobe_bin() -> str:
    return os.environ.get("FFPROBE_PATH", "ffprobe")


def probe_audio(file_path: str) -> Dict[str, Any]:
    """Probe audio metadata using ffprobe."""
    cmd = [
        get_ffprobe_bin(),
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        str(file_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    import json
    data = json.loads(res.stdout)
    streams = [s for s in data.get("streams", []) if s.get("codec_type") == "audio"]
    if not streams:
        raise ValueError("No audio stream found in file.")
    s = streams[0]
    fmt = data.get("format", {})
    duration = float(s.get("duration") or fmt.get("duration") or 0.0)
    sr = int(s.get("sample_rate") or 44100)
    channels = int(s.get("channels") or 1)
    codec = s.get("codec_name", "unknown")
    bit_rate = int(s.get("bit_rate") or fmt.get("bit_rate") or 0)
    return {
        "duration": duration,
        "sample_rate": sr,
        "channels": channels,
        "codec": codec,
        "bit_rate": bit_rate,
    }


def load_audio(file_path: str, target_sr: Optional[int] = None, force_stereo: bool = False) -> Tuple[np.ndarray, int]:
    """
    Decode any audio format (WAV, MP3, M4A, FLAC, OGG, AAC) via FFmpeg
    into a float32 numpy array of shape (num_samples, num_channels) in [-1.0, 1.0].
    """
    meta = probe_audio(file_path)
    sr = target_sr or meta["sample_rate"]
    channels = 2 if force_stereo else meta["channels"]
    channels = max(1, min(2, channels))

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_wav = tmp.name

    try:
        cmd = [
            get_ffmpeg_bin(),
            "-y",
            "-i", str(file_path),
            "-vn",
            "-ar", str(sr),
            "-ac", str(channels),
            "-c:a", "pcm_f32le",
            tmp_wav,
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"FFmpeg decode failed: {res.stderr[-500:]}")

        audio, actual_sr = _read_wav_f32(tmp_wav)
        return audio, actual_sr
    finally:
        if os.path.exists(tmp_wav):
            os.remove(tmp_wav)


def _read_wav_f32(wav_path: str) -> Tuple[np.ndarray, int]:
    """Read IEEE float32 WAV (or PCM WAV fallback) into (N, C) float32 array."""
    with open(wav_path, "rb") as f:
        header = f.read(12)
        if header[:4] != b"RIFF" or header[8:12] != b"WAVE":
            raise ValueError("Invalid WAV file")

        fmt_tag = 1
        channels = 1
        sr = 44100
        bits_per_sample = 16
        data_bytes = b""

        while True:
            chunk_hdr = f.read(8)
            if len(chunk_hdr) < 8:
                break
            chunk_id, chunk_size = struct.unpack("<4sI", chunk_hdr)
            chunk_data = f.read(chunk_size)
            if chunk_size % 2 == 1:
                f.read(1)
            if chunk_id == b"fmt ":
                fmt_tag, channels, sr, _, _, bits_per_sample = struct.unpack("<HHIIHH", chunk_data[:16])
                if fmt_tag == 0xFFFE and len(chunk_data) >= 26:
                    fmt_tag = struct.unpack("<H", chunk_data[24:26])[0]
            elif chunk_id == b"data":
                data_bytes = chunk_data
                break

        if fmt_tag == 3 and bits_per_sample == 32:
            arr = np.frombuffer(data_bytes, dtype=np.float32).copy()
        elif fmt_tag == 1 and bits_per_sample == 16:
            arr = np.frombuffer(data_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        elif fmt_tag == 1 and bits_per_sample == 32:
            arr = np.frombuffer(data_bytes, dtype=np.int32).astype(np.float32) / 2147483648.0
        else:
            with wave.open(wav_path, "rb") as wf:
                channels = wf.getnchannels()
                sr = wf.getframerate()
                raw = wf.readframes(wf.getnframes())
                arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0

        if channels > 1:
            arr = arr.reshape(-1, channels)
        else:
            arr = arr.reshape(-1, 1)
        return arr, sr


def write_wav_f32(wav_path: str, audio: np.ndarray, sr: int) -> None:
    """Write (N, C) float32 array to IEEE float32 WAV."""
    if audio.ndim == 1:
        audio = audio[:, np.newaxis]
    audio = np.clip(audio, -1.0, 1.0).astype(np.float32)
    num_frames, channels = audio.shape
    raw = audio.tobytes()
    data_size = len(raw)
    byte_rate = sr * channels * 4
    block_align = channels * 4

    with open(wav_path, "wb") as f:
        f.write(b"RIFF")
        f.write(struct.pack("<I", 36 + data_size))
        f.write(b"WAVE")
        f.write(b"fmt ")
        f.write(struct.pack("<IHHIIHH", 16, 3, channels, sr, byte_rate, block_align, 32))
        f.write(b"data")
        f.write(struct.pack("<I", data_size))
        f.write(raw)


def export_audio(
    audio: np.ndarray,
    src_sr: int,
    out_path: str,
    fmt: str = "wav",
    bit_depth: str = "24",
    target_sr: Optional[int] = None,
    channels_mode: str = "stereo",
) -> str:
    """
    Export processed float32 audio to WAV (16-bit PCM, 24-bit PCM, 32-bit float) or MP3 (320k).
    """
    if audio.ndim == 1:
        audio = audio[:, np.newaxis]

    if channels_mode == "mono" and audio.shape[1] > 1:
        audio_out = np.mean(audio, axis=1, keepdims=True)
        out_ch = 1
    elif channels_mode == "stereo" and audio.shape[1] == 1:
        audio_out = np.repeat(audio, 2, axis=1)
        out_ch = 2
    else:
        audio_out = audio
        out_ch = audio_out.shape[1]

    out_sr = target_sr if (target_sr and target_sr > 0) else src_sr

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_f32 = tmp.name

    try:
        write_wav_f32(tmp_f32, audio_out, src_sr)

        cmd = [get_ffmpeg_bin(), "-y", "-i", tmp_f32, "-ar", str(out_sr), "-ac", str(out_ch)]
        if fmt.lower() == "mp3":
            cmd += ["-c:a", "libmp3lame", "-b:a", "320k"]
        else:
            if bit_depth == "16":
                cmd += ["-c:a", "pcm_s16le"]
            elif bit_depth == "32f":
                cmd += ["-c:a", "pcm_f32le"]
            else:
                cmd += ["-c:a", "pcm_s24le"]
        cmd.append(str(out_path))

        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"FFmpeg export failed: {res.stderr[-500:]}")
        return str(out_path)
    finally:
        if os.path.exists(tmp_f32):
            os.remove(tmp_f32)


def compute_waveform_peaks(audio: np.ndarray, num_points: int = 400) -> list:
    """Compute downsampled amplitude envelope for fast UI waveform rendering."""
    mono = np.mean(audio, axis=1) if audio.ndim > 1 else audio
    n = len(mono)
    if n == 0:
        return [0.0] * num_points
    step = max(1, n // num_points)
    peaks = []
    for i in range(0, n, step):
        seg = mono[i:i + step]
        peaks.append(round(float(np.max(np.abs(seg))), 4))
        if len(peaks) >= num_points:
            break
    return peaks

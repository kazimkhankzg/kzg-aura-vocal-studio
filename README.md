# AURA Vocal Studio — AI Audio Enhancement & Vocal Effects Studio

A complete, modular, local-first **AI Audio Enhancement, Reference Matching, and Vocal Mastering Studio** built with Python (FastAPI + NumPy/SciPy DSP + FFmpeg) and a modern dark-studio web interface.

## Key Capabilities

1. **Reference Audio Analysis Engine (`backend/analyzer.py`)**
   - Analyzes any uploaded reference clip (WAV, MP3, M4A, FLAC, OGG) for 6-band frequency balance, warmth, presence, brightness, reverb type & decay time, echo/delay taps, stereo width & correlation, dynamic range, noise floor, loudness (LUFS), and pitch spread.
   - Generates an **editable processing profile** that captures the *processing & spatial style* without cloning the speaker's vocal identity or fundamental pitch.
   - Supports saving, applying, replacing, and resetting multiple reference profiles.

2. **Genuine Modular DSP Engine (`backend/dsp_engine.py`)**
   - **Noise Cancellation**: 4th-order high-pass rumble filter, 50/60/100/120 Hz electrical hum notch filters, and smoothed STFT Wiener spectral gating (auto-upgrades to `noisereduce` if installed).
   - **Voice Enhancement & Parametric EQ**: RBJ biquad filters for warmth, mud cut, vocal presence, harshness control, and Bass/Mid/Presence/Treble EQ.
   - **Split-Band De-Esser**: Targets 4.5–9 kHz sibilance dynamically without dulling vocal clarity.
   - **Dynamic Compressor & Warm Saturation**: Soft-knee RMS/peak compressor + tube-style asymmetric saturation.
   - **Bypassable Auto-Tune / Pitch Correction**: Autocorrelation F0 tracker + key & scale quantization (`chromatic`, `major`, `minor`, `harmonic_minor`, `dorian`, `hijaz`) with speed, humanization, and formant-aware OLA shifting.
   - **Echo & Delay**: Slapback, Short, Long, Rhythmic, Stereo, Ping-Pong, and Tempo-Synced BPM delay lines with damped feedback.
   - **Schroeder-Moorer Stereo Reverb**: FFT-convolved stereo impulse responses for Small Room, Large Room, Hall, Cathedral, Plate, Vocal Studio, Ambient, and Custom spaces.
   - **Mastering**: M/S Stereo Width, K-weighted LUFS loudness normalization, and lookahead Peak Limiter for zero clipping.

3. **6 Professional Vocal Presets (`backend/presets.py`)**
   - **Naats**, **Nasheeds**, **Qawwali**, **Ghazal**, **Podcast**, and **YouTube Video** — plus **Reference Match** and **Custom** presets with Save, Duplicate, Rename, Delete, and Reset to Default.

4. **Before & After Synchronized A/B Player & Multi-Format Export**
   - Dual waveform display, instant time-synced A/B switching, loop playback, seek bar, and volume control.
   - Export **WAV (16-bit PCM, 24-bit PCM, 32-bit Float)** or **MP3 (320 kbps)** at **Original, 44.1 kHz, or 48 kHz**, in **Stereo or Mono**, plus download the untouched original file.

---

## Windows Installation & Startup

### 1. Prerequisites
- **Python 3.10+** (https://www.python.org/downloads/ — check **"Add Python to PATH"** during install)
- **FFmpeg** (https://www.gyan.dev/ffmpeg/builds/ — extract `ffmpeg.exe` and `ffprobe.exe` and add `bin/` to System PATH, or place them inside the `vocal_studio/` folder)

### 2. Install Python Dependencies
Open Command Prompt or PowerShell inside the `vocal_studio` folder:
```bat
pip install -r requirements.txt
```
*(Optional: for even stronger AI noise suppression on noisy mic recordings, run `pip install noisereduce`.)*

### 3. Run the Studio
Double-click **`run_studio.bat`** or run:
```bat
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8765
```
Then open your browser to: **http://127.0.0.1:8765**

---

## Packaging as a Windows Desktop Application (.EXE)

1. Install PyInstaller (and optionally `pywebview` for a native desktop window):
   ```bat
   pip install pyinstaller pywebview
   ```
2. Run the build script:
   ```bat
   python build_windows_exe.py
   ```
3. Copy `ffmpeg.exe` and `ffprobe.exe` into `dist/AURA_Vocal_Studio/`.
4. Launch `dist/AURA_Vocal_Studio/AURA_Vocal_Studio.exe`!

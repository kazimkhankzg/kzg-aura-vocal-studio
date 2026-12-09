import copy
import json
import os
from typing import Dict, Any, List


DEFAULT_PRESETS: Dict[str, Dict[str, Any]] = {
    "naats": {
        "id": "naats",
        "name": "Naats",
        "category": "Devotional Vocal",
        "description": "Warm, emotional, crystal-clear & spacious vocal sound with elegant hall reverb and controlled echo.",
        "is_builtin": True,
        "params": {
            "noise_reduction": {"enabled": True, "amount": 0.55, "hum_removal": True, "highpass_hz": 80},
            "voice_enhancement": {"enabled": True, "clarity": 0.60, "warmth": 0.65, "mud_cut": 0.40, "harshness_control": 0.55},
            "eq": {"enabled": True, "bass_db": 2.0, "mid_db": 1.0, "treble_db": 1.5, "presence_db": 2.5},
            "compressor": {"enabled": True, "threshold_db": -18.0, "ratio": 2.6, "attack_ms": 15.0, "release_ms": 160.0, "makeup_db": 2.5},
            "deesser": {"enabled": True, "amount": 0.50, "frequency_hz": 6500},
            "saturation": {"enabled": True, "drive": 0.18},
            "echo": {"enabled": True, "type": "stereo", "delay_ms": 260, "feedback": 0.28, "mix": 0.22},
            "delay": {"enabled": False, "mode": "stereo", "delay_ms": 340, "feedback": 0.20, "tempo_sync": False, "bpm": 90, "division": "1/8", "mix": 0.12},
            "reverb": {"enabled": True, "type": "hall", "amount": 0.45, "decay_s": 2.4, "pre_delay_ms": 28.0, "room_size": 0.72, "damping": 0.55, "mix": 0.34},
            "autotune": {"enabled": False, "mode": "natural", "key": "C", "scale": "chromatic", "speed": 0.25, "humanize": 0.65, "formant_preserve": True},
            "mastering": {"stereo_width": 1.28, "target_lufs": -15.5, "limiter_ceiling_db": -0.8, "master_volume_db": 0.0},
        },
    },
    "nasheeds": {
        "id": "nasheeds",
        "name": "Nasheeds",
        "category": "Modern Vocal",
        "description": "Polished, forward modern Islamic vocal sound with warm low-mids, stereo reverb, and subtle delay.",
        "is_builtin": True,
        "params": {
            "noise_reduction": {"enabled": True, "amount": 0.60, "hum_removal": True, "highpass_hz": 85},
            "voice_enhancement": {"enabled": True, "clarity": 0.70, "warmth": 0.55, "mud_cut": 0.45, "harshness_control": 0.50},
            "eq": {"enabled": True, "bass_db": 1.5, "mid_db": 1.5, "treble_db": 2.5, "presence_db": 3.0},
            "compressor": {"enabled": True, "threshold_db": -20.0, "ratio": 3.5, "attack_ms": 10.0, "release_ms": 120.0, "makeup_db": 3.5},
            "deesser": {"enabled": True, "amount": 0.55, "frequency_hz": 6800},
            "saturation": {"enabled": True, "drive": 0.22},
            "echo": {"enabled": False, "type": "short", "delay_ms": 180, "feedback": 0.20, "mix": 0.14},
            "delay": {"enabled": True, "mode": "stereo", "delay_ms": 280, "feedback": 0.24, "tempo_sync": False, "bpm": 105, "division": "1/8", "mix": 0.18},
            "reverb": {"enabled": True, "type": "vocal_studio", "amount": 0.38, "decay_s": 1.8, "pre_delay_ms": 20.0, "room_size": 0.60, "damping": 0.45, "mix": 0.28},
            "autotune": {"enabled": False, "mode": "natural", "key": "C", "scale": "major", "speed": 0.40, "humanize": 0.45, "formant_preserve": True},
            "mastering": {"stereo_width": 1.32, "target_lufs": -14.0, "limiter_ceiling_db": -0.6, "master_volume_db": 0.0},
        },
    },
    "qawwali": {
        "id": "qawwali",
        "name": "Qawwali",
        "category": "Traditional Powerful",
        "description": "Rich, spacious & powerful traditional vocal sound with strong presence, hall reverb, and rhythmic delay.",
        "is_builtin": True,
        "params": {
            "noise_reduction": {"enabled": True, "amount": 0.45, "hum_removal": True, "highpass_hz": 75},
            "voice_enhancement": {"enabled": True, "clarity": 0.65, "warmth": 0.72, "mud_cut": 0.35, "harshness_control": 0.45},
            "eq": {"enabled": True, "bass_db": 2.5, "mid_db": 2.0, "treble_db": 2.0, "presence_db": 3.5},
            "compressor": {"enabled": True, "threshold_db": -17.0, "ratio": 3.2, "attack_ms": 18.0, "release_ms": 150.0, "makeup_db": 3.0},
            "deesser": {"enabled": True, "amount": 0.45, "frequency_hz": 6500},
            "saturation": {"enabled": True, "drive": 0.28},
            "echo": {"enabled": True, "type": "rhythmic", "delay_ms": 240, "feedback": 0.30, "mix": 0.24},
            "delay": {"enabled": True, "mode": "ping_pong", "delay_ms": 360, "feedback": 0.26, "tempo_sync": True, "bpm": 110, "division": "1/8", "mix": 0.16},
            "reverb": {"enabled": True, "type": "hall", "amount": 0.50, "decay_s": 2.6, "pre_delay_ms": 30.0, "room_size": 0.78, "damping": 0.50, "mix": 0.36},
            "autotune": {"enabled": False, "mode": "natural", "key": "C", "scale": "chromatic", "speed": 0.20, "humanize": 0.70, "formant_preserve": True},
            "mastering": {"stereo_width": 1.35, "target_lufs": -14.5, "limiter_ceiling_db": -0.7, "master_volume_db": 0.0},
        },
    },
    "ghazal": {
        "id": "ghazal",
        "name": "Ghazal",
        "category": "Intimate Expressive",
        "description": "Soft, intimate, emotionally expressive vocal sound with gentle compression and subtle plate reverb.",
        "is_builtin": True,
        "params": {
            "noise_reduction": {"enabled": True, "amount": 0.55, "hum_removal": True, "highpass_hz": 80},
            "voice_enhancement": {"enabled": True, "clarity": 0.55, "warmth": 0.75, "mud_cut": 0.30, "harshness_control": 0.60},
            "eq": {"enabled": True, "bass_db": 2.0, "mid_db": 0.5, "treble_db": 1.0, "presence_db": 2.0},
            "compressor": {"enabled": True, "threshold_db": -16.0, "ratio": 2.2, "attack_ms": 20.0, "release_ms": 180.0, "makeup_db": 2.0},
            "deesser": {"enabled": True, "amount": 0.55, "frequency_hz": 6200},
            "saturation": {"enabled": True, "drive": 0.15},
            "echo": {"enabled": True, "type": "slapback", "delay_ms": 115, "feedback": 0.15, "mix": 0.10},
            "delay": {"enabled": False, "mode": "mono", "delay_ms": 250, "feedback": 0.15, "tempo_sync": False, "bpm": 80, "division": "1/4", "mix": 0.08},
            "reverb": {"enabled": True, "type": "plate", "amount": 0.32, "decay_s": 1.6, "pre_delay_ms": 18.0, "room_size": 0.52, "damping": 0.60, "mix": 0.24},
            "autotune": {"enabled": False, "mode": "natural", "key": "C", "scale": "chromatic", "speed": 0.20, "humanize": 0.75, "formant_preserve": True},
            "mastering": {"stereo_width": 1.18, "target_lufs": -16.5, "limiter_ceiling_db": -1.0, "master_volume_db": 0.0},
        },
    },
    "podcast": {
        "id": "podcast",
        "name": "Podcast",
        "category": "Broadcast Spoken",
        "description": "Broadcast-quality dry, clean spoken voice with strong noise removal, crisp clarity, and consistent loudness.",
        "is_builtin": True,
        "params": {
            "noise_reduction": {"enabled": True, "amount": 0.78, "hum_removal": True, "highpass_hz": 95},
            "voice_enhancement": {"enabled": True, "clarity": 0.75, "warmth": 0.50, "mud_cut": 0.55, "harshness_control": 0.55},
            "eq": {"enabled": True, "bass_db": 1.5, "mid_db": 1.5, "treble_db": 2.0, "presence_db": 3.0},
            "compressor": {"enabled": True, "threshold_db": -22.0, "ratio": 4.2, "attack_ms": 6.0, "release_ms": 95.0, "makeup_db": 4.5},
            "deesser": {"enabled": True, "amount": 0.65, "frequency_hz": 6800},
            "saturation": {"enabled": True, "drive": 0.10},
            "echo": {"enabled": False, "type": "short", "delay_ms": 120, "feedback": 0.10, "mix": 0.0},
            "delay": {"enabled": False, "mode": "mono", "delay_ms": 200, "feedback": 0.10, "tempo_sync": False, "bpm": 100, "division": "1/8", "mix": 0.0},
            "reverb": {"enabled": True, "type": "small_room", "amount": 0.08, "decay_s": 0.45, "pre_delay_ms": 5.0, "room_size": 0.20, "damping": 0.75, "mix": 0.06},
            "autotune": {"enabled": False, "mode": "natural", "key": "C", "scale": "chromatic", "speed": 0.0, "humanize": 1.0, "formant_preserve": True},
            "mastering": {"stereo_width": 1.0, "target_lufs": -16.0, "limiter_ceiling_db": -1.0, "master_volume_db": 0.0},
        },
    },
    "youtube": {
        "id": "youtube",
        "name": "YouTube Video",
        "category": "Content Creator",
        "description": "Crisp, engaging content creator voice with noise removal, strong intelligibility, and controlled loudness.",
        "is_builtin": True,
        "params": {
            "noise_reduction": {"enabled": True, "amount": 0.72, "hum_removal": True, "highpass_hz": 90},
            "voice_enhancement": {"enabled": True, "clarity": 0.80, "warmth": 0.48, "mud_cut": 0.50, "harshness_control": 0.50},
            "eq": {"enabled": True, "bass_db": 1.0, "mid_db": 2.0, "treble_db": 3.0, "presence_db": 3.5},
            "compressor": {"enabled": True, "threshold_db": -21.0, "ratio": 3.8, "attack_ms": 8.0, "release_ms": 100.0, "makeup_db": 4.0},
            "deesser": {"enabled": True, "amount": 0.60, "frequency_hz": 7000},
            "saturation": {"enabled": True, "drive": 0.14},
            "echo": {"enabled": False, "type": "short", "delay_ms": 120, "feedback": 0.10, "mix": 0.0},
            "delay": {"enabled": False, "mode": "mono", "delay_ms": 200, "feedback": 0.10, "tempo_sync": False, "bpm": 100, "division": "1/8", "mix": 0.0},
            "reverb": {"enabled": True, "type": "small_room", "amount": 0.10, "decay_s": 0.50, "pre_delay_ms": 6.0, "room_size": 0.22, "damping": 0.70, "mix": 0.08},
            "autotune": {"enabled": False, "mode": "natural", "key": "C", "scale": "chromatic", "speed": 0.0, "humanize": 1.0, "formant_preserve": True},
            "mastering": {"stereo_width": 1.05, "target_lufs": -14.0, "limiter_ceiling_db": -0.8, "master_volume_db": 0.0},
        },
    },
}


class PresetManager:
    def __init__(self, storage_path: str):
        self.storage_path = storage_path
        os.makedirs(os.path.dirname(storage_path), exist_ok=True)
        self._load()

    def _load(self) -> None:
        if os.path.exists(self.storage_path):
            try:
                with open(self.storage_path, "r", encoding="utf-8") as f:
                    self.presets = json.load(f)
                # Ensure all 6 builtins exist
                for k, v in DEFAULT_PRESETS.items():
                    if k not in self.presets:
                        self.presets[k] = copy.deepcopy(v)
                return
            except Exception:
                pass
        self.presets = copy.deepcopy(DEFAULT_PRESETS)
        self._save()

    def _save(self) -> None:
        with open(self.storage_path, "w", encoding="utf-8") as f:
            json.dump(self.presets, f, indent=2)

    def list_presets(self) -> List[Dict[str, Any]]:
        return list(self.presets.values())

    def get_preset(self, preset_id: str) -> Dict[str, Any]:
        if preset_id not in self.presets:
            raise KeyError(f"Preset '{preset_id}' not found")
        return copy.deepcopy(self.presets[preset_id])

    def save_custom_preset(self, name: str, params: Dict[str, Any], description: str = "", category: str = "Custom") -> Dict[str, Any]:
        slug = "custom_" + "".join(c.lower() if c.isalnum() else "_" for c in name).strip("_")
        base_slug = slug
        idx = 1
        while slug in self.presets and self.presets[slug].get("is_builtin"):
            slug = f"{base_slug}_{idx}"
            idx += 1
        preset = {
            "id": slug,
            "name": name,
            "category": category,
            "description": description or "Custom user vocal preset.",
            "is_builtin": False,
            "params": copy.deepcopy(params),
        }
        self.presets[slug] = preset
        self._save()
        return copy.deepcopy(preset)

    def update_preset(self, preset_id: str, name: str = None, params: Dict[str, Any] = None) -> Dict[str, Any]:
        if preset_id not in self.presets:
            raise KeyError(f"Preset '{preset_id}' not found")
        if name is not None:
            self.presets[preset_id]["name"] = name
        if params is not None:
            self.presets[preset_id]["params"] = copy.deepcopy(params)
        self._save()
        return copy.deepcopy(self.presets[preset_id])

    def duplicate_preset(self, preset_id: str, new_name: str = None) -> Dict[str, Any]:
        src = self.get_preset(preset_id)
        name = new_name or f"{src['name']} (Copy)"
        return self.save_custom_preset(name, src["params"], src.get("description", ""), "Custom")

    def delete_preset(self, preset_id: str) -> bool:
        if preset_id not in self.presets:
            raise KeyError(f"Preset '{preset_id}' not found")
        if self.presets[preset_id].get("is_builtin"):
            raise ValueError("Cannot delete a built-in preset. Use Reset to Default instead.")
        del self.presets[preset_id]
        self._save()
        return True

    def reset_preset(self, preset_id: str) -> Dict[str, Any]:
        if preset_id not in DEFAULT_PRESETS:
            raise ValueError("Only built-in presets can be reset to factory defaults.")
        self.presets[preset_id] = copy.deepcopy(DEFAULT_PRESETS[preset_id])
        self._save()
        return copy.deepcopy(self.presets[preset_id])

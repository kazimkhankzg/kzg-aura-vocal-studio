// ============================================================
// AURA VOCAL STUDIO - Frontend Application Controller
// ============================================================
const state = {
  mode: "simple",
  refFile: null,
  refAnalysis: null,
  savedProfiles: [],
  rawFile: null,
  presets: [],
  selectedPresetId: "naats",
  currentParams: null,
  currentJob: null,
  activeAB: "A", // A = Original, B = Processed
  isPlaying: false,
  duration: 0,
};

// Dual synchronized Audio elements for instant A/B switching
const audioA = new Audio();
const audioB = new Audio();
audioA.preload = "auto";
audioB.preload = "auto";

// DOM Refs
const el = (id) => document.getElementById(id);

function setStatus(text) {
  el("studioStatus").textContent = text;
}

function fmtTime(sec) {
  if (!isFinite(sec) || sec < 0) return "0:00";
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${s < 10 ? "0" : ""}${s}`;
}

// ============================================================
// Mode Switching (Simple vs Advanced)
// ============================================================
el("btnSimpleMode").onclick = () => {
  state.mode = "simple";
  el("btnSimpleMode").classList.add("active");
  el("btnAdvancedMode").classList.remove("active");
  el("advancedMixerPanel").classList.add("hidden");
};

el("btnAdvancedMode").onclick = () => {
  state.mode = "advanced";
  el("btnAdvancedMode").classList.add("active");
  el("btnSimpleMode").classList.remove("active");
  el("advancedMixerPanel").classList.remove("hidden");
  renderAdvancedMixer();
};

// ============================================================
// File Uploads (Reference & Raw)
// ============================================================
async function uploadFile(kind, file) {
  setStatus(`Uploading ${kind}...`);
  const fd = new FormData();
  fd.append("file", file);
  const res = await fetch(`/api/upload/${kind}`, { method: "POST", body: fd });
  if (!res.ok) {
    const err = await res.json();
    alert(`Upload failed: ${err.detail || res.statusText}`);
    setStatus("Upload Error");
    return null;
  }
  const data = await res.json();
  setStatus("Ready");
  return data;
}

el("refFileInput").onchange = async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  const rec = await uploadFile("reference", file);
  if (!rec) return;
  state.refFile = rec;
  el("refFileName").textContent = rec.filename;
  el("refMeta").textContent = `${fmtTime(rec.duration)} · ${rec.sample_rate} Hz · ${rec.channels}ch`;
  el("btnAnalyzeRef").disabled = false;
};

el("btnReplaceRef").onclick = () => el("refFileInput").click();

el("btnResetRef").onclick = () => {
  state.refFile = null;
  state.refAnalysis = null;
  el("refFileName").textContent = "Drop Reference Clip (WAV / MP3)";
  el("refMeta").textContent = "Analyzes EQ, reverb, echo, width & dynamics";
  el("btnAnalyzeRef").disabled = true;
  el("btnSaveProfile").disabled = true;
  el("refAnalysisBox").classList.add("hidden");
  renderPresets();
};

el("rawFileInput").onchange = async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  const rec = await uploadFile("raw", file);
  if (!rec) return;
  state.rawFile = rec;
  state.duration = rec.duration;
  el("rawFileName").textContent = rec.filename;
  el("rawMeta").textContent = `${fmtTime(rec.duration)} · ${rec.sample_rate} Hz · ${rec.channels}ch`;
  el("btnProcessAudio").disabled = false;
  el("btnDownloadRaw").classList.remove("hidden");

  // Load into Player A
  audioA.src = `/api/audio/raw/${rec.id}`;
  audioB.src = "";
  state.currentJob = null;
  switchAB("A");
  el("btnModeB").disabled = true;
  el("btnPlayPause").disabled = false;
  el("seekBar").disabled = false;
  el("btnExportAudio").disabled = true;
  el("exportReadyBadge").classList.add("hidden");
  drawWaveform(el("waveOrigCanvas"), rec.waveform, "#f59e0b", 0);
  drawWaveform(el("waveProcCanvas"), [], "#10b981", 0);
  el("timeReadout").textContent = `0:00 / ${fmtTime(rec.duration)}`;
};

el("btnDownloadRaw").onclick = () => {
  if (!state.rawFile) return;
  window.location.href = `/api/download/original/${state.rawFile.id}`;
};

// ============================================================
// Reference Audio Analyzer & Profiles
// ============================================================
el("btnAnalyzeRef").onclick = async () => {
  if (!state.refFile) return;
  setStatus("Analyzing Reference...");
  el("btnAnalyzeRef").disabled = true;
  try {
    const res = await fetch(`/api/analyze/${state.refFile.id}`, { method: "POST" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Analysis failed");
    state.refAnalysis = data;
    el("btnSaveProfile").disabled = false;
    renderAnalysisBox(data);
    // Auto-select Reference Match
    state.selectedPresetId = "reference_match";
    state.currentParams = JSON.parse(JSON.stringify(data.profile));
    renderPresets();
    if (state.mode === "advanced") renderAdvancedMixer();
    setStatus("Reference Analyzed");
  } catch (err) {
    alert(err.message);
    setStatus("Analysis Error");
  } finally {
    el("btnAnalyzeRef").disabled = false;
  }
};

function renderAnalysisBox(data) {
  const m = data.metrics;
  el("refAnalysisBox").classList.remove("hidden");
  el("refMetricsGrid").innerHTML = `
    <div class="metric-chip"><span>Warmth / Presence</span><strong>${m.warmth_score}% / ${m.presence_score}%</strong></div>
    <div class="metric-chip"><span>Brightness / Space</span><strong>${m.brightness_score}% / ${m.space_depth_score}%</strong></div>
    <div class="metric-chip"><span>Reverb Detected</span><strong>${m.reverb_type_detected} (${m.reverb_decay_est_s}s)</strong></div>
    <div class="metric-chip"><span>Echo Taps</span><strong>${m.echo_taps_detected.length ? m.echo_taps_detected[0].delay_ms + " ms" : "None"}</strong></div>
    <div class="metric-chip"><span>Stereo Width</span><strong>${m.stereo_width} (r=${m.stereo_correlation})</strong></div>
    <div class="metric-chip"><span>Loudness / Dyn</span><strong>${m.estimated_lufs} LUFS / ${m.dynamic_range_db} dB</strong></div>
  `;
  el("refAnalysisNote").textContent =
    `Estimated processing profile ready (vocal pitch ${m.median_pitch_hz} Hz is isolated & not cloned).`;
}

async function loadProfiles() {
  const res = await fetch("/api/profiles");
  const data = await res.json();
  state.savedProfiles = data.profiles || [];
  const sel = el("savedProfilesSelect");
  sel.innerHTML = `<option value="">-- Saved Reference Profiles (${state.savedProfiles.length}) --</option>`;
  state.savedProfiles.forEach((p) => {
    const opt = document.createElement("option");
    opt.value = p.id;
    opt.textContent = p.name;
    sel.appendChild(opt);
  });
}

el("savedProfilesSelect").onchange = () => {
  el("btnApplyProfile").disabled = !el("savedProfilesSelect").value;
};

el("btnSaveProfile").onclick = async () => {
  if (!state.refAnalysis) return;
  const name = prompt("Name this Reference Profile:", state.refFile?.filename?.replace(/\.[^.]+$/, "") || "My Reference");
  if (!name) return;
  const res = await fetch("/api/profiles", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      name,
      reference_id: state.refFile?.id,
      metrics: state.refAnalysis.metrics,
      profile: state.currentParams || state.refAnalysis.profile,
    }),
  });
  if (res.ok) {
    await loadProfiles();
    setStatus("Profile Saved");
  }
};

el("btnApplyProfile").onclick = () => {
  const pid = el("savedProfilesSelect").value;
  const prof = state.savedProfiles.find((p) => p.id === pid);
  if (!prof) return;
  state.refAnalysis = { metrics: prof.metrics, profile: prof.profile };
  state.selectedPresetId = "reference_match";
  state.currentParams = JSON.parse(JSON.stringify(prof.profile));
  if (prof.metrics && Object.keys(prof.metrics).length) renderAnalysisBox(state.refAnalysis);
  renderPresets();
  if (state.mode === "advanced") renderAdvancedMixer();
  setStatus(`Applied: ${prof.name}`);
};

// ============================================================
// Presets & CRUD
// ============================================================
async function loadPresets() {
  const res = await fetch("/api/presets");
  const data = await res.json();
  state.presets = data.presets || [];
  if (!state.currentParams) {
    const p = state.presets.find((x) => x.id === state.selectedPresetId) || state.presets[0];
    if (p) state.currentParams = JSON.parse(JSON.stringify(p.params));
  }
  renderPresets();
}

function renderPresets() {
  const grid = el("presetsGrid");
  grid.innerHTML = "";

  // Add Reference Match card if reference analyzed
  const items = [...state.presets];
  if (state.refAnalysis) {
    items.unshift({
      id: "reference_match",
      name: "Reference Match",
      category: "AI Matched",
      description: "Matched EQ, reverb, echo, width & mastering from your uploaded reference.",
      is_builtin: true,
    });
  }

  items.forEach((p) => {
    const card = document.createElement("button");
    card.className = `preset-card ${state.selectedPresetId === p.id ? "active" : ""}`;
    card.innerHTML = `
      <div class="p-title">${p.name}</div>
      <div class="p-cat">${p.category}</div>
      <div class="p-desc">${p.description}</div>
    `;
    card.onclick = () => {
      state.selectedPresetId = p.id;
      if (p.id === "reference_match" && state.refAnalysis) {
        state.currentParams = JSON.parse(JSON.stringify(state.refAnalysis.profile));
      } else {
        state.currentParams = JSON.parse(JSON.stringify(p.params));
      }
      renderPresets();
      if (state.mode === "advanced") renderAdvancedMixer();
    };
    grid.appendChild(card);
  });
}

el("btnSavePreset").onclick = async () => {
  const name = prompt("Save Custom Preset Name:");
  if (!name) return;
  const res = await fetch("/api/presets", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, params: state.currentParams }),
  });
  if (res.ok) {
    const created = await res.json();
    state.selectedPresetId = created.id;
    await loadPresets();
  }
};

el("btnDupPreset").onclick = async () => {
  if (state.selectedPresetId === "reference_match") return alert("Save Reference Match as a Custom Preset first.");
  const res = await fetch(`/api/presets/${state.selectedPresetId}/duplicate`, { method: "POST" });
  if (res.ok) {
    const dup = await res.json();
    state.selectedPresetId = dup.id;
    await loadPresets();
  }
};

el("btnRenamePreset").onclick = async () => {
  if (state.selectedPresetId === "reference_match") return;
  const name = prompt("New Preset Name:");
  if (!name) return;
  await fetch(`/api/presets/${state.selectedPresetId}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
  await loadPresets();
};

el("btnDelPreset").onclick = async () => {
  const res = await fetch(`/api/presets/${state.selectedPresetId}`, { method: "DELETE" });
  if (!res.ok) {
    const err = await res.json();
    return alert(err.detail);
  }
  state.selectedPresetId = "naats";
  await loadPresets();
};

el("btnResetPreset").onclick = async () => {
  const res = await fetch(`/api/presets/${state.selectedPresetId}/reset`, { method: "POST" });
  if (!res.ok) {
    const err = await res.json();
    return alert(err.detail);
  }
  const p = await res.json();
  state.currentParams = JSON.parse(JSON.stringify(p.params));
  await loadPresets();
  if (state.mode === "advanced") renderAdvancedMixer();
};

// ============================================================
// Audio Processing Job
// ============================================================
el("intensitySlider").oninput = (e) => {
  el("intensityVal").textContent = `${e.target.value}%`;
};

el("btnProcessAudio").onclick = async () => {
  if (!state.rawFile) return;
  el("btnProcessAudio").disabled = true;
  el("progressContainer").classList.remove("hidden");
  setStatus("Processing...");

  const payload = {
    raw_id: state.rawFile.id,
    preset_id: state.selectedPresetId,
    auto_mode: el("autoModeToggle").checked,
    intensity: Number(el("intensitySlider").value) / 100.0,
    custom_params: state.mode === "advanced" ? state.currentParams : null,
    reference_profile: state.selectedPresetId === "reference_match" && state.refAnalysis ? state.refAnalysis.profile : null,
  };

  try {
    const res = await fetch("/api/process", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const job = await res.json();
    if (!res.ok) throw new Error(job.detail || "Failed to start processing");
    pollJob(job.job_id);
  } catch (err) {
    alert(err.message);
    el("btnProcessAudio").disabled = false;
    setStatus("Error");
  }
};

async function pollJob(jobId) {
  const timer = setInterval(async () => {
    const res = await fetch(`/api/jobs/${jobId}`);
    const job = await res.json();
    el("progressBar").style.width = `${job.progress || 0}%`;
    el("progressPct").textContent = `${job.progress || 0}%`;
    el("progressStage").textContent = job.stage || "Processing...";

    if (job.status === "completed") {
      clearInterval(timer);
      state.currentJob = job;
      audioB.src = `/api/audio/processed/${job.job_id}?t=${Date.now()}`;
      el("btnModeB").disabled = false;
      el("btnExportAudio").disabled = false;
      el("exportReadyBadge").classList.remove("hidden");
      el("btnProcessAudio").disabled = false;
      drawWaveform(el("waveProcCanvas"), job.waveform, "#10b981", 0);
      switchAB("B");
      setStatus("Processed Ready");
    } else if (job.status === "failed") {
      clearInterval(timer);
      alert(`Processing Error: ${job.error}`);
      el("btnProcessAudio").disabled = false;
      setStatus("Failed");
    }
  }, 450);
}

// ============================================================
// Before & After Synchronized A/B Player
// ============================================================
function getActiveAudio() {
  return state.activeAB === "B" && state.currentJob ? audioB : audioA;
}

function switchAB(target) {
  if (target === "B" && !state.currentJob) return;
  const prev = getActiveAudio();
  const t = prev.currentTime || 0;
  const wasPlaying = !prev.paused;
  prev.pause();

  state.activeAB = target;
  el("btnModeA").classList.toggle("active", target === "A");
  el("btnModeB").classList.toggle("active", target === "B");

  const next = getActiveAudio();
  next.currentTime = t;
  next.volume = Number(el("volumeSlider").value) / 100.0;
  next.loop = el("loopToggle").checked;
  if (wasPlaying) next.play();
}

el("btnModeA").onclick = () => switchAB("A");
el("btnModeB").onclick = () => switchAB("B");

el("btnPlayPause").onclick = () => {
  const aud = getActiveAudio();
  if (aud.paused) {
    aud.volume = Number(el("volumeSlider").value) / 100.0;
    aud.loop = el("loopToggle").checked;
    aud.play();
    el("btnPlayPause").textContent = "⏸ Pause";
  } else {
    aud.pause();
    el("btnPlayPause").textContent = "▶ Play";
  }
};

el("volumeSlider").oninput = (e) => {
  const v = Number(e.target.value) / 100.0;
  audioA.volume = v;
  audioB.volume = v;
};

el("loopToggle").onchange = (e) => {
  audioA.loop = e.target.checked;
  audioB.loop = e.target.checked;
};

el("seekBar").oninput = (e) => {
  const aud = getActiveAudio();
  if (state.duration > 0) {
    aud.currentTime = (Number(e.target.value) / 1000.0) * state.duration;
  }
};

function updatePlayerLoop() {
  const aud = getActiveAudio();
  if (state.duration > 0 && !aud.paused) {
    const pct = aud.currentTime / state.duration;
    el("seekBar").value = Math.round(pct * 1000);
    el("timeReadout").textContent = `${fmtTime(aud.currentTime)} / ${fmtTime(state.duration)}`;
    if (state.rawFile) drawWaveform(el("waveOrigCanvas"), state.rawFile.waveform, "#f59e0b", pct);
    if (state.currentJob) drawWaveform(el("waveProcCanvas"), state.currentJob.waveform, "#10b981", pct);
  }
  if (aud.ended && !aud.loop) {
    el("btnPlayPause").textContent = "▶ Play";
  }
  requestAnimationFrame(updatePlayerLoop);
}
requestAnimationFrame(updatePlayerLoop);

function drawWaveform(canvas, peaks, color, playheadPct) {
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);
  if (!peaks || !peaks.length) return;

  const barW = w / peaks.length;
  const mid = h / 2;
  peaks.forEach((p, i) => {
    const x = i * barW;
    const bh = Math.max(2, p * (h - 10));
    ctx.fillStyle = i / peaks.length <= playheadPct ? color : "rgba(255,255,255,0.22)";
    ctx.fillRect(x, mid - bh / 2, Math.max(1.5, barW - 1), bh);
  });
}

// ============================================================
// Export & Download
// ============================================================
el("btnExportAudio").onclick = () => {
  if (!state.currentJob) return;
  const fmt = el("expFormat").value;
  const bit = el("expBitDepth").value;
  const sr = el("expSampleRate").value;
  const ch = el("expChannels").value;
  window.location.href = `/api/export/${state.currentJob.job_id}?fmt=${fmt}&bit_depth=${bit}&sample_rate=${sr}&channels=${ch}`;
};

// ============================================================
// Advanced Mixer Renderer
// ============================================================
function renderAdvancedMixer() {
  const p = state.currentParams;
  if (!p) return;
  const grid = el("mixerGrid");
  grid.innerHTML = "";

  const modules = [
    { key: "noise_reduction", title: "Noise Reduction", controls: [
      { field: "amount", label: "Suppression", min: 0, max: 1, step: 0.05 },
      { field: "highpass_hz", label: "High-Pass Hz", min: 40, max: 160, step: 5 },
    ]},
    { key: "voice_enhancement", title: "Voice Enhancement", controls: [
      { field: "clarity", label: "Clarity", min: 0, max: 1, step: 0.05 },
      { field: "warmth", label: "Warmth", min: 0, max: 1, step: 0.05 },
      { field: "mud_cut", label: "Mud Cut", min: 0, max: 1, step: 0.05 },
    ]},
    { key: "eq", title: "Equalizer (EQ)", controls: [
      { field: "bass_db", label: "Bass (dB)", min: -6, max: 6, step: 0.5 },
      { field: "mid_db", label: "Midrange (dB)", min: -6, max: 6, step: 0.5 },
      { field: "presence_db", label: "Presence (dB)", min: -6, max: 6, step: 0.5 },
      { field: "treble_db", label: "Treble (dB)", min: -6, max: 6, step: 0.5 },
    ]},
    { key: "compressor", title: "Compressor", controls: [
      { field: "threshold_db", label: "Threshold (dB)", min: -36, max: -6, step: 1 },
      { field: "ratio", label: "Ratio (:1)", min: 1.2, max: 8, step: 0.2 },
      { field: "makeup_db", label: "Makeup (dB)", min: 0, max: 10, step: 0.5 },
    ]},
    { key: "deesser", title: "De-Esser", controls: [
      { field: "amount", label: "Amount", min: 0, max: 1, step: 0.05 },
      { field: "frequency_hz", label: "Freq (Hz)", min: 4500, max: 9000, step: 100 },
    ]},
    { key: "saturation", title: "Warm Saturation", controls: [
      { field: "drive", label: "Tube Drive", min: 0, max: 0.8, step: 0.05 },
    ]},
    { key: "echo", title: "Echo", controls: [
      { field: "delay_ms", label: "Echo Time (ms)", min: 60, max: 600, step: 10 },
      { field: "feedback", label: "Feedback", min: 0, max: 0.65, step: 0.05 },
      { field: "mix", label: "Mix", min: 0, max: 0.7, step: 0.05 },
    ]},
    { key: "delay", title: "Delay", controls: [
      { field: "delay_ms", label: "Delay Time (ms)", min: 60, max: 800, step: 10 },
      { field: "feedback", label: "Feedback", min: 0, max: 0.65, step: 0.05 },
      { field: "mix", label: "Mix", min: 0, max: 0.7, step: 0.05 },
    ]},
    { key: "reverb", title: "Reverb", controls: [
      { field: "decay_s", label: "Decay (s)", min: 0.3, max: 4.5, step: 0.1 },
      { field: "room_size", label: "Room Size", min: 0.1, max: 1.0, step: 0.05 },
      { field: "damping", label: "Damping", min: 0.1, max: 0.9, step: 0.05 },
      { field: "mix", label: "Mix", min: 0, max: 0.7, step: 0.05 },
    ]},
    { key: "autotune", title: "Auto-Tune (Pitch)", controls: [
      { field: "speed", label: "Correction Speed", min: 0.05, max: 1.0, step: 0.05 },
      { field: "humanize", label: "Humanize", min: 0, max: 1, step: 0.05 },
    ]},
    { key: "mastering", title: "Mastering & Output", noBypass: true, controls: [
      { field: "stereo_width", label: "Stereo Width", min: 0.5, max: 1.8, step: 0.05 },
      { field: "target_lufs", label: "Target LUFS", min: -22, max: -10, step: 0.5 },
      { field: "master_volume_db", label: "Master Vol (dB)", min: -12, max: 6, step: 0.5 },
    ]},
  ];

  modules.forEach((mod) => {
    const sec = p[mod.key] || {};
    const card = document.createElement("div");
    card.className = "mixer-module";

    const hdr = document.createElement("div");
    hdr.className = "mixer-module-hdr";
    hdr.innerHTML = `<h3>${mod.title}</h3>`;

    if (!mod.noBypass) {
      const lbl = document.createElement("label");
      lbl.style.fontSize = "11px";
      lbl.innerHTML = `<input type="checkbox" ${sec.enabled ? "checked" : ""} /> Active`;
      lbl.querySelector("input").onchange = (e) => { sec.enabled = e.target.checked; };
      hdr.appendChild(lbl);
    }
    card.appendChild(hdr);

    // Optional select dropdowns for Reverb Type / Echo Type / Auto-Tune Scale
    if (mod.key === "reverb") {
      card.appendChild(makeSelectRow(sec, "type", "Type", ["small_room","large_room","hall","cathedral","plate","vocal_studio","ambient","custom"]));
    } else if (mod.key === "echo") {
      card.appendChild(makeSelectRow(sec, "type", "Type", ["slapback","short","long","rhythmic","stereo","custom"]));
    } else if (mod.key === "autotune") {
      card.appendChild(makeSelectRow(sec, "mode", "Mode", ["natural","moderate","strong"]));
      card.appendChild(makeSelectRow(sec, "key", "Key", ["C","C#","D","D#","E","F","F#","G","G#","A","A#","B"]));
      card.appendChild(makeSelectRow(sec, "scale", "Scale", ["chromatic","major","minor","harmonic_minor","dorian","hijaz"]));
    }

    mod.controls.forEach((c) => {
      const row = document.createElement("div");
      row.className = "ctrl-row";
      const val = sec[c.field] ?? 0;
      row.innerHTML = `
        <div class="ctrl-top"><span>${c.label}</span><strong>${val}</strong></div>
        <input type="range" min="${c.min}" max="${c.max}" step="${c.step}" value="${val}" />
      `;
      const inp = row.querySelector("input");
      const strong = row.querySelector("strong");
      inp.oninput = (e) => {
        const v = Number(e.target.value);
        sec[c.field] = v;
        strong.textContent = v;
      };
      card.appendChild(row);
    });

    grid.appendChild(card);
  });
}

function makeSelectRow(sec, field, label, options) {
  const row = document.createElement("div");
  row.className = "ctrl-row";
  const sel = document.createElement("select");
  sel.className = "select-input";
  options.forEach((o) => {
    const opt = document.createElement("option");
    opt.value = o;
    opt.textContent = o;
    if (sec[field] === o) opt.selected = true;
    sel.appendChild(opt);
  });
  sel.onchange = (e) => { sec[field] = e.target.value; };
  row.innerHTML = `<div class="ctrl-top"><span>${label}</span></div>`;
  row.appendChild(sel);
  return row;
}

el("btnResetAllMixer").onclick = () => {
  const p = state.presets.find((x) => x.id === state.selectedPresetId);
  if (p) {
    state.currentParams = JSON.parse(JSON.stringify(p.params));
    renderAdvancedMixer();
  }
};

// Init
loadPresets();
loadProfiles();

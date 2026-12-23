const state = {
  session: null,
  showSpectrogram: true,
  showTracks: true,
  showNotes: true,
  showTails: true,
  showPitchClass: false,
  showStaffLines: false,
  view: "frequency",
  brightness: 0.7,
  spectrogramView: null,
};

const analysisIds = ["fa", "death_db", "max_partials", "min_length"];
const liveIds = ["amp_threshold_db", "density", "brightness"];
const PIANO_MIDI_MIN = 18;
const PIANO_MIDI_MAX = 110;
const GGFF_STAFF_MIDI = [
  101, 98, 95, 91, 88,
  77, 74, 71, 67, 64,
  57, 53, 50, 47, 43,
  33, 29, 26, 23, 19,
];

window.addEventListener("DOMContentLoaded", async () => {
  bindControls();
  window.addEventListener("resize", draw);
  window.addEventListener("keydown", onKeyDown);
  await loadSession();
});

async function loadSession() {
  const response = await fetch("/api/session");
  state.session = await response.json();
  await loadSpectrogram();
  loadAudio();
  syncControls(state.session.params);
  document.getElementById("source").textContent = state.session.source;
  draw();
}

function loadAudio() {
  const player = document.getElementById("player");
  player.src = state.session.audio.url;
  player.load();
}

function onKeyDown(event) {
  if (event.code !== "Space" || event.repeat) {
    return;
  }
  event.preventDefault();
  togglePlayback();
}

function togglePlayback() {
  const player = document.getElementById("player");
  if (player.paused || player.ended) {
    if (player.ended) {
      player.currentTime = 0;
    }
    player.play();
    return;
  }
  player.pause();
}

async function loadSpectrogram() {
  const image = new Image();
  image.src = `${state.session.spectrogram.url}?t=${Date.now()}`;
  await image.decode();
  state.spectrogram = image;
  state.spectrogramView = null;
}

function bindControls() {
  for (const id of analysisIds) {
    const input = document.getElementById(id);
    input.addEventListener("input", () => updateReadout(id));
    input.addEventListener("change", analyze);
  }
  for (const id of liveIds) {
    const input = document.getElementById(id);
    input.addEventListener("input", () => {
      updateReadout(id);
      if (id === "brightness") {
        state.brightness = Number(input.value);
      }
      draw();
    });
  }
  bindToggle("show_spectrogram", "showSpectrogram");
  bindToggle("show_tracks", "showTracks");
  bindToggle("show_notes", "showNotes");
  bindToggle("show_tails", "showTails");
  bindToggle("show_pitch_class", "showPitchClass");
  bindToggle("show_staff_lines", "showStaffLines");
  document.getElementById("view").addEventListener("change", (event) => {
    state.view = event.target.value;
    state.spectrogramView = null;
    draw();
  });
  document.getElementById("export").addEventListener("click", exportOmi);
}

async function exportOmi() {
  if (!state.session) {
    return;
  }
  try {
    const response = await fetch("/api/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        amp_threshold_db: Number(document.getElementById("amp_threshold_db").value),
        density: Number(document.getElementById("density").value),
      }),
    });
    if (!response.ok) {
      const payload = await response.json();
      throw new Error(payload.error || "export failed");
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    const stem = state.session.source.replace(/\.[^.]+$/, "");
    link.href = url;
    link.download = `${stem}.omi`;
    link.click();
    URL.revokeObjectURL(url);
  } catch (error) {
    document.getElementById("status").textContent = String(error);
  }
}

function bindToggle(id, key) {
  document.getElementById(id).addEventListener("change", (event) => {
    state[key] = event.target.checked;
    draw();
  });
}

function syncControls(params) {
  setValue("fa", params.fa);
  setValue("death_db", params.death_db);
  setValue("max_partials", params.max_partials);
  setValue("min_length", params.min_length);
  setValue("amp_threshold_db", params.amp_threshold_db ?? -20);
  setValue("density", params.density ?? 0);
}

function setValue(id, value) {
  document.getElementById(id).value = value;
  updateReadout(id);
}

function updateReadout(id) {
  document.querySelector(`[data-for="${id}"]`).textContent = document.getElementById(id).value;
}

async function analyze() {
  const busy = document.getElementById("busy");
  busy.hidden = false;
  try {
    const response = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        fa: Number(document.getElementById("fa").value),
        death_db: Number(document.getElementById("death_db").value),
        max_partials: Number(document.getElementById("max_partials").value),
        min_length: Number(document.getElementById("min_length").value),
      }),
    });
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.error || "analysis failed");
    }
    state.session = payload;
    await loadSpectrogram();
    loadAudio();
    draw();
  } catch (error) {
    document.getElementById("status").textContent = String(error);
  } finally {
    busy.hidden = true;
  }
}

function draw() {
  if (!state.session) {
    return;
  }
  drawWaveform();
  drawOverlay();
  const notes = visibleNotes();
  document.getElementById("status").textContent =
    `${state.session.tracks.length} tracks, ${notes.length} notes`;
}

function drawWaveform() {
  const canvas = document.getElementById("waveform");
  const ctx = fitCanvas(canvas);
  const { min, max } = state.session.waveform;
  const mid = canvas.height / 2;
  ctx.fillStyle = "#f4f4f4";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.strokeStyle = "#222";
  ctx.beginPath();
  for (let i = 0; i < min.length; i += 1) {
    const x = (i / Math.max(min.length - 1, 1)) * canvas.width;
    ctx.moveTo(x, mid - max[i] * (mid - 2));
    ctx.lineTo(x, mid - min[i] * (mid - 2));
  }
  ctx.stroke();
}

function drawOverlay() {
  const canvas = document.getElementById("overlay");
  const ctx = fitCanvas(canvas);
  ctx.fillStyle = "#000";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  if (state.showSpectrogram) {
    drawSpectrogram(ctx, canvas);
  }
  if (state.showStaffLines) {
    drawStaffLines(ctx, canvas);
  }
  if (state.showTracks) {
    drawTracks(ctx, canvas);
  }
  if (state.showNotes) {
    drawNotes(ctx, canvas);
  }
}

function drawSpectrogram(ctx, canvas) {
  if (!state.spectrogram) {
    return;
  }
  ctx.save();
  ctx.filter = `brightness(${state.brightness})`;
  if (state.view === "frequency") {
    ctx.drawImage(state.spectrogram, 0, 0, canvas.width, canvas.height);
  } else {
    ctx.drawImage(spectrogramView(canvas), 0, 0);
  }
  ctx.restore();
}

function drawStaffLines(ctx, canvas) {
  ctx.strokeStyle = "#0d5c0d";
  ctx.lineWidth = 1 * (window.devicePixelRatio || 1);
  for (const midi of GGFF_STAFF_MIDI) {
    const y = freqToY(midiToFrequency(midi), canvas.height);
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(canvas.width, y);
    ctx.stroke();
  }
}

function drawTracks(ctx, canvas) {
  ctx.strokeStyle = "#ffffff";
  ctx.lineWidth = 1 * (window.devicePixelRatio || 1);
  for (const track of state.session.tracks) {
    if (!track.points.length) {
      continue;
    }
    ctx.beginPath();
    track.points.forEach((point, index) => {
      const x = timeToX(point[0], canvas.width);
      const y = freqToY(point[1], canvas.height);
      if (index === 0) {
        ctx.moveTo(x, y);
      } else {
        ctx.lineTo(x, y);
      }
    });
    ctx.stroke();
  }
}

function drawNotes(ctx, canvas) {
  const notes = visibleNotes();
  ctx.fillStyle = "#4ea3ff";
  ctx.strokeStyle = "#4ea3ff";
  ctx.lineWidth = 1 * (window.devicePixelRatio || 1);
  ctx.font = `${9 * (window.devicePixelRatio || 1)}px Helvetica, Arial, sans-serif`;
  ctx.textAlign = "right";
  ctx.textBaseline = "middle";
  const radius = 5 * (window.devicePixelRatio || 1);
  for (const note of notes) {
    const x = timeToX(note.onset, canvas.width);
    const y = freqToY(note.frequency, canvas.height);
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.fill();
    if (state.showTails) {
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.lineTo(timeToX(note.onset + note.duration, canvas.width), y);
      ctx.stroke();
    }
    if (state.showPitchClass) {
      ctx.fillText(note.pitch_class, x - radius - 3 * (window.devicePixelRatio || 1), y);
    }
  }
}

function visibleNotes() {
  const amp = Number(document.getElementById("amp_threshold_db").value);
  const density = Number(document.getElementById("density").value);
  let notes = state.session.candidates.filter((note) => note.amp_db >= amp);
  if (density > 0) {
    const target = Math.round(density * state.session.duration);
    notes = [...notes].sort((a, b) => b.amplitude - a.amplitude).slice(0, Math.max(target, 0));
  }
  return notes;
}

function spectrogramView(canvas) {
  const key = `${canvas.width}x${canvas.height}:${state.view}`;
  if (state.spectrogramView && state.spectrogramView.key === key) {
    return state.spectrogramView.canvas;
  }
  const view = remapSpectrogram(state.spectrogram, canvas.width, canvas.height);
  state.spectrogramView = { key, canvas: view };
  return view;
}

function remapSpectrogram(image, width, height) {
  const source = document.createElement("canvas");
  source.width = image.width;
  source.height = image.height;
  const sourceCtx = source.getContext("2d");
  sourceCtx.drawImage(image, 0, 0);
  const sourceData = sourceCtx.getImageData(0, 0, source.width, source.height);
  const view = document.createElement("canvas");
  view.width = width;
  view.height = height;
  const viewCtx = view.getContext("2d");
  const viewData = viewCtx.createImageData(width, height);
  const maxHz = state.session.max_hz;
  for (let y = 0; y < height; y += 1) {
    const frequency = yToFrequency(y, height);
    const sourceY = (1 - Math.max(0, Math.min(frequency, maxHz)) / maxHz) * (source.height - 1);
    const y0 = Math.floor(sourceY);
    const y1 = Math.min(y0 + 1, source.height - 1);
    const frac = sourceY - y0;
    for (let x = 0; x < width; x += 1) {
      const sourceX = Math.min(source.width - 1, Math.round((x / Math.max(width - 1, 1)) * (source.width - 1)));
      const i0 = (y0 * source.width + sourceX) * 4;
      const i1 = (y1 * source.width + sourceX) * 4;
      const dest = (y * width + x) * 4;
      for (let channel = 0; channel < 3; channel += 1) {
        viewData.data[dest + channel] = Math.round(
          sourceData.data[i0 + channel] * (1 - frac) + sourceData.data[i1 + channel] * frac,
        );
      }
      viewData.data[dest + 3] = 255;
    }
  }
  viewCtx.putImageData(viewData, 0, 0);
  return view;
}

function timeToX(time, width) {
  return (time / Math.max(state.session.duration, 1e-6)) * width;
}

function freqToY(frequency, height) {
  const t = frequencyToUnit(frequency);
  return height - t * height;
}

function yToFrequency(y, height) {
  const t = 1 - y / Math.max(height - 1, 1);
  return unitToFrequency(t);
}

function frequencyToUnit(frequency) {
  if (state.view === "pitch") {
    const midi = frequencyToMidi(frequency);
    return clamp((midi - PIANO_MIDI_MIN) / (PIANO_MIDI_MAX - PIANO_MIDI_MIN), 0, 1);
  }
  const clipped = Math.max(0, Math.min(frequency, state.session.max_hz));
  return clipped / state.session.max_hz;
}

function unitToFrequency(t) {
  const unit = clamp(t, 0, 1);
  if (state.view === "pitch") {
    return midiToFrequency(PIANO_MIDI_MIN + unit * (PIANO_MIDI_MAX - PIANO_MIDI_MIN));
  }
  return unit * state.session.max_hz;
}

function frequencyToMidi(frequency) {
  if (frequency <= 0) {
    return PIANO_MIDI_MIN;
  }
  return 69 + 12 * Math.log2(frequency / 440);
}

function midiToFrequency(midi) {
  return 440 * 2 ** ((midi - 69) / 12);
}

function clamp(value, min, max) {
  return Math.max(min, Math.min(value, max));
}

function fitCanvas(canvas) {
  const ratio = window.devicePixelRatio || 1;
  const width = Math.max(1, Math.round(canvas.clientWidth * ratio));
  const height = Math.max(1, Math.round(canvas.clientHeight * ratio));
  if (canvas.width !== width || canvas.height !== height) {
    canvas.width = width;
    canvas.height = height;
    state.spectrogramView = null;
  }
  return canvas.getContext("2d");
}

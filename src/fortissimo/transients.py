"""Group-delay analysis and SuperVP-style transient detection."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from fortissimo.audio import Audio
from fortissimo.peaks import magnitude_peaks
from fortissimo.stft import DEFAULT_FFT_SIZE, hann_window, n_stft_frames

DEFAULT_KEEP_RATIO = 0.5
DEFAULT_MIN_OFFSET = 0.02
DETECTION_K = 1.2
DEFAULT_HOP_DIVISOR = 8
COG_FRACTION = 0.044
CONFIDENCE_G = 2.5
BAND_IMPACT = 0.10
CURRENT_FRAMES = 2
PEAK_THRESHOLD = 0.01
MAIN_LOBE_BINS = 4.0


@dataclass(frozen=True)
class GroupDelayAnalysis:
    magnitude: np.ndarray
    phase: np.ndarray
    group_delay: np.ndarray
    times: np.ndarray
    sample_rate: int
    fft_size: int
    hop: int
    window_size: int
    n_samples: int

    @property
    def n_frames(self) -> int:
        return int(self.magnitude.shape[0])

    @property
    def n_bins(self) -> int:
        return int(self.magnitude.shape[1])


def analyze_group_delay(
    audio: Audio,
    fft_size: int = DEFAULT_FFT_SIZE,
    hop: int | None = None,
) -> GroupDelayAnalysis:
    if fft_size <= 0:
        raise ValueError("fft_size must be positive")
    if fft_size % 2 != 0:
        raise ValueError("fft_size must be even")
    if hop is None:
        hop = max(1, fft_size // DEFAULT_HOP_DIVISOR)
    if hop <= 0:
        raise ValueError("hop must be positive")

    samples = np.asarray(audio.samples, dtype=np.float64)
    window = hann_window(fft_size)
    pad = fft_size // 2
    padded = np.pad(samples, (pad, pad))
    frames = n_stft_frames(samples.shape[0], hop)
    n_bins = fft_size // 2 + 1
    ramp = np.arange(fft_size, dtype=np.float64) - (fft_size / 2.0)

    magnitude = np.zeros((frames, n_bins), dtype=np.float64)
    phase = np.zeros((frames, n_bins), dtype=np.float64)
    group_delay = np.zeros((frames, n_bins), dtype=np.float64)
    times = np.zeros(frames, dtype=np.float64)

    for index in range(frames):
        start = index * hop
        frame = padded[start : start + fft_size] * window
        spectrum = np.fft.rfft(frame)
        timed = np.fft.rfft(frame * ramp)
        power = np.maximum(np.abs(spectrum) ** 2, 1e-20)
        magnitude[index] = np.abs(spectrum)
        phase[index] = np.angle(spectrum)
        group_delay[index] = np.real(timed * np.conjugate(spectrum)) / power
        times[index] = (index * hop) / audio.sample_rate

    return GroupDelayAnalysis(
        magnitude=magnitude,
        phase=phase,
        group_delay=group_delay,
        times=times,
        sample_rate=audio.sample_rate,
        fft_size=fft_size,
        hop=hop,
        window_size=fft_size,
        n_samples=int(samples.shape[0]),
    )


def detect_transients(
    analysis: GroupDelayAnalysis,
    min_offset: float = DEFAULT_MIN_OFFSET,
) -> np.ndarray:
    if min_offset < 0.0:
        raise ValueError("min-offset must be zero or positive")
    if analysis.n_frames == 0:
        return np.zeros((0, 2), dtype=np.float64)

    cog_end, cog_start = detection_thresholds(analysis.window_size)
    peaks = frame_peak_cogs(analysis)
    events = collect_events(analysis, peaks, cog_end, cog_start)
    return events_to_pairs(thin_events(events, min_offset))


def detect_transients_from_audio(
    audio: Audio,
    min_offset: float = DEFAULT_MIN_OFFSET,
    fft_size: int = DEFAULT_FFT_SIZE,
    hop: int | None = None,
) -> np.ndarray:
    analysis = analyze_group_delay(audio, fft_size=fft_size, hop=hop)
    return detect_transients(analysis, min_offset=min_offset)


def select_transients(
    pairs: np.ndarray | list[tuple[float, float]] | list[list[float]],
    keep_ratio: float = DEFAULT_KEEP_RATIO,
) -> np.ndarray:
    if not 0.0 <= keep_ratio <= 1.0:
        raise ValueError("keep-ratio must be between 0 and 1")
    markers = np.asarray(pairs, dtype=np.float64)
    if markers.size == 0:
        return np.zeros((0, 2), dtype=np.float64)
    if markers.ndim != 2 or markers.shape[1] != 2:
        raise ValueError("transients must be a list of (time strength) pairs")
    if keep_ratio == 0.0:
        return np.zeros((0, 2), dtype=np.float64)
    keep_count = markers.shape[0] if keep_ratio == 1.0 else int(round(keep_ratio * markers.shape[0]))
    order = np.argsort(-markers[:, 1], kind="stable")
    kept = markers[order[:keep_count]]
    return kept[np.argsort(kept[:, 0], kind="stable")]


def save_group_delay(path: str | Path, analysis: GroupDelayAnalysis) -> None:
    np.savez(
        Path(path),
        magnitude=analysis.magnitude,
        phase=analysis.phase,
        group_delay=analysis.group_delay,
        times=analysis.times,
        sample_rate=analysis.sample_rate,
        fft_size=analysis.fft_size,
        hop=analysis.hop,
        window_size=analysis.window_size,
        n_samples=analysis.n_samples,
    )


def load_group_delay(path: str | Path) -> GroupDelayAnalysis:
    analysis_path = Path(path)
    if not analysis_path.is_file():
        raise FileNotFoundError(f"file not found: {analysis_path}")
    with np.load(analysis_path) as data:
        if "group_delay" not in data.files:
            raise ValueError(f"group-delay file is missing group_delay: {analysis_path}")
        return GroupDelayAnalysis(
            magnitude=data["magnitude"],
            phase=data["phase"],
            group_delay=data["group_delay"],
            times=data["times"],
            sample_rate=int(data["sample_rate"]),
            fft_size=int(data["fft_size"]),
            hop=int(data["hop"]),
            window_size=int(data["window_size"]),
            n_samples=int(data["n_samples"]),
        )


def save_transients(path: str | Path, pairs: np.ndarray) -> None:
    lines = ["# time strength"]
    for time, strength in np.asarray(pairs, dtype=np.float64).reshape(-1, 2):
        lines.append(f"{float(time):.6f} {float(strength):.6f}")
    Path(path).write_text("\n".join(lines) + "\n")


def load_transients(path: str | Path) -> np.ndarray:
    marker_path = Path(path)
    if not marker_path.is_file():
        raise FileNotFoundError(f"file not found: {marker_path}")
    pairs: list[tuple[float, float]] = []
    for raw_line in marker_path.read_text().splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) < 2:
            raise ValueError(f"transient line needs time and strength: {line}")
        pairs.append((float(parts[0]), float(parts[1])))
    if not pairs:
        return np.zeros((0, 2), dtype=np.float64)
    return np.asarray(pairs, dtype=np.float64)


def is_group_delay_file(path: str | Path) -> bool:
    candidate = Path(path)
    if candidate.suffix.lower() != ".npz" or not candidate.is_file():
        return False
    try:
        with np.load(candidate) as data:
            return "group_delay" in data.files
    except (OSError, ValueError):
        return False


@dataclass(frozen=True)
class PeakCog:
    bin_index: int
    amplitude: float
    cog: float


@dataclass(frozen=True)
class TransientEvent:
    time: float
    nev: float


def detection_thresholds(window_size: int) -> tuple[float, float]:
    cog_end = COG_FRACTION * window_size
    return cog_end, DETECTION_K * cog_end


def events_to_pairs(events: list[TransientEvent]) -> np.ndarray:
    if not events:
        return np.zeros((0, 2), dtype=np.float64)
    return np.asarray([(event.time, event.nev) for event in events], dtype=np.float64)


def frame_peak_cogs(analysis: GroupDelayAnalysis) -> list[list[PeakCog]]:
    frames: list[list[PeakCog]] = []
    file_peak = float(np.max(analysis.magnitude)) if analysis.magnitude.size else 0.0
    for index in range(analysis.n_frames):
        magnitude = analysis.magnitude[index]
        delay = analysis.group_delay[index]
        frame_max = float(np.max(magnitude)) if magnitude.size else 0.0
        if frame_max < file_peak * PEAK_THRESHOLD:
            frames.append([])
            continue
        peak_floor = frame_max * PEAK_THRESHOLD
        peaks = magnitude_peaks(
            magnitude,
            analysis.sample_rate,
            analysis.fft_size,
            peak_floor,
        )
        frame_peaks: list[PeakCog] = []
        for frequency, amplitude in peaks:
            bin_index = int(round(frequency * analysis.fft_size / analysis.sample_rate))
            bin_index = min(max(bin_index, 1), magnitude.size - 2)
            frame_peaks.append(
                PeakCog(
                    bin_index=bin_index,
                    amplitude=amplitude,
                    cog=peak_center_of_gravity(magnitude, delay, bin_index),
                )
            )
        frames.append(frame_peaks)
    return frames


def peak_center_of_gravity(magnitude: np.ndarray, delay: np.ndarray, peak_bin: int) -> float:
    left = peak_bin
    while left > 0 and magnitude[left - 1] <= magnitude[left]:
        left -= 1
    right = peak_bin
    last = magnitude.size - 1
    while right < last and magnitude[right + 1] <= magnitude[right]:
        right += 1
    weights = magnitude[left : right + 1] ** 2
    total = float(np.sum(weights))
    if total <= 0.0:
        return 0.0
    return float(np.sum(delay[left : right + 1] * weights) / total)


def collect_events(
    analysis: GroupDelayAnalysis,
    peaks: list[list[PeakCog]],
    cog_end: float,
    cog_start: float,
) -> list[TransientEvent]:
    history = max(1, analysis.window_size // analysis.hop)
    bands = frequency_bands(analysis.n_bins, analysis.fft_size, analysis.window_size)
    events: list[TransientEvent] = []
    index = 0
    while index < analysis.n_frames:
        if band_detects_transient(peaks, bands, index, history, cog_start):
            event, end_index = grow_event(analysis, peaks, index, cog_end)
            events.append(event)
            index = max(index + 1, end_index)
            continue
        index += 1
    return events


def frequency_bands(n_bins: int, fft_size: int, window_size: int) -> list[tuple[int, int]]:
    main_lobe = max(2, int(round(MAIN_LOBE_BINS * fft_size / window_size)))
    width = max(main_lobe, int(round(main_lobe / BAND_IMPACT)))
    step = max(1, width // 2)
    bands: list[tuple[int, int]] = []
    start = 1
    while start < n_bins - 1:
        stop = min(n_bins - 1, start + width)
        bands.append((start, stop))
        if stop >= n_bins - 1:
            break
        start += step
    return bands or [(1, max(2, n_bins - 1))]


def band_detects_transient(
    peaks: list[list[PeakCog]],
    bands: list[tuple[int, int]],
    index: int,
    history: int,
    cog_start: float,
) -> bool:
    current_stop = min(len(peaks), index + CURRENT_FRAMES)
    current_count = current_stop - index
    history_start = max(0, index - history)
    for start, stop in bands:
        n_peaks = max(1, (stop - start) // max(1, int(MAIN_LOBE_BINS)))
        current_hits = count_transient_peaks(peaks, index, current_stop, start, stop, cog_start)
        history_hits = count_transient_peaks(
            peaks, history_start, index, start, stop, cog_start
        )
        current_events = n_peaks * current_count
        history_events = n_peaks * max(1, index - history_start)
        current_p = binomial_probability(current_hits, current_events, history=False)
        history_p = binomial_probability(history_hits, history_events, history=True)
        if current_p > history_p:
            return True
        if current_hits > 0 and history_hits == 0:
            return True
    return False


def count_transient_peaks(
    peaks: list[list[PeakCog]],
    start: int,
    stop: int,
    band_start: int,
    band_stop: int,
    cog_start: float,
) -> int:
    hits = 0
    for frame in peaks[start:stop]:
        for peak in frame:
            if band_start <= peak.bin_index < band_stop and peak.cog > cog_start:
                hits += 1
    return hits


def binomial_probability(hits: int, events: int, history: bool) -> float:
    if events <= 0:
        return 0.0
    hits = min(max(hits, 0), events)
    inner = events * (CONFIDENCE_G ** 2 * events + 4.0 * hits * events - 4.0 * hits * hits)
    root = CONFIDENCE_G * float(np.sqrt(max(inner, 0.0)))
    numerator = CONFIDENCE_G ** 2 * events + 2.0 * hits * events
    if history:
        numerator += root
    else:
        numerator -= root
    return numerator / (2.0 * events * (CONFIDENCE_G ** 2 + events))


def grow_event(
    analysis: GroupDelayAnalysis,
    peaks: list[list[PeakCog]],
    start_index: int,
    cog_end: float,
) -> tuple[TransientEvent, int]:
    collected_energy = 0.0
    best_nev = 0.0
    cog_sum = 0.0
    cog_weight = 0.0
    end_index = start_index
    for index in range(start_index, analysis.n_frames):
        frame_peaks = [peak for peak in peaks[index] if peak.cog > cog_end]
        for peak in frame_peaks:
            cog_sum += peak.cog * peak.amplitude ** 2
            cog_weight += peak.amplitude ** 2
        current_energy = late_bin_energy(analysis.magnitude[index], analysis.group_delay[index], cog_end)
        collected_energy = max(collected_energy, current_energy)
        total_energy = float(np.sum(analysis.magnitude[index] ** 2))
        if total_energy > 0.0:
            best_nev = max(best_nev, current_energy / total_energy)
        end_index = index + 1
        if collected_energy > 0.0 and current_energy < 0.5 * collected_energy and index > start_index:
            break
    mean_cog = cog_sum / cog_weight if cog_weight > 0.0 else 0.0
    time = float(analysis.times[start_index] + mean_cog / analysis.sample_rate)
    duration = analysis.n_samples / analysis.sample_rate
    time = min(max(time, 0.0), duration)
    return TransientEvent(time=time, nev=best_nev), end_index


def late_bin_energy(magnitude: np.ndarray, delay: np.ndarray, cog_end: float) -> float:
    if magnitude.size == 0:
        return 0.0
    floor = float(np.max(magnitude)) * PEAK_THRESHOLD
    mask = (delay > cog_end) & (magnitude >= floor)
    return float(np.sum(magnitude[mask] ** 2))


def thin_events(events: list[TransientEvent], min_offset: float) -> list[TransientEvent]:
    kept: list[TransientEvent] = []
    for event in events:
        if kept and event.time - kept[-1].time < min_offset:
            if event.nev > kept[-1].nev:
                kept[-1] = event
            continue
        kept.append(event)
    return kept

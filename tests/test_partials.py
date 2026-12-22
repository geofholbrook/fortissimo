import numpy as np

from fortissimo.additive import synthesize_tracks
from fortissimo.audio import Audio
from fortissimo.f0 import average_f0, estimate_f0
from fortissimo.peaks import (
    DEFAULT_DEATH_DB,
    DEATH_MARGIN_DB,
    amp_birth_threshold_db,
    death_db_from_amp_threshold,
    find_peaks,
)
from fortissimo.stft import analysis_sizes, analyze, sine_magnitude_reference
from fortissimo.tracks import (
    keep_harmonics,
    stretch_tracks,
    track_harmonics,
    track_peaks,
    transpose_tracks,
)

SAMPLE_RATE = 44100
DURATION = 1.0


def test_two_sine_peaks_are_within_2hz() -> None:
    frames = find_peaks(analyze(two_sine_audio(440.0, 1320.0)))
    interior = frames[len(frames) // 2]
    frequencies = [peak.frequency for peak in interior]
    assert nearest_distance(frequencies, 440.0) <= 2.0
    assert nearest_distance(frequencies, 1320.0) <= 2.0


def test_peak_threshold_drops_weak_third_sine() -> None:
    audio = three_sine_audio()
    loose = find_peaks(analyze(audio), threshold=0.001)
    strict = find_peaks(analyze(audio), threshold=0.2)
    interior = len(loose) // 2
    assert nearest_distance([peak.frequency for peak in loose[interior]], 1760.0) <= 3.0
    assert nearest_distance([peak.frequency for peak in strict[interior]], 1760.0) > 20.0


def test_sine_yields_one_long_track() -> None:
    audio = sine_audio(440.0)
    tracks = track_peaks(find_peaks(analyze(audio)))
    longest = max(tracks, key=lambda track: track.duration)
    assert longest.duration >= 0.9 * audio.duration
    assert abs(np.median([point.frequency for point in longest.points]) - 440.0) <= 2.0


def test_chirp_yields_one_rising_track() -> None:
    tracks = track_peaks(find_peaks(analyze(chirp_audio())))
    longest = max(tracks, key=lambda track: len(track.points))
    assert longest.points[-1].frequency > longest.points[0].frequency + 200.0


def test_two_sines_yield_two_tracks() -> None:
    tracks = track_peaks(find_peaks(analyze(two_sine_audio(440.0, 1320.0))))
    long_tracks = [track for track in tracks if track.duration >= 0.8]
    assert len(long_tracks) >= 2


def test_max_partials_keeps_the_loudest_peaks() -> None:
    frames = find_peaks(analyze(three_sine_audio()), threshold=0.001, max_partials=2)
    interior = frames[len(frames) // 2]
    frequencies = [peak.frequency for peak in interior]
    assert len(interior) == 2
    assert nearest_distance(frequencies, 440.0) <= 3.0
    assert nearest_distance(frequencies, 880.0) <= 3.0
    assert nearest_distance(frequencies, 1760.0) > 20.0


def test_analysis_sizes_follow_minimum_spacing() -> None:
    window_size, fft_size, hop = analysis_sizes(44100, 40.0)
    assert window_size == 4410
    assert fft_size == 16384
    assert hop == window_size // 8


def test_main_lobe_rejects_a_sidelobe_bump() -> None:
    stft = analyze(sine_audio(440.0), fft_size=2048, hop=512, window_size=1024)
    plain = find_peaks(stft, threshold=0.001)
    shaped = find_peaks(stft, threshold=0.001, main_lobe=True)
    assert sum(len(frame) for frame in shaped) < sum(len(frame) for frame in plain)
    interior = shaped[len(shaped) // 2]
    assert nearest_distance([peak.frequency for peak in interior], 440.0) <= 3.0


def test_birth_threshold_blocks_a_quiet_new_track() -> None:
    frames = [
        [peak_at(0.00, 440.0, 1.0)],
        [peak_at(0.01, 440.0, 1.0), peak_at(0.01, 1200.0, 0.01)],
        [peak_at(0.02, 440.0, 1.0), peak_at(0.02, 1200.0, 0.01)],
    ]
    reference = 1.0
    maxima = [1.0, 1.0, 1.0]
    continued = track_peaks(frames, frame_maxima=maxima, reference=reference)
    born = track_peaks(frames)
    assert len(continued) == 1
    assert len(born) == 2


def test_death_threshold_drops_peaks_below_the_floor() -> None:
    audio = sine_audio(440.0)
    stft = analyze(audio)
    reference = sine_magnitude_reference(stft.fft_size)
    kept = find_peaks(stft, death_db=-20.0, reference=reference)
    dropped = find_peaks(stft, death_db=0.0, reference=reference)
    assert any(nearest_distance([peak.frequency for peak in frame], 440.0) <= 3.0 for frame in kept)
    assert all(len(frame) == 0 for frame in dropped)


def test_amp_threshold_maps_to_birth_and_death() -> None:
    assert DEFAULT_DEATH_DB == -60.0
    assert DEATH_MARGIN_DB == 20.0
    file_peak = 1.0
    reference = 1.0
    assert death_db_from_amp_threshold(file_peak, reference, -40.0) == -60.0
    assert death_db_from_amp_threshold(file_peak, reference, -20.0) == -40.0
    assert amp_birth_threshold_db(0.0, 0.0, -40.0) == -40.0
    assert amp_birth_threshold_db(4000.0, 0.0, -40.0) < -40.0


def test_min_length_drops_short_tracks() -> None:
    frames = [
        [peak_at(0.00, 440.0)],
        [peak_at(0.01, 440.0)],
        [peak_at(0.02, 1000.0)],
    ]
    kept = track_peaks(frames, min_length=0.009)
    assert len(kept) == 1
    assert abs(kept[0].points[0].frequency - 440.0) < 1.0
    assert len(track_peaks(frames)) == 2


def test_short_gap_does_not_split_track() -> None:
    frames = [
        [peak_at(0.00, 440.0)],
        [peak_at(0.01, 441.0)],
        [],
        [peak_at(0.03, 442.0)],
        [peak_at(0.04, 443.0)],
    ]
    tracks = track_peaks(frames, max_gap=2)
    assert len(tracks) == 1
    assert len(tracks[0].points) == 4


def test_additive_resynth_of_sine() -> None:
    audio = sine_audio(440.0)
    tracks = track_peaks(find_peaks(analyze(audio)))
    rendered = synthesize_tracks(tracks, audio.sample_rate, audio.n_samples)
    hop_seconds = 512 / SAMPLE_RATE
    assert abs(rendered.duration - audio.duration) <= hop_seconds
    assert abs(peak_hz(rendered) - 440.0) <= 2.0


def test_additive_resynth_keeps_two_sines() -> None:
    audio = two_sine_audio(440.0, 1320.0)
    tracks = track_peaks(find_peaks(analyze(audio)))
    rendered = synthesize_tracks(tracks, audio.sample_rate, audio.n_samples)
    frequencies = spectral_peaks(rendered)
    assert nearest_distance(frequencies, 440.0) <= 4.0
    assert nearest_distance(frequencies, 1320.0) <= 4.0


def test_f0_of_harmonic_tone_and_noise() -> None:
    times, values = estimate_f0(harmonic_audio(220.0))
    interior = values[len(values) // 4 : 3 * len(values) // 4]
    voiced = interior[interior > 0.0]
    assert voiced.size > 0
    assert abs(float(np.median(voiced)) - 220.0) <= 2.0
    assert abs(average_f0(values) - 220.0) <= 2.0

    _noise_times, noise_values = estimate_f0(noise_audio())
    assert float(np.median(noise_values)) == 0.0


def test_harmonic_tracking_labels_partials() -> None:
    audio = harmonic_audio(220.0, extra_hz=1000.0)
    stft = analyze(audio)
    times, values = estimate_f0(audio)
    tracks = track_harmonics(find_peaks(stft), times, values, n_harmonics=4)
    by_harmonic = {track.harmonic: track for track in tracks}
    for harmonic, expected in [(1, 220.0), (2, 440.0), (3, 660.0), (4, 880.0)]:
        median = float(np.median([point.frequency for point in by_harmonic[harmonic].points]))
        assert abs(median - expected) <= 8.0
    all_frequencies = [point.frequency for track in tracks for point in track.points]
    assert nearest_distance(all_frequencies, 1000.0) > 20.0


def test_partial_edits_and_resynthesis() -> None:
    audio = harmonic_audio(220.0)
    times, values = estimate_f0(audio)
    tracks = track_harmonics(find_peaks(analyze(audio)), times, values, n_harmonics=4)

    fundamental = keep_harmonics(tracks, 1)
    rendered = synthesize_tracks(fundamental, SAMPLE_RATE, audio.n_samples)
    assert abs(peak_hz(rendered) - 220.0) <= 3.0

    transposed = transpose_tracks(fundamental, 2.0)
    shifted = synthesize_tracks(transposed, SAMPLE_RATE, audio.n_samples)
    assert abs(peak_hz(shifted) - 440.0) <= 4.0

    stretched = stretch_tracks(tracks, 2.0)
    stretched_audio = synthesize_tracks(stretched, SAMPLE_RATE, audio.n_samples * 2)
    assert abs(stretched_audio.duration - 2.0) <= 512 / SAMPLE_RATE


def two_sine_audio(first: float, second: float) -> Audio:
    time = timeline()
    samples = 0.4 * np.sin(2.0 * np.pi * first * time) + 0.4 * np.sin(2.0 * np.pi * second * time)
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def three_sine_audio() -> Audio:
    time = timeline()
    samples = (
        0.5 * np.sin(2.0 * np.pi * 440.0 * time)
        + 0.4 * np.sin(2.0 * np.pi * 880.0 * time)
        + 0.02 * np.sin(2.0 * np.pi * 1760.0 * time)
    )
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def sine_audio(frequency: float) -> Audio:
    time = timeline()
    samples = 0.5 * np.sin(2.0 * np.pi * frequency * time)
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def harmonic_audio(f0: float, extra_hz: float | None = None) -> Audio:
    time = timeline()
    samples = np.zeros_like(time)
    for harmonic, amplitude in [(1, 0.45), (2, 0.25), (3, 0.15), (4, 0.1)]:
        samples += amplitude * np.sin(2.0 * np.pi * harmonic * f0 * time)
    if extra_hz is not None:
        samples += 0.2 * np.sin(2.0 * np.pi * extra_hz * time)
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def chirp_audio() -> Audio:
    time = timeline()
    start_hz = 400.0
    end_hz = 800.0
    phase = 2.0 * np.pi * (start_hz * time + 0.5 * (end_hz - start_hz) / DURATION * time**2)
    return Audio(samples=0.5 * np.sin(phase), sample_rate=SAMPLE_RATE)


def noise_audio() -> Audio:
    rng = np.random.default_rng(0)
    samples = 0.2 * rng.standard_normal(int(SAMPLE_RATE * DURATION))
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def timeline() -> np.ndarray:
    n_samples = int(SAMPLE_RATE * DURATION)
    return np.arange(n_samples) / SAMPLE_RATE


def nearest_distance(frequencies: list[float], target: float) -> float:
    if not frequencies:
        return float("inf")
    return float(min(abs(frequency - target) for frequency in frequencies))


def peak_hz(audio: Audio) -> float:
    spectrum = np.abs(np.fft.rfft(audio.samples * np.hanning(audio.n_samples)))
    peak_bin = int(np.argmax(spectrum))
    return peak_bin * audio.sample_rate / audio.n_samples


def spectral_peaks(audio: Audio) -> list[float]:
    spectrum = np.abs(np.fft.rfft(audio.samples * np.hanning(audio.n_samples)))
    peaks = []
    for index in range(1, spectrum.size - 1):
        if spectrum[index] >= spectrum[index - 1] and spectrum[index] >= spectrum[index + 1]:
            if spectrum[index] > 0.1 * np.max(spectrum):
                peaks.append(index * audio.sample_rate / audio.n_samples)
    return peaks


def peak_at(time: float, frequency: float, amplitude: float = 0.5):
    from fortissimo.peaks import Peak

    return Peak(time=time, frequency=frequency, amplitude=amplitude, phase=0.0)

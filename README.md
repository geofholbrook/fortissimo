# fortissimo

Offline FFT analysis and resynthesis.

## Setup

Create a virtual environment, install the package, and install pytest for the test suite:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

`pip install -e ".[dev]"` installs fortissimo in editable mode and installs pytest, which is listed as a development dependency. To install pytest on its own:

```bash
pip install pytest
```

## CLI

```bash
fortissimo --help
fortissimo --version
fortissimo info sound.wav
fo info sound.wav
fo analyze sound.wav -o analysis.npz
fo resynth analysis.npz -o out.wav
fo plot sound.wav
fo plot analysis.npz --spectrogram -o spec.png
```

`fo` is an alias for `fortissimo`.

## Tests

```bash
pytest
```

See `PLAN.md` and `MILESTONES.md` for the design and acceptance tests.

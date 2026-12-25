# DormMonitor

> Dormitory Environment Monitor

[繁體中文](README.md) · [English](README.en.md)

DormMonitor is a low-cost Windows project for monitoring a dormitory environment. It starts by analyzing sound levels and audio features through a laptop's built-in microphone. Sound classification, human-presence sensing, and remote phone access may be added later if testing shows they are useful.

**Design principle: validate first, expand later; use existing hardware before buying anything.**

## Project Goals

- Check whether the dormitory is currently quiet enough for focused work.
- Keep audio state and human-presence state separate. A quiet room does not prove that it is empty.
- Keep CPU, memory, disk, and network use low enough for long-running operation.
- Process audio locally by default. Do not record, store, or upload raw audio.
- Disclose any sensing in a shared dormitory to housemates and obtain their consent.

## Project Status

**Current version: Phase 0 — microphone diagnostic prototype, awaiting a real-device test.**

The current prototype provides:

- Windows audio-input device listing and selection.
- Live RMS, peak, and relative dBFS readings.
- A short waveform and FFT spectrum display.
- CPU and RAM readings for the DormMonitor process.
- Real-time processing of short in-memory audio blocks without creating audio files.

VAD, machine-learning sound classification, occupancy sensing, cloud sync, and phone notifications have not been implemented.

## Quick Start

### Requirements

- A Windows laptop.
- Python 3.14 available through the py launcher.
- Internet access for the initial dependency installation.

### Run

1. Clone the repository:

   ~~~powershell
   git clone https://github.com/danvric/dorm-monitor.git
   cd dorm-monitor
   ~~~

2. Double-click run_phase0.bat in the project root.

3. On first launch, the script creates a project-local .venv and installs the dependencies listed in requirements.txt.

4. Select the laptop's built-in microphone and click 「開始監測」 (Start Monitoring).

If you already cloned the repository, update it from the project directory:

~~~powershell
git pull origin main
~~~

### Phase 0 Test

Start with a quiet-room baseline, then speak normally near the laptop and at the expected distance. Finally, inspect continuous background sounds such as the laptop fan. Each test can take about 20–30 seconds. There is no need to shout or record roommates.

The window displays the application's CPU and RAM use. Run it for about five minutes in a quiet environment and check whether the laptop fan becomes noticeably louder.

**Full instructions and the report template:** [Phase 0 Testing Guide](docs/PHASE0-TESTING.md)

## Roadmap

| Phase | Scope | Status |
|---|---|---|
| Phase 0 | Microphone, level, waveform, spectrum, and resource diagnostics | Prototype committed; awaiting test |
| Phase 1 | Lightweight DSP, noise-floor baseline, and VAD | Not started |
| Phase 2 | Lightweight machine-learning sound classification and probability calibration | Planned |
| Phase 3 | Optional human-presence sensor (for example, mmWave) | Planned; not required |
| Phase 4 | Mobile status page and notifications | To be evaluated after campus network rules are checked |

Each phase must pass real-world testing before the next phase begins. Model training will not run continuously on the laptop; normal monitoring is designed around low-resource inference.

## Privacy and Network Principles

- Never monitor roommates secretly. Disclose sensing in shared space and obtain consent first.
- No cameras, speech transcription, speaker identification, or personal tracking.
- Never record, store, or upload raw audio.
- Phase 0 runs locally. Network access is needed only to download Python dependencies during initial setup.
- Future remote sync may send only minimal status summaries over ordinary outbound HTTPS, and only after campus network rules are checked.
- No port forwarding, VPN, or tunneling; do not bypass campus network controls.

## Documentation

- [System Architecture](docs/ARCHITECTURE.md)
- [Roadmap and Acceptance Criteria](docs/ROADMAP.md)
- [Phase 0 Testing Guide and Report Template](docs/PHASE0-TESTING.md)
- [Privacy and Network Decisions](docs/PRIVACY-NETWORK.md)
- [Phase 0 Development Task (GitHub Issue #1)](https://github.com/danvric/dorm-monitor/issues/1)

## Technology

Phase 0 uses the Python standard library (including Tkinter, audio signal processing, and a small FFT implementation) plus sounddevice. It currently has no dependency on NumPy, SciPy, a machine-learning framework, a database, or a cloud service.

## Project Name

The project is named **DormMonitor**. The current GitHub repository URL remains danvric/dorm-monitor.

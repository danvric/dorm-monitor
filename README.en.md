# DormMonitor

> Dormitory Environment Monitor

[繁體中文](README.md) · [English](README.en.md)

## Why This Project Exists

DormMonitor started with a practical dormitory problem: roommates often shout while playing games, making the room unsuitable for focused study or work. I sometimes take my laptop elsewhere to find a quieter place to work, but I would rather leave it in the dormitory and know when the room has become quiet again — and, if possible, whether it may be unoccupied — so I can decide when to return without repeatedly checking in person.

The intended setup is a laptop that monitors the room locally with a low resource footprint, while I check a simple status from my phone when I am away. The phone may use mobile data while the laptop uses the campus network, so remote access must be designed separately and only in ways permitted by campus network rules.

The goal is **room-level environmental status**, not listening to conversations, identifying speakers, or tracking roommates. Audio can help estimate whether the environment is noisy, but it cannot prove that the room is occupied or empty. Sound conditions and human presence must be measured separately.

## Project Goals

- **Estimate the acoustic environment:** distinguish, as reliably as practical, quiet conditions, speech activity, louder speech, continuous mechanical noise, and unknown conditions — helping me decide whether the dormitory is suitable for returning to work.
- **Estimate room presence independently:** if needed, add a non-imaging presence sensor later, with housemates' informed consent. The microphone itself must not be used to declare a room empty.
- **Make the status viewable on a phone:** the eventual status should show the acoustic state, presence-sensor state, last update time, and whether the laptop is online, so I can decide whether to return.
- **Keep cost and resource use low:** start with the existing Windows laptop and built-in microphone. Buy a sensor or add a heavier model only when testing demonstrates a real need.
- **Protect privacy:** process audio briefly on the laptop by default; do not record, store, or upload raw audio. Disclose sensing in shared space and obtain housemates' consent.

**Design principle: solve the actual problem before choosing technology; validate before expanding; avoid complexity that does not improve the result.**

## Project Status

**Current version: Phase 0 — automatic audio-event monitoring prototype. Preliminary WebRTC VAD and event timeline are integrated; accuracy in the real dormitory environment remains to be validated.**

The current prototype provides:

- Automatic selection of the built-in Intel Smart Sound Technology microphone array through WASAPI.
- Live RMS, peak, and relative dBFS readings.
- Speech estimation using WebRTC VAD Mode 2 with continuity gates and peak/RMS transient filtering to reduce false positives from mouse clicks and desk knocks.
- DC-offset removal before analysis; reports the latest block and full-session mean, P95, maximum absolute offset, and input clipping ratio.
- Automatic event segmentation for quiet, normal speech, high-volume speech (possible shouting), and other noise.
- Event start/end times, durations, and cumulative time per state; separate continuous VAD speech durations for the latest 500 ms window, current run, and full session.
- A per-event annotation column in the timeline. Double-click to enter the actual sound; annotations are included in copied reports and kept in memory only for the current run.
- A short waveform, event maximum instantaneous peak and clipping sample count, plus CPU/RAM readings for the DormMonitor process.
- Brief in-memory audio processing; only numerical summaries and event timestamps are retained in memory, with no audio files created.

A reliable scream-classification model, occupancy sensing, cloud sync, and phone notifications have not been implemented.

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

4. The app automatically selects the built-in Intel WASAPI microphone. Confirm the displayed device name and click 「開始監測」 (Start Monitoring).

If you already cloned the repository, update it from the project directory:

~~~powershell
git pull origin main
~~~

### Phase 0 Test

Confirm that the app automatically selected the built-in Intel WASAPI microphone, then let it run continuously for 10–15 minutes during normal dorm use. It displays the acoustic state and records event transitions automatically; you do not need to press buttons when someone speaks, shouts, or the room becomes quiet. Inform housemates and obtain consent before testing in shared space.

Each timeline row has an **Actual sound** column. Double-click it to enter labels such as roommate shouting, mouse click, desk knock, or game audio. If you hear a sound but no event appears, click **Mark Now** to add a manual marker, then annotate it. You can label events live or fill them in later during the same run. Click **Copy Automatic Event Report** to include annotations with event timestamps, state totals, and resource usage. Annotations remain in memory only for the current run. The app does not record audio, transcribe speech, identify speakers, or upload audio.

**Full instructions and the report template:** [Phase 0 Testing Guide](docs/PHASE0-TESTING.md)

## Roadmap

| Phase | Scope | Status |
|---|---|---|
| Phase 0 | Automatic Intel WASAPI microphone selection, VAD event timeline, and input-quality diagnostics | Prototype integrated; dormitory accuracy pending validation |
| Phase 1 | Acoustic threshold calibration and false/missed-event reduction | Pending field-test results |
| Phase 2 | Lightweight machine-learning sound classification and probability calibration | Planned |
| Phase 3 | Optional human-presence sensor (for example, mmWave) | Planned; not required |
| Phase 4 | Mobile status page and notifications | To be evaluated after campus network rules are checked |

Each phase must pass real-world testing before the next phase begins. A preliminary VAD event timeline is now integrated. Phase 1 will calibrate the noise floor, high-volume thresholds, and false-positive handling using real tests; Phase 2 is considered only if the actual requirements remain unmet. Presence sensing and mobile access are separate modules needed for the eventual use case, not extensions of audio classification. Model training will not run continuously on the laptop; normal monitoring is designed around low-resource inference.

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

Phase 0 uses the Python standard library, sounddevice, and WebRTC VAD (webrtcvad-wheels). It has no dependency on NumPy, SciPy, a machine-learning framework, a database, or a cloud service.

## Project Name

The project is named **DormMonitor**. The current GitHub repository URL remains danvric/dorm-monitor.

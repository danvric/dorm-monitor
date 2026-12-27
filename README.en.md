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

**Current version: Phase 0 — local acoustic monitoring and classification prototype. WebRTC VAD, quantized 521-class YAMNet in shadow mode, and a microphone-interface comparison tool are integrated; dormitory accuracy and laptop resource use remain to be validated.**

The current prototype provides:

- Automatic selection of the built-in Intel Smart Sound Technology microphone array through WASAPI.
- A numeric-only comparison of Intel microphone interfaces such as WASAPI, MME, and DirectSound, including DC offset, noise floor, RMS, peak, and clipping.
- Live RMS, peak, and relative dBFS readings.
- Speech estimation using WebRTC VAD Mode 2 with continuity gates and peak/RMS transient filtering to reduce false positives from mouse clicks and desk knocks.
- Quantized Google YAMNet inference across 521 AudioSet sound classes, including shouting, singing, keyboard, fan, clicking, and impact sounds. It currently runs alongside VAD in shadow mode; uncalibrated scores do not trigger alerts.
- DC-offset removal before analysis; reports the latest block and full-session mean, P95, maximum absolute offset, and input clipping ratio.
- Automatic event segmentation for quiet, normal speech, high-volume speech (possible shouting), and other noise.
- Event start/end times, durations, and cumulative time per state; separate continuous VAD speech durations for the latest 500 ms window, current run, and full session.
- A per-event annotation column in the timeline. Double-click to enter the actual sound; annotations are included in copied reports and kept in memory only for the current run.
- A short waveform, event maximum instantaneous peak and clipping sample count, plus CPU/RAM readings for the DormMonitor process.
- Brief in-memory audio processing; only numerical summaries and event timestamps are retained in memory, with no audio files created.

YAMNet is still being validated in the real dormitory environment and its scores are not yet calibrated for this room. A local HTTP status service and mobile status page are now included; the cpolar tunnel and cross-network test remain to be configured. Occupancy sensing remains optional.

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

3. On first launch, the script creates a project-local .venv and installs sounddevice, WebRTC VAD, NumPy, and LiteRT.
4. On first launch, it downloads the quantized YAMNet model (about 4.13 MB) and its 521-class label map into the local `.models/` folder. This folder is ignored by Git. If the download fails, the original VAD monitor can still start.

5. The app automatically selects the built-in Intel WASAPI microphone. To compare input paths, stop monitoring and click **Compare Microphone Input** first; then confirm the selected device and click 「開始監測」 (Start Monitoring).

If you already cloned the repository, update it from the project directory:

~~~powershell
git pull origin main
~~~

### Phase 0 Test

For the first run, click **Compare Microphone Input** while monitoring is stopped. It tests Intel WASAPI, MME, DirectSound, and other available interfaces for about four seconds each, comparing DC offset and AC RMS without storing audio. Keep the environment as similar as practical between tests and paste the numeric report into ChatGPT.

After confirming the input path, run the monitor for 10–15 minutes during normal dorm use. It shows the VAD state alongside YAMNet's top sound-class scores, such as Speech, Shout, Singing, Computer keyboard, Mechanical fan, and Clicking. YAMNet scores are not calibrated and are displayed as clues only; they do not control alerts yet. Inform housemates and obtain consent before testing in shared space.

Each timeline row has an **Actual sound** column. Double-click it to enter labels such as roommate shouting, mouse click, desk knock, or game audio. If you hear a sound but no event appears, click **Mark Now** to add a manual marker, then annotate it. You can label events live or fill them in later during the same run. Click **Copy Automatic Event Report** to include annotations with event timestamps, state totals, and resource usage. Annotations remain in memory only for the current run. The app does not record audio, transcribe speech, identify speakers, or upload audio.

**Full instructions and the report template:** [Phase 0 Testing Guide](docs/PHASE0-TESTING.md)

## Roadmap

| Phase | Scope | Status |
|---|---|---|
| Phase 0 | Intel microphone input comparison, VAD, and 521-class YAMNet | Integrated; awaiting on-device validation |
| Phase 1 | Dormitory sound-class calibration, shouting detection, and false-positive control | In progress |
| Phase 2 | Optional dorm-specific model adaptation | Depends on YAMNet field-test results |
| Phase 3 | Optional human-presence sensor (for example, mmWave) | Planned; not required |
| Phase 4 | cpolar remote access and mobile status | Local service and page added; tunnel and cross-network test pending |

Each phase must pass real-world testing before the next phase begins. Phase 0 now includes YAMNet shadow classification and microphone-interface diagnostics. Phase 1 will use real dormitory sounds to calibrate shouting detection, fan background, and false positives. Custom model adaptation is considered only if the pretrained model remains insufficient. Presence sensing and mobile access are separate modules. Model training will not run continuously on the laptop; normal monitoring uses low-resource CPU inference.

## Privacy and Network Principles

- Never monitor roommates secretly. Disclose sensing in shared space and obtain consent first.
- No cameras, speech transcription, speaker identification, or personal tracking.
- Never record, store, or upload raw audio.
- Monitoring and YAMNet inference run locally. Internet access is needed on first setup to install dependencies and download the model/labels; the monitoring process makes no network requests after setup.
- Remote access is provided by a local HTTP service bound to 127.0.0.1:8765. A cpolar HTTP tunnel exposes only this dedicated read-only status endpoint; the phone uses HTTPS and a locally generated access key. Campus network rules must be checked before activation.
- No router port forwarding, VPN, or network bridging. The cpolar tunnel is an intentional remote-access path and must be used only where campus policy permits.

## Documentation

- [Remote Phone Access with cpolar](docs/REMOTE-ACCESS.md)
- [System Architecture](docs/ARCHITECTURE.md)
- [Sound Models and YAMNet Specification](docs/MODELS.md)
- [Roadmap and Acceptance Criteria](docs/ROADMAP.md)
- [Phase 0 Testing Guide and Report Template](docs/PHASE0-TESTING.md)
- [Privacy and Network Decisions](docs/PRIVACY-NETWORK.md)
- [Phase 0 Development Task (GitHub Issue #1)](https://github.com/danvric/dorm-monitor/issues/1)

## Technology

Phase 0 uses the Python standard library, sounddevice, WebRTC VAD, NumPy, LiteRT, and quantized YAMNet. Inference uses the CPU and does not require SciPy, full TensorFlow, a database, or a cloud service.

## Project Name

The project is named **DormMonitor**. The current GitHub repository URL remains danvric/dorm-monitor.

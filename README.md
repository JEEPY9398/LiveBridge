# LiveBridge

**Real-time bidirectional speech-to-speech interpreter for live events, conferences, tours, meetings, and churches** — powered by **Gemini 4 Live Translate** (`gemini-4-live-translate`).

Bring your own Google AI Studio API key (BYOK): zero third-party relay servers, full control over your audio routing, and native cross-platform desktop performance on Linux, Windows, and macOS.

## Highlights

- **70+ Languages with 1-Click Bilingual Quick-Flip:** Choose any two languages supported by Gemini 4 Live Translate, save favorite language pairs, and flip `A → B` ↔ `B → A` live in one click.
- **Reusable Event Profiles & Structured Glossaries:** Built-in starter profiles (*General*, *Conference / Keynote*, *Business Meeting*, *Tour Guide / Museum*, *Church / Christian*) plus custom profiles, tone/formality control, structured `Term A ↔ Term B` tables, and **JSON / CSV import & export** for teams.
- **Broadcast-Ready Push-Mode Audio Engine:** Low-latency local audio capture & playback (`QtMultimedia`) with System Default or explicit device selection (soundboard line-in, USB mic, 3.5 mm wireless tour guide transmitters, headphones, or virtual audio cables for Zoom/OBS), live VU meters, soft limiter, 85 Hz + spectral noise suppression, bounded 4s latency queue with natural silence-gap catch-up, and a sound-check chime.
- **Pop-Out Live Captions Window:** Full-screen stage/projector captions (`F11`) with Dark, Light, and **OBS Chroma-Key Green / Blue** modes.
- **Long-Event Reliability:** `context_window_compression` (with auto-fallback), active-speech stall watchdog, preventive breath-pause rotation, seamless 60-minute `GoAway` refresh, and clean WebSocket pause handling.
- **Post-Event Exports:** Export live transcripts as **Markdown (`.md`)**, **Plain Text (`.txt`)**, **SubRip (`.srt`)**, and **WebVTT (`.vtt`)** timecoded subtitles.
- **Production Hardening:** OS Keychain API key storage (`keyring`), 3-step First-Run Setup Wizard, 4-language UI (`EN` / `FR` / `TR` / `ES`), rotating log files + sanitized **Export Diagnostics (`.zip`)**, live **API Usage & Quota Estimator**, and GitHub Actions CI/CD release builds.

## Quick Start (From Source)

Download prebuilt installers for **Linux (`.deb` / `.tar.gz`)**, **Windows (`.zip`)**, and **macOS (`.dmg`)** from [GitHub Releases](https://github.com/JEEPY9398/LiveBridge/releases), or run from source:

```bash
git clone https://github.com/JEEPY9398/LiveBridge.git
cd LiveBridge
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
./run.sh
```

To install a Linux desktop launcher icon:
```bash
./install_desktop_launcher.sh
```

## Running Tests

```bash
QT_QPA_PLATFORM=offscreen LIVEBRIDGE_DISABLE_KEYRING=1 .venv/bin/pytest -v
```

## License

[MIT](LICENSE)

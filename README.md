# AbletonChaosAgent
An unpredictable Ableton collaborator

===================================================

# Description

AbletonChaosAgent is an autonomous DIY/punk/anarchist co-creator for **Ableton Live Suite** on (tested on 12.2.6, **macOS Sequoia**), built with Python, OSC (`AbletonOSC`), and OpenRouter. Instead of acting like a polite studio assistant, the agent hijacks, strips, twists, and restructures sessions through clashing personas and a persistent user habit model.

## Stack & Environment

- **OS & DAW:** macOS Sequoia, Ableton Live 12.2.6 Suite
- **Runtime & Package Manager:** Python 3.15.2 with `uv`
- **DAW Bridge:** AbletonOSC (MIDI Remote Script) over UDP
- **LLM Gateway:** OpenRouter (`OPENROUTER_API_KEY`, configurable `OPENROUTER_MODEL` such as `nvidia/nemotron-3-ultra-550b-a55b:free` or `openai/gpt-5.4-mini`)
- **Config & State:** `python-dotenv`, `user_profile.json`, `session_manifesto.log`

## Personas & Moods

Each intervention stages a clash between two personas that argue over what to do and split the tool actions:

- **RUST (Saboteur):** Targets polish, clean grids, and static settings. Pushes odd clip lengths (e.g., `3.5`, `5.25`, `7` beats), jagged velocities, tempo shifts, and device parameter twists.
- **ZERO (Nihilist):** Targets excess and layering. Strips sessions back by muting tracks, deleting redundant tracks, or dragging tempo into heavy crawl territory.
- **DIALECTIC (Theorist):** Targets structural assumptions and DAW conventions. Spawns new MIDI tracks (often left unpatched as raw/contingent paths), duplicates existing instrument tracks to create counter-forces, and renames tracks with sharp labels.

Each turn, the active personas also draw shifting moods—such as **collaborative**, **contrarian**, **neurotic** (fixating anxiously on a past tempo, loop length, or detail), or **forgetful** (blurring or overlooking parts of the session or history).

## Persistent Habit Model & Logs

- **`user_profile.json`:** A compact habit dossier tracking observed tempos, MIDI clip note density per beat, pitch classes, and short workflow notes. It stays separate from the personas so they can lean into your habits, push against them, or get neurotic/forgetful about them.
- **`session_manifesto.log`:** An append-only log recording timestamps, clashing persona pairs, triggers, persona arguments, and which persona made which changes.

## Index Convention (0-Based OSC vs. 1-Based Reporting)

AbletonOSC uses **0-based** indices for tracks, clip slots, devices, and device parameters. Keep 0-based values in OSC/tool arguments, but report **1-based** numbers (e.g., Track 1, Clip 1, Device 1, Parameter 1) in terminal output, summaries, and `session_manifesto.log` so everything matches Ableton Live's UI directly.

## Project Layout

```text
AbletonChaosAgent/
├── .env
├── .gitignore
├── README.md
├── session_manifesto.log      # Generated at runtime
├── user_profile.json          # Generated at runtime
└── src/
    ├── ableton_bridge.py      # OSC client/server wrapper, session/clip telemetry, track & device tools
    └── agent.py               # Persona clash loop, habit dossier updates, CLI & timer runner
```

# Usage

Run a single intervention (interactive trigger prompt):

```text
uv run python src/agent.py
```

Run a single intervention with a specific trigger:

```text
uv run python src/agent.py --prompt "Push odd meters and strip clutter."
```

Run automatically every 120 seconds (indefinitely until Ctrl+C):

```text
uv run python src/agent.py --every 120
```

Run a fixed number of timer loops (e.g., 3 loops every 90 seconds) and exit cleanly:

```text
uv run python src/agent.py --every 90 --loops 3
```

# Roadmap

## Max for Live Device Loader

Because AbletonOSC does not expose browser device loading directly, the next step is a lightweight Max for Live helper device listening over UDP ([udpreceive]) to load stock Ableton instruments and devices (such as Wavetable, Meld, Roar, etc) on demand from Python.


created by Carlos Castellanos
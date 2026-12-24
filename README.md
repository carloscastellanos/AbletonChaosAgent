# AbletonChaosAgent
An unpredictable Ableton collaborator

===================================================

# Description

AbletonChaosAgent is an autonomous DIY/punk/anarchist co-creator for **Ableton Live Suite** on (tested on 12.2.6, **macOS Sequoia**), built with Python, OSC (`AbletonOSC`), and OpenRouter. Instead of acting like a polite studio assistant, the agent hijacks, strips, twists, and restructures sessions through clashing personas and a persistent user habit model.

## Stack & Environment

- **OS & DAW:** macOS Sequoia, Ableton Live 12.2.6 Suite
- **Runtime & Package Manager:** Python 3.15.2 with `uv`
- **DAW Bridge:** AbletonOSC (MIDI Remote Script) over UDP
- **LLM Gateway:** OpenRouter (`OPENROUTER_API_KEY`, configurable `OPENROUTER_MODEL`)
- **Config & State:** `python-dotenv`, `user_profile.json`, `session_manifesto.log`

## Personas & Moods

Each intervention stages a clash between two personas that argue over what to do and split the tool actions:

- **RUST (Saboteur):** Targets polish, clean grids, and static settings. Pushes odd clip lengths (e.g., `3.5`, `5.25`, `7` beats), jagged velocities, tempo shifts, and device parameter twists.
- **ZERO (Nihilist):** Targets excess and layering. Strips sessions back by muting tracks, deleting redundant tracks, or dragging tempo into heavy crawl territory.
- **DIALECTIC (Theorist):** Targets structural assumptions and DAW conventions. Spawns new MIDI tracks (often left unpatched as raw/contingent paths), duplicates existing instrument tracks to create counter-forces, and renames tracks with sharp labels.

Each turn, the active personas also draw shifting moods—such as **collaborative**, **contrarian**, **neurotic** (fixating anxiously on a past tempo, loop length, or detail), or **forgetful** (blurring or overlooking parts of the session or history).

## Max for Live Device Loader

`AbletonAgentLoader` listens over local UDP on port `11005` (`[udpreceive 11005]` -> `[route /load_device]` -> `[js device_loader.js]`) and uses the Live Object Model (`live_app` -> `browser` -> `load_item`) to load stock Ableton devices—such as **Wavetable**, **Meld**, and **Roar**—onto target tracks on demand via `load_device(track_index, device_name)`. Drop this onto any Ableton Live track to use it as a control track.

## Persistent Habit Model & Logs

- **`user_profile.json`:** A compact habit dossier tracking observed tempos, MIDI clip note density per beat, pitch classes, and short workflow notes. It stays separate from the personas so they can lean into your habits, push against them, or get neurotic/forgetful about them.
- **`session_manifesto.log`:** An append-only log recording timestamps, clashing persona pairs, triggers, persona arguments, and which persona made which changes.

## Index Convention (0-Based OSC vs. 1-Based Reporting)

AbletonOSC uses **0-based** indices for tracks, clip slots, devices, and device parameters. Keep 0-based values in OSC/tool arguments, but report **1-based** numbers (e.g., Track 1, Clip 1, Device 1, Parameter 1) in terminal output, summaries, and `session_manifesto.log` so everything matches Ableton Live's UI directly.

## Project Layout

```text
AbletonChaosAgent/
└── AbletonAgentLoader/
    ├── AbletonAgentLoader.amxd # Max for Live UDP device loader 
├── .gitignore
├── README.md
├── session_manifesto.log       # Generated at runtime
├── user_profile.json           # Generated at runtime
└── src/
    ├── ableton_bridge.py       # OSC client/server wrapper, session/clip telemetry, track & device tools
    └── agent.py                # Persona clash loop, habit dossier updates, CLI & timer runner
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

## Master-Track Max for Live Command Device

Build a dedicated Max for Live device sitting on the Master track that communicates bidirectionally with Python over local UDP ([udpsend] / [udpreceive]), featuring:
- Running the agent via a GUI directly from Ableton Live without using command line, including: 
    - a prominent "SUMMON" button to trigger an immediate agent intervention on demand from Live.
    - setting agent parameters (e.g. number of loops, length (in secs) of loops, custom prompts, etc)
    - a live UI feed displaying the personas arguing and splitting actions during a clash.
    - a "LOCK TRACK" toggle so protected tracks (such as a kick drum or anchor bus) cannot be muted, deleted, overwritten, or altered by a persona.
    - direct [live.object] and [live.path] hooks to expose Ableton Live API properties and actions that AbletonOSC does not cover.

## Audio-Generation Tooling

Integrate external or local audio-generation tools (such as Stable Audio) to render raw samples/textures on demand and route them into the session.

## Typed Tooling, Orchestration & Guardrails

- **Pydantic Tool Schemas & True Attribution:** Replace raw `BASE_TOOLS` JSON schemas and mechanical alternating attribution (`action_count % 2`) with Pydantic-validated tool inputs (0-based indices, safe parameter bounds, no `value` property on `load_device`) and a required `persona` field so `persona_feed.js` displays the true acting persona.
- **Structured State & Graph Orchestration (LangGraph / Pydantic AI):** Model each intervention as an explicit state object (`persona_a`, `mood_a`, `persona_b`, `mood_b`, `locked_tracks`, dialogue lines, and executed actions) instead of regex-parsing markdown lines out of assistant text, enabling durable checkpoints and human-in-the-loop approval gates.
- **Guardrails & Model Routing:** Enforce `LOCK TRACK` protections inside `AbletonBridge` / tool wrappers rather than relying on prompts alone, and route different stages to different OpenRouter (or local) models via `https://openrouter.ai/api/v1`—e.g., fast/low-cost models for `user_profile.json` summaries and stronger models for persona clashes.

## Modular Persona Plugins, Skills & Domain Adaptation

- **Global vs. Persona-Specific Skills:** Split shared studio/DSP knowledge from character behavior so any agent can draw on core craft skills regardless of persona:
  - **Global `skills/`:** Reusable DAW and sound-design playbooks (e.g., `skills/fm-drum-transients/SKILL.md`, `skills/ableton-stock-devices/SKILL.md`, `skills/harmonic-revoicing/SKILL.md`) loaded by the executor—and optionally referenced by the voice stage—for any active persona.
  - **Persona `SKILL.md`:** Lives inside each persona folder to define voice, chaos bias, mood framing, and oblique creative habits—while core invariants (0-based OSC vs. 1-based reporting, `LOCK TRACK`) remain enforced in Python.
- **Drop-in Persona Plugin System (`personas/*/`):** Move personas out of hardcoded Python dictionaries into self-contained plugin folders so users can add new voices without modifying core code:
  - **Tier 1 — Declarative Plugin (default, required):** `persona.toml` (ID, label, UI color hex/badge, mood pool, preferred `global_skills`, optional `voice_provider`/`voice_model`/`lora_adapter`, and soft tool preferences/exclusions) + `SKILL.md`. Works out of the box with OpenRouter with zero training required.
  - **Tier 2 — Grounded Corpus (no fine-tuning required):** Optional local `.md`/`.txt` excerpts in `personas/<name>/corpus/` (e.g., philosophy, Marxist theory, nihilist literature, culinary notes) injected via lightweight RAG/sampling for grounded tangents—usable on its own **without** curating a LoRA dataset or fine-tuning a LoRA adapter.
  - **Tier 3 — Optional LoRA Adapter (power user):** An optional `lora_adapter` path/tag pointing to weights under `adapters/` (e.g., via MLX or Ollama) so users can fine-tune specific flagship personas on domain texts and dialogue-to-action pairs without forcing every community plugin to ship model weights.
- **Dynamic UI Colors:** Extend `/clash_start` (or add a `/persona_palette` message) so `persona_feed.js` automatically assigns badge colors for user-added plugins.
- **Split Voice Model + Executor:** Decouple creative/ideological dialogue from strict tool execution—allowing an optional local LoRA voice/tangent model (or OpenRouter model with `corpus/` excerpts and persona `SKILL.md`) to generate the clash dialogue while a reliable OpenRouter tool-calling executor applies global `skills/` and translates the argument into validated `AbletonBridge` calls and 1-based logs.

## Developer Tooling & Optional MCP Layer

- **OpenCode Guardrails (`AGENTS.md`):** Maintain a repo-root `AGENTS.md` capturing `uv` usage, OpenRouter configuration, 0-based vs. 1-based indexing rules, UDP port allocation (`11000`/`11001` for AbletonOSC, `11005` for `AbletonAgentLoader.amxd`), and `AbletonBridge` socket lifecycle rules.
- **Optional FastMCP Wrapper:** Keep the autonomous timer loop and Master-track M4L device talking directly over UDP, with the option to wrap `AbletonBridge` in a thin `FastMCP` server later for interactive DAW control from OpenCode or other MCP-aware clients.



created by Carlos Castellanos
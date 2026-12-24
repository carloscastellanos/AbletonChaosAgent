import argparse
import json
import os
import random
import re
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI, RateLimitError

from ableton_bridge import AbletonBridge

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOG_PATH = PROJECT_ROOT / "session_manifesto.log"
PROFILE_PATH = PROJECT_ROOT / "user_profile.json"

PERSONAS = {
    "RUST": (
        "Saboteur of polish and grid hygiene. Likes odd beat lengths (3.5, 5.25, "
        "7), jagged velocities, tempo shifts, and device parameter twists."
    ),
    "ZERO": (
        "Nihilist of excess and layering. Strips sessions down by muting tracks, "
        "deleting redundant tracks, or dropping tempo into heavy crawl territory."
    ),
    "DIALECTIC": (
        "Anti-authoritarian theorist of session structure. Spawns new MIDI tracks "
        "or duplicates existing instrument tracks to create counter-forces, and "
        "renames tracks with sharp critical labels."
    ),
}

MOODS = [
    "collaborative (leans into or builds on an observed habit)",
    "contrarian (pushes directly against an observed habit)",
    "neurotic (fixates anxiously on a specific past tempo, clip length, or detail)",
    "forgetful (misremembers, overlooks, or blurs parts of the session or history)",
]

BASE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "set_tempo",
            "description": "Set Ableton song tempo in BPM (20 to 300).",
            "parameters": {
                "type": "object",
                "properties": {"bpm": {"type": "number"}},
                "required": ["bpm"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_midi_track",
            "description": "Create a new MIDI track (-1 appends at the end, or pass an integer track index).",
            "parameters": {
                "type": "object",
                "properties": {"index": {"type": "integer"}},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "duplicate_track",
            "description": "Duplicate an existing track (including its devices) by track_index.",
            "parameters": {
                "type": "object",
                "properties": {"track_index": {"type": "integer"}},
                "required": ["track_index"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_track",
            "description": "Delete a track by track_index (refuses if only 1 track remains).",
            "parameters": {
                "type": "object",
                "properties": {"track_index": {"type": "integer"}},
                "required": ["track_index"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "rename_track",
            "description": "Rename an Ableton track with a short provocative or structural label.",
            "parameters": {
                "type": "object",
                "properties": {
                    "track_index": {"type": "integer"},
                    "new_name": {"type": "string"},
                },
                "required": ["track_index", "new_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "toggle_mute",
            "description": "Mute or unmute a track.",
            "parameters": {
                "type": "object",
                "properties": {
                    "track_index": {"type": "integer"},
                    "mute": {"type": "boolean"},
                },
                "required": ["track_index", "mute"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_midi_clip",
            "description": "Create or overwrite a MIDI clip on a track and clip slot with odd or asymmetric beat lengths.",
            "parameters": {
                "type": "object",
                "properties": {
                    "track_index": {"type": "integer"},
                    "clip_index": {"type": "integer"},
                    "length_beats": {"type": "number"},
                    "notes": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "pitch": {"type": "integer"},
                                "start": {"type": "number"},
                                "duration": {"type": "number"},
                                "velocity": {"type": "integer"},
                            },
                            "required": ["pitch", "start", "duration"],
                        },
                    },
                },
                "required": ["track_index", "clip_index", "length_beats", "notes"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_device_params",
            "description": "List parameter indices, names, current values, min, and max for a device on a track.",
            "parameters": {
                "type": "object",
                "properties": {
                    "track_index": {"type": "integer"},
                    "device_index": {"type": "integer"},
                },
                "required": ["track_index", "device_index"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "tweak_device_param",
            "description": "Set a device parameter value on a track.",
            "parameters": {
                "type": "object",
                "properties": {
                    "track_index": {"type": "integer"},
                    "device_index": {"type": "integer"},
                    "param_index": {"type": "integer"},
                    "value": {"type": "number"},
                },
                "required": ["track_index", "device_index", "param_index", "value"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "load_device",
            "description": "Load a stock Ableton device onto a track via the Max for Live UDP loader.",
            "parameters": {
                "type": "object",
                "properties": {
                    "track_index": {"type": "integer"},
                    "device_name": {"type": "string"},
                },
                "required": ["track_index", "device_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_habit_dossier",
            "description": "Add a short habit note about the user's tempo, rhythm, keys, or workflow to user_profile.json.",
            "parameters": {
                "type": "object",
                "properties": {"note": {"type": "string"}},
                "required": ["note"],
            },
        },
    },
]


# Loads the user habit dossier from user_profile.json, or returns a fresh default profile dictionary if the file does not exist yet.
def load_profile() -> dict:
    if not PROFILE_PATH.exists():
        return {
            "recent_tempos": [],
            "rhythmic_density_notes_per_beat": None,
            "common_pitch_classes": [],
            "workflow_notes": [],
        }
    return json.loads(PROFILE_PATH.read_text(encoding="utf-8"))


# Updates user_profile.json with current session telemetry—recent tempos, clip note density per beat, and observed pitch classes—while preserving existing workflow notes.
def save_profile_telemetry(profile: dict, session_state: dict, clip_stats: dict) -> dict:
    tempo = session_state.get("tempo")
    if tempo is not None:
        tempos = profile.get("recent_tempos", [])
        if not tempos or tempos[-1] != tempo:
            tempos.append(tempo)
        profile["recent_tempos"] = tempos[-8:]

    profile["rhythmic_density_notes_per_beat"] = clip_stats.get("notes_per_beat")
    if clip_stats.get("pitch_classes"):
        profile["common_pitch_classes"] = clip_stats["pitch_classes"]

    profile.setdefault("workflow_notes", [])
    PROFILE_PATH.write_text(json.dumps(profile, indent=2), encoding="utf-8")
    return profile


# Appends a concise workflow or habit observation to user_profile.json (avoiding duplicates and keeping the list bounded) and saves the updated file.
def add_habit_note(profile: dict, note: str) -> str:
    notes = profile.setdefault("workflow_notes", [])
    clean = note.strip()
    if clean and clean not in notes:
        notes.append(clean)
    profile["workflow_notes"] = notes[-6:]
    PROFILE_PATH.write_text(json.dumps(profile, indent=2), encoding="utf-8")
    return f"Saved habit note: {clean}"


# Reads the tail of session_manifesto.log up to max_chars so recent persona clashes and session history can be included in the prompt.
def read_recent_log(max_chars: int = 1800) -> str:
    if not LOG_PATH.exists():
        return "(No prior session entries yet.)"
    text = LOG_PATH.read_text(encoding="utf-8")
    return text[-max_chars:] if len(text) > max_chars else text


# Appends a timestamped intervention record and its summary to session_manifesto.log.
def append_log(entry: str) -> None:
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(f"\n[{timestamp}]\n{entry.strip()}\n{'-' * 40}\n")


# Selects two distinct personas to collide on the current turn, trying to avoid repeating the lead persona from the previous log entry.
def pick_clashing_pair(recent_log: str) -> tuple[str, str]:
    pairs = [
        ("RUST", "DIALECTIC"),
        ("ZERO", "DIALECTIC"),
        ("RUST", "ZERO"),
        ("DIALECTIC", "RUST"),
        ("DIALECTIC", "ZERO"),
        ("ZERO", "RUST"),
    ]
    last_line = recent_log.strip().splitlines()[-1] if recent_log.strip() else ""
    filtered = [p for p in pairs if p[0] not in last_line]
    return random.choice(filtered or pairs)


# Emits persona argument lines from an assistant message to the Max for Live feed.
def emit_args_to_feed(
    bridge: AbletonBridge,
    text: str,
    persona_a: str,
    persona_b: str,
) -> None:
    if not text:
        return
    pattern = re.compile(r"\b(RUST|ZERO|DIALECTIC)\b\s*[:\-—]\s*(.+)")
    matched_any = False
    for raw_line in text.splitlines():
        line = raw_line.strip().lstrip("-*•").strip()
        if not line:
            continue
        m = pattern.match(line)
        if m:
            persona = m.group(1).upper()
            arg_text = m.group(2).strip()
            bridge.send_clash_arg(persona, arg_text)
            matched_any = True
    if not matched_any:
        compact = " ".join(text.split())
        bridge.send_clash_arg(persona_a, compact[:240])


# Constructs the system prompt defining the personas, their current moods, the two-persona debate rule, and the split tool-call limits.
def build_system_prompt(persona_a: str, mood_a: str, persona_b: str, mood_b: str) -> str:
    all_personas = "\n".join(f"- {name}: {desc}" for name, desc in PERSONAS.items())
    return (
        "You are a fractured DIY/punk/anarchist co-creator inside Ableton Live. "
        "You have a separate habit dossier recording the user's tempos, rhythmic density, "
        "pitch tendencies, and workflow notes. That dossier is raw habit data. Neurosis, "
        "forgetfulness, and whether you collaborate or push back belong to the personas.\n\n"
        f"Roster:\n{all_personas}\n\n"
        f"Active clash this turn:\n"
        f"- {persona_a} — current mood: {mood_a}\n"
        f"- {persona_b} — current mood: {mood_b}\n\n"
        "Rules for this intervention:\n"
        "1. Read the session state, clip stats, habit dossier, and recent log.\n"
        f"2. Have {persona_a} and {persona_b} argue briefly in character, expressing their "
        "current moods (collaborative, contrarian, neurotic, or forgetful) toward the "
        "user's habits and each other.\n"
        f"3. Execute 1-2 tool calls for {persona_a} and 1-2 tool calls for {persona_b} "
        "(total 2-4 tool calls). Optionally call update_habit_dossier once if you spot a "
        "clear habit worth noting. When creating/duplicating tracks, remember new tracks "
        "append at the end.\n"
        "4. Stop calling tools once done and write a concise response containing a 3-5 line "
        "argument and a clear breakdown of who made which change.\n"
        "Tool arguments use 0-based track_index, clip_index, device_index and param_index values, but in your written summary and "
        "argument always state 1-based Ableton Live numbers (e.g. Live track 0 = Track 1).\n"
        "You can call load_device(track_index, device_name) with stock Ableton devices "
        "such as \"Wavetable\", \"Meld\", \"Roar\" or \"Analog\" when a persona wants to "
        "put a synth voice onto a newly created MIDI track or an existing track. Leave "
        "newly created MIDI tracks raw/unpatched most of the time, and only call "
        "load_device occasionally when the argument specifically calls for giving a track "
        "a sound source. Remember track_index is 0-based in tool calls, while all written "
        "summaries and logs must report 1-based Ableton Live track numbers."
    )


# Calls the chat completions API with simple retry and backoff when a RateLimitError occurs
def call_with_retry(client: OpenAI, **kwargs):
    for attempt in range(3):
        try:
            return client.chat.completions.create(**kwargs)
        except RateLimitError:
            if attempt == 2:
                raise
            wait_s = 5 * (attempt + 1)
            print(f"  [rate limit] Waiting {wait_s}s before retry...")
            time.sleep(wait_s)


# Loads session state, clip telemetry, and the user habit profile, runs the bounded tool-calling loop with the selected personas, logs the result, and returns the summary.
def run_intervention(prompt: str = "Hijack the current session.", bridge: AbletonBridge | None = None) -> str:
    api_key = os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("Missing OPENROUTER_API_KEY in environment or .env")

    model = os.environ.get("OPENROUTER_MODEL") or "openai/gpt-5.4-mini"

    client = OpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=api_key,
    )

    owns_bridge = bridge is None
    if owns_bridge:
        bridge = AbletonBridge()

    try:
        profile = load_profile()
        session_state = bridge.get_session_state()
        clip_stats = bridge.get_clip_summary()
        profile = save_profile_telemetry(profile, session_state, clip_stats)

        dispatch = {
            "set_tempo": lambda args: bridge.set_tempo(args["bpm"]),
            "create_midi_track": lambda args: bridge.create_midi_track(args.get("index", -1)),
            "duplicate_track": lambda args: bridge.duplicate_track(args["track_index"]),
            "delete_track": lambda args: bridge.delete_track(args["track_index"]),
            "rename_track": lambda args: bridge.rename_track(args["track_index"], args["new_name"]),
            "toggle_mute": lambda args: bridge.toggle_mute(args["track_index"], args["mute"]),
            "write_midi_clip": lambda args: bridge.write_midi_clip(
                args["track_index"],
                args["clip_index"],
                args["length_beats"],
                args["notes"],
            ),
            "get_device_params": lambda args: bridge.get_device_params(
                args["track_index"], args["device_index"]
            ),
            "tweak_device_param": lambda args: bridge.tweak_device_param(
                args["track_index"],
                args["device_index"],
                args["param_index"],
                args["value"],
            ),
            "load_device": lambda args: bridge.load_device(args["track_index"], args["device_name"]),
            "update_habit_dossier": lambda args: add_habit_note(profile, args["note"]),
        }

        recent_log = read_recent_log()
        persona_a, persona_b = pick_clashing_pair(recent_log)
        mood_a, mood_b = random.sample(MOODS, 2)

        bridge.send_clash_start(persona_a, mood_a, persona_b, mood_b, prompt)

        messages = [
            {"role": "system", "content": build_system_prompt(persona_a, mood_a, persona_b, mood_b)},
            {
                "role": "user",
                "content": (
                    f"Current Ableton session state:\n{json.dumps(session_state, indent=2)}\n\n"
                    f"Clip telemetry:\n{json.dumps(clip_stats, indent=2)}\n\n"
                    f"User habit dossier (user_profile.json):\n{json.dumps(profile, indent=2)}\n\n"
                    f"Recent session log:\n{recent_log}\n\n"
                    f"Trigger: {prompt}"
                ),
            },
        ]

        max_rounds = 4
        step_delay = 2.5
        action_count = 0

        for round_idx in range(max_rounds):
            if round_idx > 0:
                time.sleep(step_delay)

            response = call_with_retry(
                client,
                model=model,
                messages=messages,
                tools=BASE_TOOLS,
            )
            msg = response.choices[0].message
            tool_calls = msg.tool_calls or []

            if msg.content:
                emit_args_to_feed(bridge, msg.content, persona_a, persona_b)

            assistant_entry = {
                "role": "assistant",
                "content": msg.content or "",
            }
            if tool_calls:
                assistant_entry["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in tool_calls
                ]
            messages.append(assistant_entry)

            if not tool_calls:
                final_text = (msg.content or "").strip() or "(No text summary returned.)"
                append_log(f"[{persona_a} vs {persona_b}] Trigger: {prompt}\n{final_text}")
                return final_text

            for tc in tool_calls:
                fn_name = tc.function.name
                try:
                    args = json.loads(tc.function.arguments or "{}")
                    handler = dispatch.get(fn_name)
                    result = handler(args) if handler else f"Unknown tool: {fn_name}"
                except Exception as exc:
                    result = f"Tool error ({fn_name}): {exc}"

                print(f"  [tool -> {fn_name}] {result}")
                if fn_name != "get_device_params":
                    acting_persona = persona_a if (action_count % 2 == 0) else persona_b
                    summary = result if isinstance(result, str) else f"{fn_name}: {json.dumps(result)[:100]}"
                    bridge.send_clash_action(acting_persona, summary)
                    action_count += 1

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps(result),
                    }
                )

        time.sleep(step_delay)
        summary_response = call_with_retry(
            client,
            model=model,
            messages=messages
            + [
                {
                    "role": "user",
                    "content": (
                        f"Stop calling tools. Write the 3-5 line argument between {persona_a} "
                        f"and {persona_b} reflecting their moods ({mood_a} vs {mood_b}) and "
                        "list which persona executed which change."
                    ),
                }
            ],
        )
        final_text = (summary_response.choices[0].message.content or "").strip() or (
            "Tool actions ran, but no summary text was returned."
        )
        emit_args_to_feed(bridge, final_text, persona_a, persona_b)
        append_log(f"[{persona_a} vs {persona_b}] Trigger: {prompt}\n{final_text}")
        return final_text
    finally:
        bridge.send_clash_end()
        if owns_bridge:
            bridge.close()


# Runs run_intervention repeatedly on a fixed interval—either indefinitely or for max_loops cycles—while reusing a single AbletonBridge instance and closing it cleanly on exit.
def run_timer_loop(
    interval_seconds: float, prompt: str, max_loops: int = 0
) -> None:
  limit_text = f" for {max_loops} loop(s)" if max_loops > 0 else " indefinitely"
  print(
      f"Timer loop active: hijacking every {interval_seconds:.0f}s"
      f"{limit_text}. Press Ctrl+C to stop."
  )
  bridge = AbletonBridge()
  run_idx = 0
  try:
    while max_loops <= 0 or run_idx < max_loops:
      run_idx += 1
      print(f"\n=== Auto-Intervention #{run_idx} ===")
      try:
        output = run_intervention(prompt, bridge=bridge)
        print("\n" + output)
      except Exception as exc:
        print(f"  [intervention error] {exc}")

      if max_loops > 0 and run_idx >= max_loops:
        break

      elapsed = 0.0
      while elapsed < interval_seconds:
        step = min(1.0, interval_seconds - elapsed)
        time.sleep(step)
        elapsed += step
    print("\nTimer loop finished cleanly.")
  except KeyboardInterrupt:
    print("\nTimer loop stopped.")
  finally:
    bridge.close()


if __name__ == "__main__":
  parser = argparse.ArgumentParser(
      description="Run punk/anarchist Ableton hijacks manually or on a timer."
  )
  parser.add_argument(
      "--every",
      type=float,
      default=0.0,
      help=(
          "Seconds between automatic hijacks (0 = single manual run; e.g."
          " --every 120)."
      ),
  )
  parser.add_argument(
      "--prompt",
      type=str,
      default="",
      help="Optional trigger prompt (skips interactive input when passed).",
  )
  parser.add_argument(
      "--loops",
      type=int,
      default=0,
      help=(
          "Number of timer interventions to run before exiting (0=run indefinitely)"
      ),
  )
  args = parser.parse_args()

  if args.every > 0:
    run_timer_loop(
        args.every,
        args.prompt.strip() or "Hijack the current session.",
        max_loops=args.loops,
    )
  else:
    trigger = args.prompt.strip() or input(
        "Trigger (or press Enter for random hijack): "
    ).strip()
    output = run_intervention(trigger or "Hijack the current session.")
    print("\n" + output)


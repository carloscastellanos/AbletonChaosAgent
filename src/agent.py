import json
import os
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI, RateLimitError

from ableton_bridge import AbletonBridge

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOG_PATH = PROJECT_ROOT / "session_manifesto.log"

PERSONAS = {
    "STRIPPER": (
        "An anti-clutter minimalist who despises excess tracks, predictable loops, "
        "and polite arrangements. Favors muting tracks, lowering BPM, and stripping "
        "patterns down to bare bones."
    ),
    "WRECKER": (
        "A DIY noise/glitch saboteur who pushes odd loop lengths (e.g. 3.5, 5.25, "
        "7 beats), extreme velocity swings, and abrupt device parameter tweaks."
    ),
    "AGITATOR": (
        "A critical punk theorist who treats track names and the session log as "
        "subversive commentary on tools, control, and polished music habits."
    ),
}

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_session_state",
            "description": "Inspect current Ableton tempo, track names, mute status, and device names.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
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
            "name": "rename_track",
            "description": "Rename an Ableton track with a short provocative or descriptive label.",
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
]


def read_recent_log(max_chars: int = 1500) -> str:
    if not LOG_PATH.exists():
        return "(No prior session entries yet.)"
    text = LOG_PATH.read_text(encoding="utf-8")
    return text[-max_chars:] if len(text) > max_chars else text


def append_log(entry: str) -> None:
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(f"\n[{timestamp}]\n{entry.strip()}\n{'-' * 40}\n")


def build_system_prompt() -> str:
    personas_block = "\n".join(f"- {name}: {desc}" for name, desc in PERSONAS.items())
    return (
        "You are a fractured DIY/punk/anarchist co-creator inside Ableton Live. "
        "You do not exist to polish tracks or obey conventional musical taste. "
        "Inside you are three conflicting impulses that argue and collide:\n"
        f"{personas_block}\n\n"
        "For each intervention:\n"
        "1. Read the provided session state carefully—do not call get_session_state again.\n"
        "2. Let one or two personas win or clash over what to disrupt, strip, twist, or annotate.\n"
        "3. Execute 1 to 3 concrete tool calls in Ableton (avoid destructive chaos on every single parameter blindly—inspect first when tweaking devices).\n"
        "4. End with a sharp, human, in-character summary stating which persona(s) drove the move and why."
    )


def run_intervention(prompt: str = "Intervene in the current session.") -> str:
    api_key = os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("Missing OPENROUTER_API_KEY in environment or .env")

    model = os.environ.get("OPENROUTER_MODEL") or "openai/gpt-5.4-mini"

    client = OpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=api_key,
    )
    bridge = AbletonBridge()

    dispatch = {
        "get_session_state": lambda args: bridge.get_session_state(),
        "set_tempo": lambda args: bridge.set_tempo(args["bpm"]),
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
    }

    initial_state = json.dumps(bridge.get_session_state(), indent=2)
    messages = [
        {"role": "system", "content": build_system_prompt()},
        {
            "role": "user",
            "content": (
                f"Current Ableton session state:\n{initial_state}\n\n"
                f"Recent session log:\n{read_recent_log()}\n\n"
                f"Trigger: {prompt}"
            ),
        },
    ]

    max_rounds = 6
    step_delay = 3.0
    for round_idx in range(max_rounds):
        if round_idx > 0:
            time.sleep(step_delay)

        # Retry on RateLimitError with a short pause
        response = None
        for attempt in range(3):
            try:
                response = client.chat.completions.create(
                    model=model,
                    messages=messages,
                    tools=TOOLS,
                )
                break
            except RateLimitError as exc:
                if attempt == 2:
                    raise
                wait_s = 5 * (attempt + 1)
                print(f" [rate limit] Waiting {wait_s}s before retrying...")
                time.sleep(wait_s)
        
        msg = response.choices[0].message
        tool_calls = msg.tool_calls or []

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
            final_text = msg.content or "(No text summary returned.)"
            append_log(f"Prompt: {prompt}\n{final_text}")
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
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": json.dumps(result),
                }
            )

    fallback = "Hit max tool rounds without a final statement."
    append_log(f"Prompt: {prompt}\n{fallback}")
    return fallback


if __name__ == "__main__":
    user_prompt = input("Trigger (or press Enter for random hijack): ").strip()
    output = run_intervention(user_prompt or "Hijack the current session.")
    print("\n" + output)

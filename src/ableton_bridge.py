import threading
import time
from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_server import ThreadingOSCUDPServer
from pythonosc.udp_client import SimpleUDPClient


class AbletonBridge:

  # Sets up the OSC client, Max for Live UDP client, and UDP listener server/thread.
  def __init__(
      self,
      host="127.0.0.1",
      send_port=11000,
      recv_port=11001,
      m4l_host="127.0.0.1",
      m4l_port=11005,
  ):
    self.client = SimpleUDPClient(host, send_port)
    self.m4l_client = SimpleUDPClient(m4l_host, m4l_port)
    self._responses = {}
    self._events = {}
    self._lock = threading.Lock()

    dispatcher = Dispatcher()
    dispatcher.set_default_handler(self._on_message)

    self.server = ThreadingOSCUDPServer((host, recv_port), dispatcher)
    threading.Thread(target=self.server.serve_forever, daemon=True).start()

  # OSC server callback that receives incoming reply messages from AbletonOSC and stores or dispatches them for pending queries.
  def _on_message(self, address, *args):
    with self._lock:
      self._responses[address] = args
      if address in self._events:
        self._events[address].set()

  # Sends an OSC message to Ableton and waits for the matching reply payload from the listener.
  def query(self, address, args=None, timeout=1.0):
    """Send an OSC query and wait briefly for AbletonOSC's reply on the same address."""
    args = args or []
    event = threading.Event()
    with self._lock:
      self._events[address] = event
      self._responses.pop(address, None)

    self.client.send_message(address, args)
    if event.wait(timeout):
      with self._lock:
        return self._responses.get(address)
    return None

  # --- Persona Feed Emitters (Max for Live) ---
  def send_clash_start(
      self,
      persona_a: str,
      mood_a: str,
      persona_b: str,
      mood_b: str,
      trigger: str = "manual",
  ):
    trig = " ".join(str(trigger).split())[:80]
    self.m4l_client.send_message(
        "/clash_start",
        [str(persona_a), str(mood_a), str(persona_b), str(mood_b), trig],
    )

  def send_clash_arg(self, persona: str, text: str):
    cleaned = " ".join(str(text).split())[:240]
    if cleaned:
      self.m4l_client.send_message("/clash_arg", [str(persona), cleaned])

  def send_clash_action(self, persona: str, summary: str):
    cleaned = " ".join(str(summary).split())[:140]
    if cleaned:
      self.m4l_client.send_message("/clash_action", [str(persona), cleaned])

  def send_clash_end(self):
    self.m4l_client.send_message("/clash_end", [])

  # --- Inspection ---
  # Reads the current tempo, track names, mute states, and device names from the Live set.
  def get_session_state(self):
    tempo_res = self.query("/live/song/get/tempo")
    num_tracks_res = self.query("/live/song/get/num_tracks")

    tempo = round(tempo_res[0], 2) if tempo_res else None
    num_tracks = num_tracks_res[0] if num_tracks_res else 0

    tracks = []
    for i in range(num_tracks):
      name_res = self.query("/live/track/get/name", [i])
      mute_res = self.query("/live/track/get/mute", [i])
      dev_res = self.query("/live/track/get/devices/name", [i])

      tracks.append({
          "index": i,
          "name": name_res[1] if name_res and len(name_res) > 1 else f"Track {i}",
          "muted": bool(mute_res[1]) if mute_res and len(mute_res) > 1 else False,
          "devices": list(dev_res[1:]) if dev_res and len(dev_res) > 1 else [],
      })

    return {"tempo": tempo, "tracks": tracks}

  # --- Interventions ---
  # Sets the Ableton song tempo in BPM.
  def set_tempo(self, bpm: float):
    bpm = max(20.0, min(300.0, float(bpm)))
    self.client.send_message("/live/song/set/tempo", [bpm])
    return f"Tempo set to {bpm} BPM"

  # Renames a track by index to a new string label
  def rename_track(self, track_index: int, new_name: str):
    self.client.send_message("/live/track/set/name", [int(track_index), str(new_name)])
    return f"Live track {int(track_index) + 1} renamed to '{new_name}'"

  # Mutes or unmutes a track by index.
  def toggle_mute(self, track_index: int, mute: bool):
    self.client.send_message("/live/track/set/mute", [int(track_index), int(bool(mute))])
    return f"Live track {int(track_index) + 1} mute={bool(mute)}"

  # Creates or overwrites a MIDI clip with a given beat length and list of notes.
  def write_midi_clip(self, track_index: int, clip_index: int, length_beats: float, notes: list):
    """
        notes: list of dicts -> {"pitch": 60, "start": 0.0, "duration": 0.25, "velocity": 100}
        Creates the clip if slot is empty, clears existing notes, and writes new ones.
        """
    t_idx, c_idx = int(track_index), int(clip_index)
    length_beats = float(length_beats)

    has_clip = self.query("/live/clip_slot/get/has_clip", [t_idx, c_idx])
    if not has_clip or not has_clip[2]:
      self.client.send_message("/live/clip_slot/create_clip", [t_idx, c_idx, length_beats])
      time.sleep(0.1)
    else:
      self.client.send_message("/live/clip/set/loop_end", [t_idx, c_idx, length_beats])
      self.client.send_message("/live/clip/remove/notes", [t_idx, c_idx])
      time.sleep(0.05)

    # AbletonOSC add/notes expects: track_id, clip_id, pitch, start_time, duration, velocity, mute
    flat_notes: list[float] = [t_idx, c_idx]
    for n in notes:
      flat_notes.extend([
        int(n["pitch"]),
        float(n["start"]),
        float(n["duration"]),
        int(n.get("velocity", 100)),
        0,  # mute = False
      ])

    if len(flat_notes) > 2:
      self.client.send_message("/live/clip/add/notes", flat_notes)

    return f"Wrote {len(notes)} notes into Live track {int(t_idx) + 1}, Clip {(c_idx) + 1} (length: {length_beats} beats)"

  # Lists parameter indices, names, current values, and min/max ranges for a device on a track.
  def get_device_params(self, track_index: int, device_index: int):
    names = self.query("/live/device/get/parameters/name", [int(track_index), int(device_index)])
    values = self.query("/live/device/get/parameters/value", [int(track_index), int(device_index)])
    mins = self.query("/live/device/get/parameters/min", [int(track_index), int(device_index)])
    maxs = self.query("/live/device/get/parameters/max", [int(track_index), int(device_index)])

    if not names or not values:
      return []

    params = []
    # First 2 elements in AbletonOSC device responses are track_id, device_id
    for idx, (name, val, mn, mx) in enumerate(zip(names[2:], values[2:], mins[2:], maxs[2:])):
      params.append({
          "param_index": idx,
          "name": name,
          "value": round(val, 3),
          "min": round(mn, 3),
          "max": round(mx, 3),
      })
    return params

  # Sets a specific parameter value on a device.
  def tweak_device_param(self, track_index: int, device_index: int, param_index: int, value: float):
    self.client.send_message(
        "/live/device/set/parameter/value",
        [int(track_index), int(device_index), int(param_index), float(value)],
    )
    return f"Set Live track {int(track_index) + 1} Device {int(device_index) + 1} Param {int(param_index) + 1} -> {value}"

  # Creates a new MIDI track at the specified index (or -1 to append at the end).
  def create_midi_track(self, index: int = -1):
    self.client.send_message("/live/song/create_midi_track", [int(index)])
    time.sleep(0.15)
    return f"Created new MIDI track at Track {index + 1}"

  # Duplicates an existing track along with its devices.
  def duplicate_track(self, track_index: int):
    self.client.send_message("/live/song/duplicate_track", [int(track_index)])
    time.sleep(0.15)
    return f"Duplicated Live track {int(track_index) + 1}"

  # Deletes a track by index while protecting the last remaining track in the set.
  def delete_track(self, track_index: int):
    num_tracks_res = self.query("/live/song/get/num_tracks")
    num_tracks = num_tracks_res[0] if num_tracks_res else 0
    if num_tracks <= 1:
      return "Refused: cannot delete the last remaining track."
    self.client.send_message("/live/song/delete_track", [int(track_index)])
    time.sleep(0.15)
    return f"Deleted Live track {int(track_index) + 1}"

  # Scans active MIDI clips to summarize clip lengths, note density per beat, and used pitch classes
  def get_clip_summary(self, max_tracks: int = 8, max_slots: int = 4):
    """Gather light MIDI clip stats (lengths, note counts, pitch classes) for habit tracking."""
    num_tracks_res = self.query("/live/song/get/num_tracks")
    num_tracks = min(num_tracks_res[0] if num_tracks_res else 0, max_tracks)

    clips_found = []
    pitch_classes = set()
    total_notes = 0
    total_beats = 0.0

    for t_idx in range(num_tracks):
      for c_idx in range(max_slots):
        has_clip = self.query("/live/clip_slot/get/has_clip", [t_idx, c_idx])
        if not has_clip or len(has_clip) < 3 or not has_clip[2]:
          continue

        length_res = self.query("/live/clip/get/length", [t_idx, c_idx])
        notes_res = self.query("/live/clip/get/notes", [t_idx, c_idx])

        length = float(length_res[2]) if length_res and len(length_res) > 2 else 0.0
        # AbletonOSC /live/clip/get/notes returns [track, clip, num_notes, pitch, start, dur, vel, mute, ...]
        raw = list(notes_res[3:]) if notes_res and len(notes_res) > 3 else []
        note_count = 0
        for i in range(0, len(raw) - 4, 5):
          pitch = int(raw[i])
          mute = int(raw[i + 4])
          if not mute:
            note_count += 1
            pitch_classes.add(pitch % 12)

        total_notes += note_count
        total_beats += max(length, 0.0)
        clips_found.append({
            "track": t_idx,
            "slot": c_idx,
            "length_beats": round(length, 2),
            "notes": note_count,
        })

    note_names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    density = round(total_notes / total_beats, 2) if total_beats > 0 else 0.0

    return {
        "active_clips": clips_found[:12],
        "notes_per_beat": density,
        "pitch_classes": [note_names[p] for p in sorted(pitch_classes)],
    }

  # Loads a stock Ableton device onto a track via the shared Max for Live UDP client.
  def load_device(self, track_index: int, device_name: str):
    idx = int(track_index)
    self.m4l_client.send_message("/load_device", [idx, str(device_name)])
    time.sleep(0.25)
    return f"Requested '{device_name}' on Live track {idx + 1}"

  # Shuts down and closes the UDP listener server and Max for Live socket cleanly when finished.
  def close(self):
    m4l_sock = getattr(self.m4l_client, "_sock", None)
    if m4l_sock is not None:
      try:
        m4l_sock.close()
      except OSError:
        pass
    if hasattr(self, "server") and self.server:
      self.server.shutdown()
      self.server.server_close()

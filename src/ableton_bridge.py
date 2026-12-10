import threading
import time
from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_server import ThreadingOSCUDPServer
from pythonosc.udp_client import SimpleUDPClient


class AbletonBridge:

  def __init__(self, host="127.0.0.1", send_port=11000, recv_port=11001):
    self.client = SimpleUDPClient(host, send_port)
    self._responses = {}
    self._events = {}
    self._lock = threading.Lock()

    dispatcher = Dispatcher()
    dispatcher.set_default_handler(self._on_message)

    self.server = ThreadingOSCUDPServer((host, recv_port), dispatcher)
    threading.Thread(target=self.server.serve_forever, daemon=True).start()

  def _on_message(self, address, *args):
    with self._lock:
      self._responses[address] = args
      if address in self._events:
        self._events[address].set()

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

  # --- Inspection ---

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

  def set_tempo(self, bpm: float):
    bpm = max(20.0, min(300.0, float(bpm)))
    self.client.send_message("/live/song/set/tempo", [bpm])
    return f"Tempo set to {bpm} BPM"

  def rename_track(self, track_index: int, new_name: str):
    self.client.send_message("/live/track/set/name", [int(track_index), str(new_name)])
    return f"Track {track_index} renamed to '{new_name}'"

  def toggle_mute(self, track_index: int, mute: bool):
    self.client.send_message("/live/track/set/mute", [int(track_index), int(bool(mute))])
    return f"Track {track_index} mute={bool(mute)}"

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
    flat_notes = [t_idx, c_idx]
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

    return f"Wrote {len(notes)} notes into Track {t_idx}, Clip {c_idx} (length: {length_beats} beats)"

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

  def tweak_device_param(self, track_index: int, device_index: int, param_index: int, value: float):
    self.client.send_message(
        "/live/device/set/parameter/value",
        [int(track_index), int(device_index), int(param_index), float(value)],
    )
    return f"Set Track {track_index} Device {device_index} Param {param_index} -> {value}"

  def create_midi_track(self, index: int = -1):
    self.client.send_message("/live/song/create_midi_track", [int(index)])
    time.sleep(0.15)
    return f"Created new MIDI track at index {index}"

  def duplicate_track(self, track_index: int):
    self.client.send_message("/live/song/duplicate_track", [int(track_index)])
    time.sleep(0.15)
    return f"Duplicated track {track_index}"

  def delete_track(self, track_index: int):
    num_tracks_res = self.query("/live/song/get/num_tracks")
    num_tracks = num_tracks_res[0] if num_tracks_res else 0
    if num_tracks <= 1:
      return "Refused: cannot delete the last remaining track."
    self.client.send_message("/live/song/delete_track", [int(track_index)])
    time.sleep(0.15)
    return f"Deleted track {track_index}"



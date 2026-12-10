import threading
import time
from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_server import ThreadingOSCUDPServer
from pythonosc.udp_client import SimpleUDPClient

client = SimpleUDPClient("127.0.0.1", 11000)


def handle_tempo(address, *args):
  print(f"Current Ableton Tempo: {args[0]} BPM")


dispatcher = Dispatcher()
dispatcher.map("/live/song/get/tempo", handle_tempo)

server = ThreadingOSCUDPServer(("127.0.0.1", 11001), dispatcher)
threading.Thread(target=server.serve_forever, daemon=True).start()

client.send_message("/live/song/get/tempo", [])
time.sleep(0.5)

print("Nudging tempo to 93.5 BPM...")
client.send_message("/live/song/set/tempo", [93.5])

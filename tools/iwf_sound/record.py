"""record.py ROM OUT.wav SCRIPT.json : plays the bank in the emulator and records the console's sound.

SCRIPT is a list of [frame, what, ...]: ["song", n], ["sfx", id, pan], ["cmd", command, p0, p1],
["end"]. Frames count from the first frame of the first song. Prints the frame of
every event and the busiest DSP voices. Needs the lockstep emulator (vendor/machine.py).
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "vendor"))
import machine, mesen_runner as mr

rom, out, script = sys.argv[1], sys.argv[2], json.load(open(sys.argv[3]))
lib = mr._global_initialize(machine._default_core_path(), mr._DEFAULT_HOME_DIR, True)
W, DSP = machine.MemoryType.SnesWorkRam, machine.MemoryType.SpcDspRegisters
m = machine.Machine(rom)
first = script[0][2] if script[0][1] == "song" and script[0][0] == 0 else 1
ready = lambda k: k.read_byte(W, 0x208) == 1  # MAP: ok — the player ROM's own mailbox (player.asm)
m.run_until(ready, 900, "the first song")         # the ROM loads song 1 by itself
if first != 1:
    m.write_byte(W, 0x202, first)  # MAP: ok — the player ROM's own mailbox (player.asm)
    m.run_until(lambda k: not ready(k), 60, "the load")
    m.run_until(ready, 900, "the song asked for")
lib.WaveRecord(out.encode())
f, clip = 0, 0
for ev in script:
    if ev[0] > f:
        m.advance(ev[0] - f); f = ev[0]
    if ev[1] == "sfx":
        m.write_bytes(W, 0x200, bytes([ev[2], ev[3] if len(ev) > 3 else 255]))  # MAP: ok — the player ROM's own mailbox (player.asm)
    elif ev[1] == "song" and f:
        m.write_byte(W, 0x202, ev[2])  # MAP: ok — the player ROM's own mailbox (player.asm)
    elif ev[1] == "cmd":
        m.write_bytes(W, 0x203, bytes(ev[2:5]))  # MAP: ok — the player ROM's own mailbox (player.asm)
lib.WaveStop()
print("recorded", f, "frames")
m.close()

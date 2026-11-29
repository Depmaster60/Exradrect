"""Short original PCM cues played at the user's volume on Windows."""

from array import array
from functools import lru_cache
import io
import math
import threading
import wave
import winsound

_lock = threading.Lock()


@lru_cache(maxsize=64)
def sample(pack, volume, category):
    base = {"soft": 440, "glass": 720, "pulse": 320}[pack]
    freq = base * {"interface": 1, "feedback": 1.25, "events": 1.5, "error": 0.75}[category]
    duration = 0.08 if category == "interface" else 0.16
    rate = 22050
    frames = int(rate * duration)
    pcm = array("h")
    for i in range(frames):
        t = i / rate
        envelope = min(1, t / 0.008) * math.exp(-3 * t / duration) * min(1, (frames - i) / (rate * 0.012))
        tone = math.sin(2 * math.pi * freq * t)
        if pack == "glass":
            tone += 0.3 * math.sin(2 * math.pi * freq * 2 * t)
        pcm.append(round(13500 * volume / 100 * envelope * tone))
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        wav.writeframes(pcm.tobytes())
    return output.getvalue()


def play(options, category, *, preview=False):
    flag = "feedback" if category == "error" else category
    if not options.volume or (not preview and (not options.sounds or not getattr(options, "sound_" + flag))):
        return
    if not _lock.acquire(blocking=False):
        return

    def sound():
        try:
            winsound.PlaySound(
                sample(options.sound_pack, options.volume, category),
                winsound.SND_MEMORY | winsound.SND_NODEFAULT,
            )
        except RuntimeError:
            pass
        finally:
            _lock.release()

    threading.Thread(target=sound, daemon=True, name="ui-audio").start()

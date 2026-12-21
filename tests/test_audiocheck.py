#!/usr/bin/env python3
"""Tests the audiobook check (kit-author audiocheck, kit_audiocheck, 1.8.42) against ACX's audio requirements, with
audio made here: WAVs written with the standard library (levels, room tone, gaps, digital silence, 16- and 24-bit,
mono and stereo) and MP3s built from frame headers (bit rate, constant or variable, sample rate, the encoder's
Xing or Info tag, an ID3 tag, length, the retail sample). The standard-library measurement and numpy's (when it's
installed) agree. With ffmpeg installed, real MP3s are made and decoded too. Nothing outside a throwaway folder.
  python3 tests/test_audiocheck.py
"""
import json
import math
import os
import pathlib
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import wave

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "shared"))
import kit_audiocheck as ac  # noqa: E402

AUTHOR = REPO / "shared/bin/kit-author"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[-700:]}"))
    if not cond:
        fails.append(what)


tmp = pathlib.Path(tempfile.mkdtemp()).resolve()


def make_wav(name, rate=44100, ch=1, head=2.0, body=12.0, tail=3.0, speech_db=-20.0, noise_db=-70.0, clip=None,
             gap=None, zeros_head=0.0, width=2, seed=1, folder=None):
    """A sine "voice" between stretches of uniform noise "room tone", at the levels asked for."""
    rnd = random.Random(seed)
    full = 2 ** (8 * width - 1) - 1
    na = 10 ** (noise_db / 20) * full * math.sqrt(3)
    sa = 10 ** (speech_db / 20) * full * math.sqrt(2)
    out = bytearray()
    for i in range(int((zeros_head + head + body + tail) * rate)):
        t = i / rate
        tb = t - zeros_head - head
        if t < zeros_head:
            v = 0.0
        elif 0 <= tb < body and not (gap and gap[0] <= tb < gap[0] + gap[1]):
            v = sa * math.sin(2 * math.pi * 220 * t) + rnd.uniform(-na, na)
        else:
            v = rnd.uniform(-na, na)
        if clip:
            v = max(-clip * full, min(clip * full, v))
        v = int(max(-full - 1, min(full, round(v))))
        packed = struct.pack("<h", v) if width == 2 else struct.pack("<i", v)[:3]
        out += packed * ch
    path = (folder or tmp) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    w = wave.open(str(path), "wb")
    w.setnchannels(ch)
    w.setsampwidth(width)
    w.setframerate(rate)
    w.writeframes(bytes(out))
    w.close()
    return path


V1 = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)
V2 = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)
RATES = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}


def frame(kbps=192, rate=44100, mono=True, version=3, body=b""):
    bi = (V1 if version == 3 else V2).index(kbps)
    ri = RATES[version].index(rate)
    head = bytes([0xFF, 0xE0 | (version << 3) | (1 << 1) | 1, (bi << 4) | (ri << 2), (3 << 6) if mono else 0])
    length = (144 if version == 3 else 72) * kbps * 1000 // rate
    return head + body + bytes(length - 4 - len(body))


def make_mp3(name, frames, tag=None, id3=False, folder=None, **kw):
    data = bytearray()
    if id3:
        data += b"ID3\x03\x00\x00" + bytes([0, 0, 1, 0]) + bytes(128)      # a 128-byte ID3v2 tag
    if tag:
        data += frame(body=bytes(17) + tag.encode(), **kw)
    one = frame(**kw)
    data += one * frames
    path = (folder or tmp) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(data))
    return path


def finding(rec, check, level=None):
    return [f for f in rec["findings"] if f["check"] == check and (level is None or f["level"] == level)]


# ---- levels from WAVs ------------------------------------------------------------------------------------------
os.environ["KIT_AUDIO_DECODER"] = "none"
good = make_wav("01 Chapter One.wav")
r = ac.check_file(good, None)
ok(-22.5 < r["rms_db"] < -20.5 and r["peak_db"] < -3 and -72 < r["noise_db"] < -68,
   "a WAV's RMS, peak, and noise floor are measured", r)
ok(abs(r["head_s"] - 2.0) < 0.11 and abs(r["tail_s"] - 3.0) < 0.11 and not r["gaps"], "and its room tone", r)
ok(not [f for f in r["findings"] if f["level"] != "NOTE"] and finding(r, "format", "NOTE"),
   "a WAV master in range: only the note that ACX takes MP3", r["findings"])

os.environ["KIT_AUDIO_PURE"] = "1"
pure = ac.check_file(good, None)
os.environ.pop("KIT_AUDIO_PURE")
ok(all(pure[k] == r[k] for k in ("rms_db", "peak_db", "noise_db", "head_s", "tail_s")),
   "the standard library and numpy (when it's there) give the same numbers", (pure, r))
w24 = ac.check_file(make_wav("w24.wav", width=3), None)
ok(abs(w24["rms_db"] - r["rms_db"]) < 0.05 and abs(w24["noise_db"] - r["noise_db"]) < 0.3,
   "a 24-bit WAV reads the same", w24)
st = ac.check_file(make_wav("st.wav", ch=2), None)
ok(st["channels"] == "stereo" and abs(st["rms_db"] - r["rms_db"]) < 0.05, "and a stereo one", st)

quiet = ac.check_file(make_wav("quiet.wav", speech_db=-28), None)
ok(finding(quiet, "rms", "FAIL") and "too quiet" in finding(quiet, "rms")[0]["text"], "RMS under -23 dB fails",
   quiet["findings"])
loud = ac.check_file(make_wav("loud.wav", speech_db=-14), None)
ok(finding(loud, "rms", "FAIL") and "too loud" in finding(loud, "rms")[0]["text"], "RMS over -18 dB fails",
   loud["findings"])
peaky = ac.check_file(make_wav("peaky.wav", speech_db=-19.5, clip=None, seed=2, body=6.0, head=1.5, tail=1.5), None)
hot = make_wav("hot.wav", speech_db=-20)
with wave.open(str(hot), "rb") as w:
    params, data = w.getparams(), bytearray(w.readframes(w.getnframes()))
data[44100 * 4:44100 * 4 + 2] = struct.pack("<h", 32000)          # one sample at -0.2 dB
with wave.open(str(hot), "wb") as w:
    w.setparams(params)
    w.writeframes(bytes(data))
hot = ac.check_file(hot, None)
ok(finding(hot, "peak", "FAIL") and not finding(peaky, "peak"), "a peak at -3 dB or more fails", hot["findings"])
noisy = ac.check_file(make_wav("noisy.wav", noise_db=-52), None)
ok(finding(noisy, "noise", "FAIL"), "a noise floor at -60 dB or more fails", noisy["findings"])
gap = ac.check_file(make_wav("gap.wav", body=16.0, gap=(5.0, 6.0)), None)
ok(finding(gap, "gaps", "WARN") and "6.0 s at 0:07" in finding(gap, "gaps")[0]["text"],
   "a quiet stretch over 5 seconds inside the file: listen there, with its time", gap["findings"])
short = ac.check_file(make_wav("short.wav", head=0.4), None)
ok(finding(short, "room-tone", "WARN") and "head" in finding(short, "room-tone")[0]["text"],
   "under a second of room tone at the head: a warning (ACX recommends 1 to 5)", short["findings"])
longtail = ac.check_file(make_wav("longtail.wav", tail=6.5), None)
ok(finding(longtail, "spacing", "FAIL") and "tail" in finding(longtail, "spacing")[0]["text"],
   "over 5 seconds at the tail fails", longtail["findings"])
dead = ac.check_file(make_wav("dead.wav", zeros_head=1.2, head=0.0), None)
ok(finding(dead, "digital-silence", "WARN"), "digital silence at the head is called out", dead["findings"])

# ---- MP3 frames -------------------------------------------------------------------------------------------------
cbr = make_mp3("02 Chapter Two.mp3", 400, tag="Info", id3=True)
info = ac.mp3_info(cbr)
ok(info["cbr"] and info["kbps"] == 192 and info["rate"] == 44100 and info["channels"] == ["mono"] and
   abs(info["seconds"] - 400 * 1152 / 44100) < 0.01 and info["tag"] == "Info",
   "an MP3's frames: 192 kbps, constant, 44.1 kHz, mono, its length; the ID3 tag and the Info frame skipped", info)
rec = ac.check_file(cbr, None)
ok(not [f for f in rec["findings"] if f["level"] == "FAIL"] and rec["skipped"] and
   "nothing here to decode" in rec["skipped"][0], "with no decoder, the encoding is checked and the levels skipped",
   rec)
low = ac.check_file(make_mp3("low.mp3", 50, kbps=128), None)
ok(finding(low, "bitrate", "FAIL") and "128 kbps" in finding(low, "bitrate")[0]["text"], "128 kbps fails",
   low["findings"])
mixed = tmp / "vbr.mp3"
mixed.write_bytes(frame(kbps=192) * 30 + frame(kbps=256) * 30 + frame(kbps=160) * 30)
vbr = ac.check_file(mixed, None)
ok(finding(vbr, "cbr", "FAIL") and "variable" in finding(vbr, "cbr")[0]["text"],
   "frames at more than one bit rate: variable, and it fails", vbr["findings"])
xing = ac.check_file(make_mp3("xing.mp3", 40, tag="Xing"), None)
ok(finding(xing, "cbr", "FAIL") and "Xing" in finding(xing, "cbr")[0]["text"], "the encoder's Xing tag says VBR",
   xing["findings"])
hz48 = ac.check_file(make_mp3("hz48.mp3", 40, rate=48000), None)
ok(finding(hz48, "rate", "FAIL"), "48 kHz fails (ACX takes 44.1 kHz)", hz48["findings"])
notmp3 = tmp / "notmp3.mp3"
notmp3.write_bytes(b"this is not audio" * 100)
bad = ac.check_file(notmp3, None)
ok(finding(bad, "format", "FAIL"), "a file with no MP3 frames fails", bad["findings"])
longmp3 = ac.check_file(make_mp3("long.mp3", 105000, kbps=8, rate=8000, version=0), None)
ok(finding(longmp3, "length", "FAIL") and "2:06:00" in finding(longmp3, "length")[0]["text"],
   "a file over 120 minutes fails", longmp3["findings"])
sample = ac.check_file(make_mp3("Retail Sample.mp3", 12500), None)
ok(finding(sample, "sample", "FAIL"), "a retail sample over 5 minutes fails", sample["findings"])
odd = ac.check_file(make_mp3("Capítulo 3.mp3", 40), None)
ok(finding(odd, "name", "WARN"), "a name with characters outside US letters and digits is flagged", odd["findings"])

# ---- the book --------------------------------------------------------------------------------------------------
book = tmp / "book"
make_mp3("01 Chapter One.mp3", 100, folder=book)
make_mp3("02 Chapter Two.mp3", 100, folder=book)
make_mp3("03 Chapter Three.mp3", 100, mono=False, folder=book)
rep = ac.check([book])
chan = [f for f in rep["findings"] if f["check"] == "channels"]
ok(chan and chan[0]["level"] == "FAIL" and "03 Chapter Three.mp3" in chan[0]["text"],
   "mono and stereo in one book fails, naming the odd one out", rep["findings"])
ok([f for f in rep["findings"] if f["check"] == "credits" and f["level"] == "NOTE"],
   "no credits file among three or more: a note", rep["findings"])
make_mp3("00 Opening Credits.mp3", 100, folder=book)
(book / "notes.txt").write_text("not audio\n", encoding="utf-8")
rep = ac.check([book])
ok(rep["count"] == 4 and not [f for f in rep["findings"] if f["check"] == "credits"],
   "a folder's audio files only, in name order; a credits file stills the note", [r["file"] for r in rep["files"]])
text = ac.render(rep)
ok(text.startswith("Audiobook check: 4 files") and "to fix before uploading" in text and "SKIP" in text,
   "the report: the findings, a line for each file, the verdict", text)
ok(json.loads(ac.as_json(rep))["count"] == 4, "and as JSON")

# ---- kit-author audiocheck ---------------------------------------------------------------------------------------
kit = tmp / "kit"
env = dict(os.environ, KIT_DIR=str(kit), PYTHONUTF8="1", KIT_AUDIO_DECODER="none")


def author(*args):
    r = subprocess.run([sys.executable, str(AUTHOR), "audiocheck", *map(str, args)], capture_output=True, text=True,
                       env=env, timeout=300)
    return r.returncode, r.stdout + r.stderr


clean = tmp / "clean"
make_mp3("01 Opening Credits.mp3", 60, folder=clean)
make_mp3("02 Chapter One.mp3", 60, folder=clean)
rc, out = author(clean, "--write")
ok(rc == 0 and "Nothing that blocks an upload" in out and "Saved:" in out, "a clean book: exit 0, the report saved",
   out)
ok(len(list((kit / "author/audio").glob("clean-*.md"))) == 1, "in author/audio/")
rc, out = author(book)
ok(rc == 1 and "FAIL" in out, "something to fix: exit 1", out)
rc, out = author(book, "--json")
ok(rc == 1 and json.loads(out)["fails"] >= 1, "--json", out[:300])
rc, out = author(tmp / "nothing-here")
ok(rc == 1 and "no such file or folder" in out, "a path that isn't there is refused", out)

# ---- a decoder ---------------------------------------------------------------------------------------------------
if os.name != "nt":
    fake = tmp / "fakebin"
    fake.mkdir()
    tool = fake / "afconvert"
    tool.write_text(f"#!{sys.executable}\nimport shutil, sys, os\nshutil.copyfile(os.environ['FAKE_WAV'], sys.argv[-1])\n",
                    encoding="utf-8")
    tool.chmod(0o755)
    os.environ["PATH"] = str(fake) + os.pathsep + os.environ["PATH"]
    os.environ["FAKE_WAV"] = str(good)
    os.environ["KIT_AUDIO_DECODER"] = "afconvert"
    rep = ac.check([cbr])
    f0 = rep["files"][0]
    ok(rep["decoder"] == "afconvert" and f0.get("decoded_with") == "afconvert" and abs(f0["rms_db"] - r["rms_db"])
       < 0.01, "with afconvert (macOS's own), an MP3 is decoded and its levels measured", f0)
    os.environ["KIT_AUDIO_DECODER"] = ""
if shutil.which("ffmpeg"):
    os.environ["KIT_AUDIO_DECODER"] = "ffmpeg"
    real = tmp / "real.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(good), "-codec:a", "libmp3lame",
                    "-b:a", "192k", "-ar", "44100", str(real)], check=True, capture_output=True)
    rec = ac.check_file(real, "ffmpeg")
    ok(rec["cbr"] and rec["kbps"] == 192 and abs(rec["rms_db"] - r["rms_db"]) < 1.0 and
       not [f for f in rec["findings"] if f["level"] == "FAIL"], "a real MP3 made with ffmpeg checks out", rec)
else:
    print("skip a real MP3 (no ffmpeg here)")

shutil.rmtree(tmp, ignore_errors=True)
print(f"\naudiobook check tests: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)

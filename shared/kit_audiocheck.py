"""kit_audiocheck: an audiobook's files checked against ACX's audio submission requirements before they're uploaded
(1.8.42): the levels (RMS, peaks, the noise floor), the room tone at the head and tail and any long gap, the MP3
encoding (bit rate, constant or not, sample rate), each file's length, every file in the same channel format, the
file names, and the retail sample's length. Python standard library. MP3s (and other compressed files) are decoded
with ffmpeg when it's installed, else with macOS's own afconvert; WAV files are read as they are. With no decoder,
an MP3's encoding is still checked from its frames and its levels are skipped, and the report says so. The files
are only read: nothing is changed, converted in place, or uploaded.

  check(paths) -> dict        every file's measurements and findings, and the book's (one channel format)
  render(report) -> str       FAIL, WARN, NOTE, and SKIP lines, then a line for each file, then the verdict
  as_json(report) -> str
  mp3_info(path) -> dict      read from the MP3's own frames: bit rates (constant or not), sample rate, channels,
                              length, and the encoder's VBR or CBR tag
  measure(read, rate, channels, width) -> dict
                              peak, RMS, noise floor, the room tone at the head and tail, gaps, and digital silence,
                              from a reader of PCM frames

The rules, as ACX publishes them ("ACX audio submission requirements", help.acx.com, read 21 December 2026): each
file measures between -23 dB and -18 dB RMS, its peaks are below -3 dB, and its noise floor is below -60 dB RMS; room
tone at the head and tail of each file (1 to 5 seconds recommended), and spacing never longer than 5 seconds; MP3 at
192 kbps or more, constant bit rate (CBR), 44.1 kHz; every file in the same channel format (all mono or all stereo);
no file longer than 120 minutes; file names in standard US letters and digits; one chapter or section a file, with
its header read aloud; the opening and closing credits as their own files; the retail sample 5 minutes or less.

How it measures, as the ACX Check in Audacity does: the peak is the loudest sample (dB from full scale), the RMS is
over the whole file and every channel, and the noise floor is the RMS of the quietest half second that isn't digital
silence. The room tone is the quiet at the head and the tail: 50 ms windows quieter than the noise floor plus 10 dB
(and never louder than -40 dB). A gap is that quiet inside the file for longer than 5 seconds; listen at the time it
gives, since a soft passage can read as quiet. Digital silence (exact zeros) isn't room tone, and it's called out.

FAIL is what ACX rejects a file for; WARN is what it recommends, or what to listen to before uploading; NOTE is worth
knowing (a WAV master is measured, but ACX takes MP3). What the check can't hear: the header read aloud, the credits'
words, a mispronounced name, a click or a breath, or the narration's quality.
"""
import json
import math
import mmap
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from array import array
from operator import mul

RMS_RANGE = (-23.0, -18.0)
PEAK_MAX = -3.0
NOISE_MAX = -60.0
ROOM_TONE = (1.0, 5.0)
GAP_MAX = 5.0
MIN_KBPS = 192
RATE = 44100
MAX_MINUTES = 120
SAMPLE_MINUTES = 5
WINDOW = 0.05                   # seconds a level window spans
FLOOR_SPAN = 0.5                # the quietest stretch the noise floor is measured over
SILENCE_RUN = 0.5               # digital silence shorter than this isn't called out (an MP3 decoder's own start)
AUDIO = (".mp3", ".wav", ".wave", ".aif", ".aiff", ".flac", ".m4a", ".m4b", ".aac")
NAME_OK = re.compile(r"^[A-Za-z0-9 ._()\-]+$")
CREDITS = re.compile(r"(?i)credit|opening|closing|intro(?:duction)?\b|outro")
SAMPLE = re.compile(r"(?i)\bsample\b|retail[ _-]?sample")

_L3_V1 = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)
_L3_V2 = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)
_RATES = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}   # MPEG 1, 2, 2.5


class Fail(Exception):
    pass


class Empty(Fail):
    """A file with no audio in it at all."""


def db(x, full=1.0):
    """20 log10(x / full), or -inf for silence."""
    return 20 * math.log10(x / full) if x > 0 else float("-inf")


def fmt_db(v):
    return "silent" if v is None or v == float("-inf") else f"{v:.1f} dB"


def clock(seconds):
    s = int(round(seconds))
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


# ------------------------------------------------------------------ MP3 frames
def _header(b0, b1, b2, b3):
    """(version, kbps, rate, padding, mono, samples a frame) of an MPEG audio layer III frame header, or None."""
    if b0 != 0xFF or (b1 & 0xE0) != 0xE0:
        return None
    version, layer = (b1 >> 3) & 3, (b1 >> 1) & 3
    if version == 1 or layer != 1:                      # reserved version; layer III only
        return None
    bi, ri = b2 >> 4, (b2 >> 2) & 3
    if bi in (0, 15) or ri == 3:                        # free format and bad bit rates aren't read
        return None
    kbps = (_L3_V1 if version == 3 else _L3_V2)[bi]
    rate = _RATES[version][ri]
    return version, kbps, rate, (b2 >> 1) & 1, (b3 >> 6) == 3, 1152 if version == 3 else 576


def _frame_len(h):
    version, kbps, rate, pad = h[0], h[1], h[2], h[3]
    return (144 if version == 3 else 72) * kbps * 1000 // rate + pad


def mp3_info(path):
    """What an MP3's frames say about it. Raises Fail when no MPEG layer III frames are found."""
    path = pathlib.Path(path)
    with open(path, "rb") as f:
        try:
            mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        except ValueError:
            raise Fail(f"{path.name} is empty")
        try:
            return _mp3_frames(mm, path.name)
        finally:
            mm.close()


def _mp3_frames(mm, name):
    n = len(mm)
    pos = 0
    if n >= 10 and mm[0:3] == b"ID3":                   # an ID3v2 tag first: its size is four 7-bit bytes
        size = (mm[6] << 21) | (mm[7] << 14) | (mm[8] << 7) | mm[9]
        pos = 10 + size + (10 if mm[5] & 0x10 else 0)
    end = n - 128 if n >= 128 and mm[n - 128:n - 125] == b"TAG" else n
    first = None
    while pos + 4 <= end:                               # the first header with another right after it
        h = _header(mm[pos], mm[pos + 1], mm[pos + 2], mm[pos + 3])
        if h:
            nxt = pos + _frame_len(h)
            if nxt + 4 > end or _header(mm[nxt], mm[nxt + 1], mm[nxt + 2], mm[nxt + 3]):
                first = pos
                break
        pos = mm.find(b"\xff", pos + 1, end)
        if pos < 0:
            break
    if first is None:
        raise Fail(f"{name} has no MP3 (MPEG layer III) frames")
    bitrates, rates, modes = {}, set(), set()
    frames = samples = 0
    tag = ""
    pos, lost = first, 0
    while pos + 4 <= end:
        h = _header(mm[pos], mm[pos + 1], mm[pos + 2], mm[pos + 3])
        if not h:
            nxt = mm.find(b"\xff", pos + 1, end)        # lost sync: look for the next frame
            if nxt < 0:
                break
            lost += 1
            pos = nxt
            continue
        length = _frame_len(h)
        if frames == 0 and not tag:                     # the encoder's tag frame: Xing is VBR, Info is CBR
            body = mm[pos:pos + min(length, 200)]
            for word in (b"Xing", b"Info", b"VBRI"):
                if word in body:
                    tag = word.decode()
            if tag:
                pos += length
                continue
        frames += 1
        samples += h[5]
        bitrates[h[1]] = bitrates.get(h[1], 0) + 1
        rates.add(h[2])
        modes.add("mono" if h[4] else "stereo")
        pos += length
    if not frames:
        raise Fail(f"{name} has no MP3 audio frames")
    rate = max(rates)
    cbr = len(bitrates) == 1 and tag not in ("Xing", "VBRI")
    average = sum(k * v for k, v in bitrates.items()) / frames
    return {"frames": frames, "bitrates": {str(k): v for k, v in sorted(bitrates.items())},
            "kbps": max(bitrates, key=bitrates.get) if cbr else int(round(average)), "cbr": cbr,
            "tag": tag, "rates": sorted(rates), "rate": rate, "channels": sorted(modes),
            "seconds": samples / rate if rate else 0.0, "resyncs": lost}


# ------------------------------------------------------------------ levels
def _decoder():
    pick = os.environ.get("KIT_AUDIO_DECODER", "").strip()     # as it's written: a path has capitals (1.10)
    if pick.lower() == "none":
        return None
    for tool in ([pick] if pick else []) + ["ffmpeg", "afconvert"]:
        if tool and shutil.which(tool):
            return tool
    return None


def decode(path, out, tool):
    """PATH decoded into OUT, a 16-bit PCM WAV, with TOOL (ffmpeg or afconvert). Raises Fail."""
    if "ffmpeg" in os.path.basename(tool).lower():
        args = [tool, "-v", "error", "-nostdin", "-y", "-i", str(path), "-vn", "-acodec", "pcm_s16le",
                "-f", "wav", str(out)]
    else:
        args = [tool, "-f", "WAVE", "-d", "LEI16", str(path), str(out)]
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=1800)
    except (OSError, subprocess.SubprocessError) as e:
        raise Fail(f"{tool} didn't run ({type(e).__name__})")
    if r.returncode != 0 or not pathlib.Path(out).is_file():
        raise Fail(f"{tool} couldn't decode it: {(r.stderr or r.stdout).strip()[:200]}")


def _ints(raw, width):
    """An array of signed samples from little-endian PCM bytes, and its full scale."""
    if width == 2:
        a = array("h")
        a.frombytes(raw[:len(raw) - len(raw) % 2])
        if sys.byteorder == "big":
            a.byteswap()
        return a, 32768.0
    if width == 3:                                      # 24-bit: a zero low byte makes each a 32-bit sample
        n = len(raw) // 3
        wide = bytearray(4 * n)
        wide[1::4], wide[2::4], wide[3::4] = raw[0:3 * n:3], raw[1:3 * n:3], raw[2:3 * n:3]
        a = array("i")
        a.frombytes(bytes(wide))
        if sys.byteorder == "big":
            a.byteswap()
        return a, 2147483648.0
    if width == 4:
        a = array("i")
        a.frombytes(raw[:len(raw) - len(raw) % 4])
        if sys.byteorder == "big":
            a.byteswap()
        return a, 2147483648.0
    if width == 1:                                      # 8-bit WAV samples are unsigned
        return array("h", (b - 128 for b in raw)), 128.0
    raise Fail(f"{width * 8}-bit samples aren't read")


def _numpy():
    if os.environ.get("KIT_AUDIO_PURE"):              # tests: the standard-library path
        return None
    try:
        import numpy
        return numpy
    except ImportError:
        return None


def _windows(read, rate, channels, width):
    """(sum of squares, samples, peak, all zero) for each 50 ms window, and the full scale. numpy, when it's there,
    only makes it faster; the standard library gives the same numbers."""
    per = max(1, int(round(rate * WINDOW)))
    step = per * channels
    np = _numpy()
    out, full = [], 1.0
    while True:
        raw = read(per * 200)
        if not raw:
            break
        if np is not None and width == 2:
            a = np.frombuffer(raw[:len(raw) - len(raw) % 2], dtype="<i2").astype(np.int64)
            full = 32768.0
            whole = len(a) // step
            blocks = ([a[:whole * step].reshape(whole, step)] if whole else []) + \
                     ([a[whole * step:].reshape(1, -1)] if len(a) % step else [])
            for b in blocks:
                sq, hi, lo = (b * b).sum(axis=1), b.max(axis=1), b.min(axis=1)
                for k in range(b.shape[0]):
                    h, l_ = int(hi[k]), int(lo[k])
                    out.append((int(sq[k]), b.shape[1], max(h, -l_), h == 0 and l_ == 0))
            continue
        a, full = _ints(raw, width)
        for i in range(0, len(a), step):
            w = a[i:i + step]
            h, l_ = max(w), min(w)
            out.append((sum(map(mul, w, w)), len(w), max(h, -l_), h == 0 and l_ == 0))
    return out, full


def measure(read, rate, channels, width):
    """Levels from READ(n_frames) -> bytes of little-endian PCM, read until it returns nothing."""
    wins, full = _windows(read, rate, channels, width)
    if not wins:
        raise Empty("there's no audio in it")
    total = sum(w[0] for w in wins)
    count = sum(w[1] for w in wins)
    peak = max(w[2] for w in wins)
    zero = [w[3] for w in wins]
    win = len(wins)
    span = max(1, int(round(FLOOR_SPAN / WINDOW)))
    floor_ms = None
    if win <= span:
        if not all(zero):
            floor_ms = total / count
    else:
        run_ss = sum(w[0] for w in wins[:span])         # exact integer sums: the quietest stretch isn't rounded away
        run_n = sum(w[1] for w in wins[:span])
        zeros = sum(zero[:span])
        for i in range(win - span + 1):
            if i:
                run_ss += wins[i + span - 1][0] - wins[i - 1][0]
                run_n += wins[i + span - 1][1] - wins[i - 1][1]
                zeros += zero[i + span - 1] - zero[i - 1]
            if zeros < span:                            # the quietest half second that isn't all digital silence
                m = run_ss / run_n
                if floor_ms is None or m < floor_ms:
                    floor_ms = m
    noise = db(math.sqrt(floor_ms), full) if floor_ms is not None else None      # of a clip this short, the whole of it: for the limit below only
    limit = min((noise if noise is not None and noise != float("-inf") else -70.0) + 10.0, -40.0)
    quiet = [z or db(math.sqrt(w[0] / w[1]), full) < limit for w, z in zip(wins, zero)]
    head = 0
    while head < win and quiet[head]:
        head += 1
    tail = 0
    while tail < win - head and quiet[win - 1 - tail]:
        tail += 1
    gaps, i = [], head
    while i < win - tail:
        if quiet[i]:
            j = i
            while j < win - tail and quiet[j]:
                j += 1
            if (j - i) * WINDOW > GAP_MAX:
                gaps.append([round(i * WINDOW, 1), round((j - i) * WINDOW, 1)])
            i = j
        else:
            i += 1

    def zero_run(seq):
        n = 0
        for z in seq:
            if not z:
                break
            n += 1
        return n * WINDOW
    longest = cur = 0
    for z in zero:
        cur = cur + 1 if z else 0
        longest = max(longest, cur)
    return {"peak_db": round(db(peak, full), 2), "rms_db": round(db(math.sqrt(total / count), full), 2),
            "short": win <= span, "noise_db": None if noise is None or win <= span else round(noise, 2), "head_s": round(head * WINDOW, 2),
            "tail_s": round(tail * WINDOW, 2), "gaps": gaps, "quiet_limit_db": round(limit, 1),
            "digital_silence": {"head_s": round(zero_run(zero), 2), "tail_s": round(zero_run(reversed(zero)), 2),
                                "longest_s": round(longest * WINDOW, 2)},
            "seconds_measured": round(count / channels / rate, 2)}

def _wav_levels(path):
    try:
        w = wave.open(str(path), "rb")
    except (wave.Error, EOFError) as e:
        raise Fail(f"can't read it as a WAV ({e})")
    with w:
        rate, ch, width, frames = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        lv = measure(w.readframes, rate, ch, width)
    lv.update({"rate": rate, "channels_n": ch, "bits": width * 8, "seconds": frames / rate if rate else 0.0})
    return lv


# ------------------------------------------------------------------ one file, and the book
def expand(paths):
    """The audio files named, a folder's audio files in name order."""
    out = []
    for p in paths:
        p = pathlib.Path(os.path.expanduser(str(p)))
        if p.is_dir():
            out += sorted((q for q in p.iterdir() if q.is_file() and q.suffix.lower() in AUDIO),
                          key=lambda q: q.name.lower())
        elif p.is_file():
            out.append(p)
        else:
            raise Fail(f"no such file or folder: {p}")
    if not out:
        raise Fail("no audio files there (.mp3, .wav, .aif, .flac, .m4a)")
    return out


def check_file(path, tool):
    path = pathlib.Path(path)
    ext = path.suffix.lower()
    found, skipped = [], []
    rec = {"file": path.name, "format": ext.lstrip("."), "findings": found, "skipped": skipped}

    def add(level, what, text):
        found.append({"level": level, "check": what, "text": text})

    info = None
    if ext == ".mp3":
        try:
            info = mp3_info(path)
        except Fail as e:
            add("FAIL", "format", f"{e}.")
            return rec
        rec.update({"seconds": info["seconds"], "rate": info["rate"], "kbps": info["kbps"], "cbr": info["cbr"],
                    "channels": "mono" if info["channels"] == ["mono"] else
                    "stereo" if info["channels"] == ["stereo"] else "mixed"})
        if info["kbps"] < MIN_KBPS:
            add("FAIL", "bitrate", ("" if info["cbr"] else "averages ") + f"{info['kbps']} kbps: ACX needs "
                                   f"{MIN_KBPS} kbps or more (256 or 320 is fine).")
        if not info["cbr"]:
            rates = ", ".join(f"{k} kbps" for k in info["bitrates"])
            add("FAIL", "cbr", "variable bit rate (" + (f"the encoder's {info['tag']} tag; " if info["tag"] in
                ("Xing", "VBRI") else "") + f"frames at {rates}): ACX needs a constant bit rate (CBR).")
        if info["rates"] != [RATE]:
            add("FAIL", "rate", f"{'/'.join(str(r) for r in info['rates'])} Hz: ACX needs 44.1 kHz (44100 Hz).")
        if rec["channels"] == "mixed":
            add("FAIL", "channels", "some frames mono and some stereo: one channel format throughout.")
        if info["resyncs"]:
            add("WARN", "frames", f"{info['resyncs']} place{'s' if info['resyncs'] != 1 else ''} where the frames "
                                  "broke off and picked up again: export it again and listen to the whole file.")
    elif ext not in (".wav", ".wave"):
        add("NOTE", "format", f"a .{rec['format']} file: ACX takes MP3, so its levels are checked here and the "
                              "upload is the MP3 you export from it (192 kbps or more, CBR, 44.1 kHz).")
    else:
        add("NOTE", "format", "a WAV master: its levels are checked here; ACX takes MP3, so export it at 192 kbps "
                              "or more, constant bit rate, 44.1 kHz, and check the MP3 too.")
    lv = None
    try:
        if ext in (".wav", ".wave"):
            try:
                lv = _wav_levels(path)
            except Fail as e:
                if not tool or isinstance(e, Empty):
                    raise
                lv = None
                add("NOTE", "format", f"{e}, so the levels are from a copy made with {os.path.basename(tool)}.")
        if lv is None:
            if not tool:
                skipped.append("the levels, room tone, and gaps: there's nothing here to decode it with "
                               "(ffmpeg isn't installed; macOS has afconvert built in)")
            else:
                with tempfile.TemporaryDirectory(prefix="kit-audio-") as tmp:
                    out = pathlib.Path(tmp, "decoded.wav")
                    decode(path, out, tool)
                    lv = _wav_levels(out)
                rec["decoded_with"] = tool
    except Empty as e:                         # nothing to upload: it was marked ok (1.10.2)
        add("FAIL", "empty", f"{e}: export it again.")
        lv = None
    except Fail as e:
        skipped.append(f"the levels: {e}")
        lv = None
    if lv:
        rec.update({k: lv[k] for k in ("peak_db", "rms_db", "noise_db", "head_s", "tail_s", "gaps",
                                        "digital_silence", "quiet_limit_db")})
        rec.setdefault("seconds", lv["seconds"])
        rec.setdefault("rate", lv["rate"])
        rec.setdefault("channels", {1: "mono", 2: "stereo"}.get(lv["channels_n"], f"{lv['channels_n']} channels"))
        if ext != ".mp3" and lv["rate"] != RATE:
            add("WARN", "rate", f"recorded at {lv['rate']} Hz: the MP3 must be 44.1 kHz, so export it at 44100 Hz.")
        if lv["channels_n"] > 2:
            add("FAIL", "channels", f"{lv['channels_n']} channels: ACX takes mono or stereo.")
        rms, peak, noise = lv["rms_db"], lv["peak_db"], lv["noise_db"]
        if rms == float("-inf"):
            add("FAIL", "rms", "there's no sound in it (digital silence throughout).")
        elif not RMS_RANGE[0] <= rms <= RMS_RANGE[1]:
            add("FAIL", "rms", f"RMS {rms:.1f} dB: ACX needs {RMS_RANGE[0]:g} to {RMS_RANGE[1]:g} dB ("
                + ("too quiet" if rms < RMS_RANGE[0] else "too loud") + "; normalize the RMS to about -20 dB, then "
                "limit the peaks to -3.5 dB).")
        if peak >= PEAK_MAX:
            add("FAIL", "peak", f"peaks reach {peak:.1f} dB: ACX needs them below {PEAK_MAX:g} dB (a limiter at "
                                "-3.5 dB).")
        if lv["short"]:
            if rms != float("-inf"):
                skipped.append("the noise floor: it's half a second or less, with no quiet stretch to measure")
        elif noise is None:
            add("WARN", "noise", "every quiet stretch is digital silence, so there's no noise floor to measure: "
                                 "ACX wants room tone there, the natural sound of the room.")
        elif noise >= NOISE_MAX:
            add("FAIL", "noise", f"noise floor {noise:.1f} dB: ACX needs it below {NOISE_MAX:g} dB (quieter room "
                                 "tone; noise reduction gently, before the RMS is raised).")
        for side, secs in (("head", lv["head_s"]), ("tail", lv["tail_s"])):
            if secs > ROOM_TONE[1]:
                add("FAIL", "spacing", f"{secs:.1f} s of quiet at the {side}: ACX allows no spacing over "
                                       f"{ROOM_TONE[1]:g} seconds.")
            elif secs < ROOM_TONE[0]:
                add("WARN", "room-tone", f"{secs:.2f} s of room tone at the {side}: ACX recommends "
                                         f"{ROOM_TONE[0]:g} to {ROOM_TONE[1]:g} seconds.")
        ds = lv["digital_silence"]
        for side in ("head", "tail"):
            if ds[side + "_s"] >= SILENCE_RUN:
                add("WARN", "digital-silence", f"{ds[side + '_s']:.1f} s of digital silence (exact zeros) at the "
                                               f"{side}: ACX wants room tone there, not dead air.")
        if lv["gaps"]:
            shown = ", ".join(f"{g[1]:.1f} s at {clock(g[0])}" for g in lv["gaps"][:5])
            add("WARN", "gaps", f"{len(lv['gaps'])} quiet stretch{'es' if len(lv['gaps']) != 1 else ''} longer than "
                                f"{GAP_MAX:g} seconds inside the file ({shown}"
                                f"{', ...' if len(lv['gaps']) > 5 else ''}): ACX allows no spacing over "
                                f"{GAP_MAX:g} seconds, so listen there (a very soft passage reads as quiet too).")
    secs = rec.get("seconds")
    if secs and secs > MAX_MINUTES * 60:
        add("FAIL", "length", f"{clock(secs)} long: ACX allows {MAX_MINUTES} minutes a file at most; split the "
                              "section.")
    if SAMPLE.search(path.stem) and secs and secs > SAMPLE_MINUTES * 60:
        add("FAIL", "sample", f"a retail sample of {clock(secs)}: ACX allows {SAMPLE_MINUTES} minutes at most.")
    if not secs and not any(x["check"] == "empty" for x in found):                              # said (1.10): with no length read, neither limit was looked at
        skipped.append(f"its length, against the {MAX_MINUTES}-minute limit")
    if not NAME_OK.match(path.name):
        add("WARN", "name", "the file name has characters outside standard US letters and digits: ACX asks for "
                            "those only (spaces, hyphens, and underscores are safe).")
    return rec


def check(paths):
    files = expand(paths)
    tool = _decoder()
    recs = [check_file(p, tool) for p in files]
    book = []
    formats = {r.get("channels") for r in recs if r.get("channels") in ("mono", "stereo")}
    if len(formats) > 1:
        mono = [r["file"] for r in recs if r.get("channels") == "mono"]
        stereo = [r["file"] for r in recs if r.get("channels") == "stereo"]
        few = mono if len(mono) <= len(stereo) else stereo
        book.append({"level": "FAIL", "check": "channels", "text": f"{len(mono)} mono and {len(stereo)} stereo: "
                     f"ACX needs every file in the same channel format (the odd one{'s' if len(few) != 1 else ''} "
                     f"out: {', '.join(few[:5])}{', ...' if len(few) > 5 else ''})."})
    if len(recs) >= 3 and not any(CREDITS.search(pathlib.Path(r["file"]).stem) for r in recs):
        book.append({"level": "NOTE", "check": "credits", "text": "no file named for the opening or closing "
                     "credits: ACX wants them as their own files (the title, author, and narrator; then the end)."})
    every = book + [dict(f, file=r["file"]) for r in recs for f in r["findings"]]
    return {"files": recs, "findings": book, "decoder": tool or "", "count": len(recs),
            "seconds": round(sum(r.get("seconds") or 0 for r in recs), 1),
            "fails": sum(1 for f in every if f["level"] == "FAIL"),
            "warns": sum(1 for f in every if f["level"] == "WARN"),
            "rules": "ACX audio submission requirements (help.acx.com, read 21 December 2026)"}


def render(rep):
    n, total = rep["count"], rep["seconds"]
    chans = sorted({r.get("channels") for r in rep["files"] if r.get("channels")})
    lines = [f"Audiobook check: {n} file{'s' if n != 1 else ''}, {clock(total)} in all"
             + (f", {' and '.join(chans)}" if chans else "") + ", against ACX's audio requirements"
             + (f" (decoded with {rep['decoder']})" if rep["decoder"] else "")]
    order = {"FAIL": 0, "WARN": 1, "NOTE": 2}
    every = [(f, "") for f in rep["findings"]] + [(f, r["file"]) for r in rep["files"] for f in r["findings"]]
    for f, name in sorted(every, key=lambda t: order[t[0]["level"]]):
        lines.append(f"{f['level']:<5} " + (f"{name}: " if name else "") + f["text"])
    skips = {}
    for r in rep["files"]:
        for s in r["skipped"]:
            skips.setdefault(s, []).append(r["file"])
    for s, names in skips.items():
        lines.append(f"SKIP  {s}" + (f" ({len(names)} files)" if len(names) > 1 else f" ({names[0]})"))
    width = min(max((len(r["file"]) for r in rep["files"]), default=10), 40)
    lines.append("")
    for r in rep["files"]:
        bits = [clock(r["seconds"]) if r.get("seconds") else "?"]
        if r.get("channels"):
            bits.append(r["channels"])
        if r.get("kbps"):
            bits.append(f"{r['kbps']} kbps {'CBR' if r.get('cbr') else 'VBR'}")
        if r.get("rate"):
            bits.append(f"{r['rate'] / 1000:g} kHz")
        if "rms_db" in r:
            bits.append(f"RMS {fmt_db(r['rms_db'])}, peak {fmt_db(r['peak_db'])}, floor {fmt_db(r['noise_db'])}, "
                        f"room tone {r['head_s']:.1f}/{r['tail_s']:.1f} s")
        worst = min((order[f["level"]] for f in r["findings"]), default=3)
        mark = {0: "FIX", 1: "look", 2: "ok", 3: "ok"}[worst]
        name = r["file"] if len(r["file"]) <= width else r["file"][:width - 1] + "…"
        lines.append(f"  {name:<{width}}  {', '.join(bits)}  [{mark}]")
    lines.append("")
    lines.append((f"{rep['fails']} to fix before uploading" if rep["fails"] else "Nothing that blocks an upload")
                 + (f"; {rep['warns']} to listen to or look at." if rep["warns"] else ".")
                 + " The check can't hear the headers read aloud, the credits' words, clicks, or breaths.")
    return "\n".join(lines)


def as_json(rep):
    def clean(v):
        if isinstance(v, float) and (math.isinf(v) or math.isnan(v)):
            return None
        if isinstance(v, dict):
            return {k: clean(x) for k, x in v.items()}
        if isinstance(v, list):
            return [clean(x) for x in v]
        return v
    return json.dumps(clean(rep), indent=2)

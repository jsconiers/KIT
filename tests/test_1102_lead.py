"""Kit 1.10.2, the last three of the review's findings: midnight to midnight, a word's start, and a picture cut short."""
import pathlib
import struct
import sys
import tempfile

INSTALL = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(INSTALL / "shared"))
import kit_author_layout  # noqa: E402
import kit_conform  # noqa: E402
import kit_disagree  # noqa: E402

bad = 0


def check(ok, what, more=""):
    global bad
    bad += not ok
    print(("ok   " if ok else "FAIL ") + what + (f"\n     {more}" if more and not ok else ""))


# --- 221.4: all day, written as two midnights ---
H = lambda s: [v for v, _ in kit_disagree.hours_in(s)]  # noqa: E731
for said, want in (("Support is staffed from 00:00 to 24:00.", ["24x7"]), ("Support is staffed 24x7.", ["24x7"]), ("Support is staffed from 08:00 to 18:00.", ["08:00-18:00"]), ("Support is staffed from 08:00 to 24:30.", [])):
    check(H(said) == want, f"221.4: {said}", str(H(said)))
check(H("Support is staffed Monday to Friday from 00:00 to 24:00.") != ["24x7"], "221.4: all day on weekdays isn't every day", str(H("Support is staffed Monday to Friday from 00:00 to 24:00.")))

# --- 215.4: a word is found by its start, never inside another ---
RULE = [{"text": "Use of tiered storage", "where": "", "at": (0, 0), "tech": [], "nfr": [], "words": ["tiered", "storage"]}]
J = lambda s: str(kit_conform.judge_rules(RULE, [(s, "1")]))  # noqa: E731
base = J("Recovery is documented.").replace("Recovery", "X")
check(J("Restoration is documented.").replace("Restoration", "X") == base, "215.4: 'storage' isn't met by 'restoration'", J("Restoration is documented."))
check(J("Tiered storages are used.").replace("Tiered storages are used", "X") != base, "215.4: another form of the word still counts")

# --- 202.1: a PNG cut off inside its size tag ---
png = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">IIBBBBB", 600, 300, 8, 2, 0, 0, 0) + b"\0" * 4 + struct.pack(">I", 9) + b"pHYs" + struct.pack(">II", 11811, 11811)
tag = b"\x01" + b"\0" * 4
got = {}
with tempfile.TemporaryDirectory() as tmp:
    for name, raw in (("cut", png), ("whole", png + tag)):
        p = pathlib.Path(tmp) / f"{name}.png"
        p.write_bytes(raw)
        for f in (kit_author_layout.image,):
            try:
                got[name] = f(p)
            except (IndexError, struct.error) as e:
                got[name] = e
check(not isinstance(got["cut"], Exception), "202.1: a picture cut off inside its size tag doesn't stop the check", str(got))
check(str(got["cut"]) != str(got["whole"]), "202.1: a whole one's size is still read", str(got))

# --- a snapshot of the settings leaves out what's under a credential's own key, in a list or a level down; restoring keeps the one in place ---
import json  # noqa: E402

import kit_config  # noqa: E402
old = {"model": "x", "api_keys": ["zz-one", "zz-two"], "token": {"value": "zz-three"}, "token_env": "MY_TOKEN", "tokens": {"token_env": "NAME"}}
text, left = kit_config.sanitize_json(json.dumps(old))
check(not any(w in text for w in ("zz-one", "zz-two", "zz-three")) and "MY_TOKEN" in text, "a snapshot holds no credential from a list or a level down, and still says where one is kept", text)
back = json.loads(kit_config._merge_json(text, left, json.dumps(dict(old, model="y"))))
check(back == old, "and a restore keeps the ones in place", str(back))
sys.exit(1 if bad else 0)

"""kit_runconfig: Kit's settings, read one way (1.9.7).

About 85 files each had a reader of their own. They disagreed about a note after a value, a line written twice and a line set in from
the margin, so one setting could have two values in two commands. This is the one reader, and its rules are the shell's, since the
Mac runner reads the same file as a shell script:

  KEY="a value"  # note   what's between the quotes. Anything after the closing quote is a note
  KEY='a value'           the same
  KEY=value # note        a value with no quotes runs to the end of the line, less a note (a # with a space before it)
  KEY=                    nothing is set, so the default is used
  a line set in from the margin counts, and so does one begun with "export ". A line begun with # doesn't
  the last line that sets a key wins, as when the shell reads the file
  the environment's value comes first when it's there and not empty: a test, or one run, can set its own

  get(key, default="", kit=None)        the value, or DEFAULT
  at(file, key, default="", env=True)   the same, of a config file named outright
  raw_at(file, key, env=True)           what's set, even to nothing: None only when nothing names the key
  of(kit, key, default="")              the same, for a caller that names the Kit folder first
  lower(key, default="", kit=None)      the value in lower case
  number(key, default, kit=None, low=None, high=None, whole=False)
                                        a number within its limits, or DEFAULT when it isn't one
  on(key, default="on", kit=None)       False when it's off, no, false or 0
  words(key, default="", kit=None)      the value as a list, split at spaces and commas
  values(kit=None)                      {KEY: value} of everything the file sets: the file only, never the environment
  parse(text)                           the same of a text
  path(kit=None)                        where the file is

Standard library only. Nothing here writes: kit-settings and kit-config do that.
"""
import os
import pathlib
import re

LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=(.*)$")
_seen = {}


def value(raw):
    """The value of what follows KEY= on a line."""
    raw = raw.strip()
    if raw[:1] in ("\"", "'"):
        end = raw.find(raw[0], 1)
        return raw[1:end] if end > 0 else raw[1:]
    return re.split(r"\s+#", raw, maxsplit=1)[0].strip() if not raw.startswith("#") else ""


def parse(text):
    out = {}
    for line in (text or "").lstrip("\ufeff").splitlines():
        m = LINE.match(line)
        if m:
            out[m.group(1)] = value(m.group(2))
    return out


def path(kit=None):
    return pathlib.Path(kit or os.path.expanduser(os.environ.get("KIT_DIR") or "~/Claude/Agents/kit")) / ".install/shared/morning/config"


def read(file):
    """{KEY: value} of a config file named outright; {} when it isn't there."""
    p = pathlib.Path(file)
    try:
        st = p.stat()
        mark = (st.st_mtime_ns, st.st_size, st.st_ino)              # the file's number too (1.10): one saved over it at the same moment, as long, is another
        if _seen.get(str(p), (None,))[0] != mark:
            _seen[str(p)] = (mark, parse(p.read_text(encoding="utf-8", errors="replace")))
        return _seen[str(p)][1]
    except OSError:
        return {}


def values(kit=None):
    return read(path(kit))


def at(file, key, default="", env=True):
    """A setting from a config file named outright, for a module that keeps its own idea of where the file is (a test moves it). ENV False
    for the few that have never looked at the environment."""
    v = (os.environ.get(key) or "").strip() if env else ""
    v = v or read(file).get(key, "").strip()
    return v if v else default


def raw_at(file, key, env=True):
    """What's set, even to nothing: None only when neither the environment nor the file names the key. For a setting whose empty value
    means something (a list with nothing in it), where the default mustn't come back."""
    if env and os.environ.get(key) is not None:
        return os.environ[key]
    return read(file).get(key)


def get(key, default="", kit=None):
    return at(path(kit), key, default)


def of(kit, key, default=""):
    return get(key, default, kit)


def lower(key, default="", kit=None):
    v = get(key, default, kit)
    return v.lower() if isinstance(v, str) else v


def number(key, default, kit=None, low=None, high=None, whole=False):
    try:
        n = float(get(key, "", kit))
    except ValueError:
        return default
    if n != n or low is not None and n < low or high is not None and n > high:
        return default
    return int(n) if whole else n


def on(key, default="on", kit=None):
    return lower(key, default, kit) not in ("off", "no", "false", "0")


def words(key, default="", kit=None):
    return [w for w in re.split(r"[\s,]+", get(key, default, kit)) if w]

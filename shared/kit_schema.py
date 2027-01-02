"""kit_schema: machine-readable schemas for Kit's configuration files, and the checks the health check runs on them.

The schemas are in shared/schema/ (shared/schema/README.md describes them). They're JSON Schema (draft 2020-12),
with Kit's own annotations under "x-kit":

  config.schema.json         the run config, .install/shared/morning/config (KEY="value" lines, read as shell)
  setup.schema.json          the setup fields in memory/context/*.md ("- **Field:** value" lines), a $defs entry
                             per file
  <name>.schema.json         one JSON file each, named by the schema's "x-kit-file" (from Kit's folder)

The settings page (kit_settings.py) takes its editable keys, labels, groups, and value kinds from config.schema.json
and setup.schema.json, so the page, `kit-settings`, and the health check agree on what each setting may hold.

check(kit) is what the health check (doctor.py) and `kit-schema check` report, one Problem per finding, naming
keys and fields but never a setting's value (the health check's lines go in the brief): in the run config, a key Kit doesn't know (with the nearest known one), a value of the wrong kind,
a key set twice, a line that isn't a setting, a value the shell would split or can't read; in a setup file, a field
with a fixed form (a date, a number, a choice) that doesn't have it, or a field whose name is one letter or so off a
field Kit ships; in a JSON file, a file that isn't JSON or doesn't match its schema.

Private additions to the run config and the setup files (keys for tools that aren't in the public Kit) go in
.install/schema.d/*.json, never in shared/schema/:
  {"config": {"properties": {"MY_TOOL_TIMEOUT": {"type": "string", "x-kit": {"value": {"kind": "int", "min": 1,
   "max": 3600}}}}, "patternProperties": {...}}, "setup": {"<file>.md": {"properties": {...}}}}
A key or field Kit's own schema already has keeps Kit's definition.

exclusions_problem(kind) is the check the Mac's mail and calendar commands run first: their exclusion lists
(.install/mail/config.json, .install/calendar/config.json) must read as their schema says, or the command reads
nothing rather than everything. `python3 kit_schema.py exclusions mail|calendar [--file PATH]` exits 1 with the
reason. (The Windows adapters make the same check themselves.)

Standard library only; Python 3.8.
"""
import difflib
import json
import os
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
SCHEMA_DIR = HERE / "schema"
CONFIG_REL = ".install/shared/morning/config"
EXT_REL = ".install/schema.d"
CONFIG_LINE = re.compile(r'^\s*([A-Z_][A-Z0-9_]*)=(.*?)\s*$')
FIELD_LINE = re.compile(r"^- \*\*(.+?):\*\*[ \t]?(.*)$")
SETUP_UNSET = re.compile(r"^[_*`]*(?:not set|optional|none)\b", re.I)
DATE = re.compile(r"^(\d{2})-(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)-(\d{4})\.?$")
EMAIL = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PHONE = re.compile(r"^\+?[0-9]{7,15}$")
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
CHANNELS = ("local", "imessage", "outlook-drafts", "outlook-review", "sms")
TODO_APPS = ("apple", "outlook")
OUTSIDE_M365 = {"imessage", "sms", "apple"}
RUN_MODES = ("morning", "open", "weekly", "worklist", "eod", "journal", "backup", "sync", "meetprep", "letters")
MODEL_ALIASES = {"opus", "sonnet", "haiku", "fable", "inherit"}
MODEL_ID = re.compile(r"^claude-[a-z0-9][a-z0-9.\-]*(\[1m\])?$")
RULE = re.compile(r"^[A-Za-z_][\w.-]*(\(.*\))?$")
MCP_TOOL = re.compile(r"^mcp__[\w.-]+__[\w.-]+$")
# The JSON Schema keywords this validator implements; any other keyword in Kit's schemas is a mistake (the tests
# check), except the annotations it ignores.
KEYWORDS = {"type", "enum", "const", "pattern", "minLength", "maxLength", "minimum", "maximum", "exclusiveMinimum",
            "exclusiveMaximum", "items", "minItems", "maxItems", "uniqueItems", "properties", "patternProperties",
            "additionalProperties", "required", "propertyNames", "anyOf", "oneOf", "allOf", "not", "$ref", "format",
            "minProperties", "maxProperties"}
ANNOTATIONS = {"$schema", "$id", "$defs", "$comment", "title", "description", "default", "examples", "deprecated"}


class SchemaError(Exception):
    """A schema that can't be read."""


class Invalid(ValueError):
    """A value that isn't of its setting's kind (the message says what it must be)."""


def kit_dir(kit=None):
    return pathlib.Path(os.path.expanduser(str(kit or os.environ.get("KIT_DIR") or "~/Claude/Agents/kit")))


# ---- reading schemas ---------------------------------------------------------------------------------------------
_CACHE = {}


def load(name, folder=None):
    """The schema shared/schema/NAME.schema.json (cached). Raises SchemaError."""
    path = pathlib.Path(folder or SCHEMA_DIR) / f"{name}.schema.json"
    key = str(path)
    if key not in _CACHE:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except OSError as e:
            raise SchemaError(f"{path.name}: can't read it ({e.strerror or e})")
        except ValueError as e:
            raise SchemaError(f"{path.name}: not valid JSON ({e})")
        if not isinstance(data, dict):
            raise SchemaError(f"{path.name}: not a JSON object")
        _CACHE[key] = data
    return _CACHE[key]


def names(folder=None):
    """Every schema's name (config, setup, and the JSON files'), sorted."""
    d = pathlib.Path(folder or SCHEMA_DIR)
    try:
        return sorted(p.name[:-len(".schema.json")] for p in d.glob("*.schema.json"))
    except OSError:
        return []


def json_files(folder=None):
    """[(schema name, the file it describes, from Kit's folder)] for the JSON files' schemas."""
    out = []
    for n in names(folder):
        if n in ("config", "setup"):
            continue
        try:
            rel = load(n, folder).get("x-kit-file")
        except SchemaError:
            continue
        if isinstance(rel, str) and rel:
            out.append((n, rel))
    return out


def extensions(kit=None):
    """([(file name, data)], [(file, problem)]) from .install/schema.d/*.json, in name order."""
    d = kit_dir(kit) / EXT_REL
    out, bad = [], []
    try:
        files = sorted(d.glob("*.json"))
    except OSError:
        files = []
    for p in files:
        try:
            data = json.loads(p.read_text(encoding="utf-8-sig"))
            if not isinstance(data, dict):
                raise ValueError("not a JSON object")
        except (OSError, ValueError) as e:
            bad.append((f"{EXT_REL}/{p.name}", f"can't be read ({e}); its keys count as unknown"))
            continue
        out.append((p.name, data))
    return out, bad


def config_schema(kit=None, with_extensions=True):
    """(the run config's schema, with any private keys added, [problems with the additions])."""
    base = load("config")
    if not with_extensions:
        return base, []
    exts, bad = extensions(kit)
    if not exts:
        return base, bad
    merged = dict(base)
    props, pats = dict(base.get("properties") or {}), dict(base.get("patternProperties") or {})
    for name, data in exts:
        c = data.get("config") or {}
        for k, v in (c.get("properties") or {}).items():
            if k in props:
                bad.append((f"{EXT_REL}/{name}", f"{k} is one of Kit's own settings; Kit's definition is used"))
            elif isinstance(v, dict):
                props[k] = dict(v, **{"x-kit": dict(v.get("x-kit") or {}, private=name)})
        for k, v in (c.get("patternProperties") or {}).items():
            try:
                re.compile(k)
            except re.error:
                bad.append((f"{EXT_REL}/{name}", f"the pattern {k!r} isn't a regular expression"))
                continue
            if k not in pats and isinstance(v, dict):
                pats[k] = dict(v, **{"x-kit": dict(v.get("x-kit") or {}, private=name)})
    merged["properties"], merged["patternProperties"] = props, pats
    return merged, bad


def setup_schema(kit=None, with_extensions=True):
    """(the setup files' schema, with any private fields added, [problems with the additions])."""
    base = load("setup")
    if not with_extensions:
        return base, []
    exts, bad = extensions(kit)
    if not exts:
        return base, bad
    merged = dict(base)
    defs = {k: dict(v) for k, v in (base.get("$defs") or {}).items()}
    for name, data in exts:
        for fname, spec in (data.get("setup") or {}).items():
            if not isinstance(spec, dict):
                continue
            entry = defs.setdefault(fname, {"type": "object", "properties": {}})
            props = dict(entry.get("properties") or {})
            for field, v in (spec.get("properties") or {}).items():
                if field not in props and isinstance(v, dict):
                    props[field] = v
            entry["properties"] = props
    merged["$defs"] = defs
    return merged, bad


def key_spec(schema, key):
    """The run config schema's entry for KEY (a property, else the first pattern it matches), or None."""
    props = schema.get("properties") or {}
    if key in props:
        return props[key]
    for pat, spec in (schema.get("patternProperties") or {}).items():
        try:
            if re.search(pat, key):
                return spec
        except re.error:
            continue
    return None


def xkit(spec):
    x = (spec or {}).get("x-kit")
    return x if isinstance(x, dict) else {}


# ---- value kinds: the schema's {"kind": ...} as the tuples kit_settings works with ---------------------------------
def kind_tuple(value, setup=False):
    """{"kind": "int", "min": 1, "max": 600} -> ("int", 1, 600), the form kit_settings' types take; None for text."""
    if not isinstance(value, dict) or not value.get("kind"):
        return None
    k = value["kind"]
    if k in ("int", "float"):
        t = (k, value.get("min"), value.get("max"))
        return t + (True,) if value.get("empty") else t
    if k in ("choice", "choices"):
        return (k, tuple(value.get("values") or ()))
    if k in ("channels", "todo"):
        return (k, value.get("side", "all"))
    if k == "days":
        return ("days", bool(value.get("empty")))
    if k == "int_text":
        return ("int_text", value.get("min"), value.get("max"))
    if k == "path" and setup:
        return ("setup_path",)
    if k in ("model", "url"):
        return (k, True) if value.get("empty") else (k,)
    return (k,)


def num(v, lo, hi, kind, allow_empty=False):
    if v == "" and allow_empty:
        return v
    try:
        x = int(v) if kind == "int" else float(v)
        if kind == "int" and not re.fullmatch(r"\d+", v):
            raise ValueError
    except ValueError:
        raise Invalid(f"must be {'a whole number' if kind == 'int' else 'a number'} from {lo} to {hi}"
                      + (", or empty" if allow_empty else ""))
    if not lo <= x <= hi:
        raise Invalid(f"must be from {lo} to {hi}")
    return v


def ladder_steps(value):
    """"14,28,42" (commas or spaces) -> [14, 28, 42]: three whole numbers of days, 1 to 365, each larger than the one
    before. Raises Invalid otherwise. The nudge ladder for waiting items (WAITING_LADDER; monitor_waiting.py)."""
    parts = [p for p in re.split(r"[,\s]+", (value or "").strip()) if p]
    if len(parts) != 3 or not all(re.fullmatch(r"\d{1,3}", p) for p in parts):
        raise Invalid("must be three numbers of days separated by commas, like 14,28,42")
    steps = [int(p) for p in parts]
    if not all(1 <= x <= 365 for x in steps) or not steps[0] < steps[1] < steps[2]:
        raise Invalid("must be three numbers of days from 1 to 365, each larger than the one before, like 14,28,42")
    return steps


def check_kind(t, value, platform=None, policy=True):
    """VALUE checked against the kind T (a tuple from kind_tuple). Returns the value to write (channels are
    deduplicated), or raises Invalid. PLATFORM (sys.platform's form) decides the macOS- and Windows-only
    channels; POLICY False leaves out the rules the settings page adds on top (work items stay in Microsoft
    365), which an owner may override with --force, so the health check doesn't hold them against a config."""
    platform = platform or sys.platform
    kind = t[0]
    if kind == "onoff" and value not in ("on", "off"):
        raise Invalid('must be "on" or "off"')
    if kind == "yesno" and value.rstrip(".") not in ("yes", "no"):
        raise Invalid('must be "yes" or "no"')
    if kind == "choice" and value not in t[1]:
        raise Invalid("must be one of: " + ", ".join(t[1]))
    if kind in ("int", "float"):
        num(value, t[1], t[2], kind, len(t) > 3 and t[3])
    if kind == "window" and value not in ("", "off"):
        num(value, 1, 1000, "int")
    if kind == "name" and value and not re.fullmatch(r"[^\W\d_][\w .'-]{0,59}", value):
        raise Invalid("must be a name: letters, spaces, hyphens, and apostrophes, up to 60 characters")
    if kind == "ident" and not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,60}", value):
        raise Invalid("must be a field name: letters, digits, and underscores")
    if kind == "profile" and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", value):
        raise Invalid("must be a profile name from models.json: letters, digits, dots, hyphens, and underscores")
    if kind == "email" and not EMAIL.match(value):
        raise Invalid("must be an email address")
    if kind == "emails" and value and not all(EMAIL.match(x.strip()) for x in value.split(";") if x.strip()):
        raise Invalid("must be email addresses separated by semicolons (or empty)")
    if kind == "phrases" and any(len(x) > 120 for x in value.split(";")):
        raise Invalid("must be short names or phrases separated by semicolons, each 120 characters at most (or empty)")
    if kind == "phone_or_email" and value and not (EMAIL.match(value) or PHONE.match(value.replace(" ", ""))):
        raise Invalid("must be a phone number like +15551234567 or an email address")
    if kind == "days":
        parts = value.split()
        if (not parts and not t[1]) or any(p not in "1234567" or len(p) != 1 for p in parts) or \
                len(set(parts)) != len(parts):
            raise Invalid("must be weekday numbers 1 (Monday) to 7 (Sunday), separated by spaces"
                          + ("" if t[1] else ", at least one"))
    if kind == "waits":
        if not value.split() or any(not re.fullmatch(r"\d{1,4}", p) or int(p) > 3600 for p in value.split()):
            raise Invalid("must be seconds (0 to 3600) separated by spaces")
    if kind == "ladder":
        ladder_steps(value)
    if kind == "hours" and value and not re.fullmatch(
            r"(?i)(\d{1,2}(:[0-5]\d)?\s*(am|pm)?)\s*-\s*(\d{1,2}(:[0-5]\d)?\s*(am|pm)?)", value.strip()):
        raise Invalid("must be two times, like 22:00-07:00 (or empty)")
    if kind == "modes":
        if not value.split() or any(p not in RUN_MODES for p in value.split()):
            raise Invalid("must be run kinds separated by spaces, from: " + ", ".join(RUN_MODES))
    if kind == "names" and value and not all(re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", p) for p in value.split()):
        raise Invalid("must be connector names separated by spaces")
    if kind == "scope" and not re.fullmatch(r"[\w ,&.()/-]{1,200}", value):
        raise Invalid('must be "all", "mine", or portfolio and program names separated by commas')
    if kind == "path" and value and not (value.startswith("~/") or os.path.isabs(value) or
                                         re.match(r"^[A-Za-z]:[\\/]", value)):
        raise Invalid("must be a full path, or one starting with ~/ (or empty)")
    if kind == "model" and not (value == "" and len(t) > 1) and not (value in MODEL_ALIASES or MODEL_ID.match(value)):
        raise Invalid("must be a model: opus, sonnet, haiku, fable, inherit, or a full claude-... id"
                      + (", or empty" if len(t) > 1 else ""))
    if kind == "url" and not (value == "" and len(t) > 1) and not re.fullmatch(r"https?://[^\s\"'<>]+", value):
        raise Invalid("must be an address starting with https:// (or http://)" + (", or empty" if len(t) > 1 else ""))
    if kind in ("rules", "protect"):
        for item in (x.strip() for x in value.split(";")):
            if not item:
                continue
            if kind == "protect" and "(" not in item and ")" not in item:
                continue                       # a folder or file, not a rule
            if not RULE.match(item) or item.count("(") != item.count(")"):
                raise Invalid(f"{item[:60]!r} isn't a permission rule (Tool, or Tool(what), separated by semicolons)")
    if kind == "tools":
        for item in value.split():
            if not RULE.match(item) or item.count("(") != item.count(")"):
                raise Invalid(f"{item[:60]!r} isn't a tool name or rule (separated by spaces)")
    if kind == "mcp_tools":
        for item in (x.strip() for x in value.split(";")):
            if item and not MCP_TOOL.match(item):
                raise Invalid(f"{item[:60]!r} isn't a full connector tool name (mcp__<server>__<tool>, separated by "
                              "semicolons)")
    if kind == "channels":
        side = t[1]
        chans = value.split()
        if not chans:
            raise Invalid("name at least one channel: " + ", ".join(CHANNELS))
        for ch in chans:
            if ch not in CHANNELS:
                raise Invalid(f"unknown channel {ch!r}; choose from: " + ", ".join(CHANNELS))
            if ch == "imessage" and platform != "darwin":
                raise Invalid("imessage works on macOS only")
            if ch == "sms" and not platform.startswith("win"):
                raise Invalid("sms works on Windows only")
        if policy and side in ("work", "all") and set(chans) & OUTSIDE_M365:
            raise Invalid(f"{', '.join(sorted(set(chans) & OUTSIDE_M365))} runs outside Microsoft 365, so it's not "
                          "used for work items. Set DELIVERY_PERSONAL instead, or use kit-settings delivery ... --force")
        value = " ".join(dict.fromkeys(chans))
    if kind == "todo":
        if value not in TODO_APPS:
            raise Invalid("must be apple or outlook")
        if value == "apple" and platform != "darwin":
            raise Invalid("Apple Reminders works on macOS only")
        if policy and t[1] in ("work", "all") and value in OUTSIDE_M365:
            raise Invalid("Apple Reminders syncs through iCloud, outside Microsoft 365, so it's not used for work "
                          "to-dos. Set TODOS_PERSONAL instead, or use kit-settings todos ... --force")
    return value


def check_setup_kind(t, value):
    """A setup field's whole value (as the page writes it) checked against kind T: the value, or raise Invalid."""
    kind = t[0]
    if SETUP_UNSET.match(value) and kind not in ("date", "yesno"):
        return value                       # "not set." / "optional. ..." / "none." clear any field
    if kind == "setup_path":
        m = re.match(r"`([^`]+)`", value)
        if not m:
            raise Invalid("a path must start with a backticked path, for example `~/Documents/Library` "
                          '(or write "not set." to clear it)')
        if re.match(r"\s*<[^>]+>", m.group(1)):
            raise Invalid("write the real path, not a <placeholder>")
    if kind == "date":
        m = DATE.match(value)
        if not m:
            raise Invalid("must be a date as DD-Mmm-YYYY, for example 02-Oct-2026")
        import datetime as dt
        try:
            dt.date(int(m.group(3)), MONTHS.index(m.group(2)) + 1, int(m.group(1)))
        except ValueError:
            raise Invalid("that date doesn't exist")
    if kind == "days_text":
        m = re.match(r"^(\d+)\b", value)
        if not m or not 1 <= int(m.group(1)) <= 3650:
            raise Invalid("must start with a number of days from 1 to 3650, for example \"14 days\"")
    if kind == "int_text":
        m = re.match(r"^(\d+)\b", value)
        if not m or not t[1] <= int(m.group(1)) <= t[2]:
            raise Invalid(f"must start with a whole number from {t[1]} to {t[2]}")
    if kind == "kit_id" and not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,39}\.?", value):
        raise Invalid("must be 3 to 40 lowercase letters, digits, and hyphens")
    if kind == "quality" and not re.fullmatch(r"min \d{1,3}, days \d{1,4}\.?", value):
        raise Invalid('must read "min N, days N", for example "min 3, days 90"')
    if kind == "yesno" and value.rstrip(".") not in ("yes", "no"):
        raise Invalid('must be "yes" or "no"')
    if kind == "choice" and value.rstrip(".").strip("`").lower() not in t[1]:
        raise Invalid("must be one of: " + ", ".join(t[1]))
    if kind == "choices":
        items = [x.strip().strip("`").lower() for x in re.split(r"[,;]", value.rstrip(".")) if x.strip()]
        bad = [x for x in items if x not in t[1]]
        if not items or bad:
            raise Invalid(f"{', '.join(bad) or 'nothing'}: must be none, or some of: " + ", ".join(t[1]))
    return value


def read_problem(t, raw):
    """What's wrong with a setup field's value as Kit's tools read it (RAW, the field's whole text), or None. More
    lenient than the page's check_setup_kind, which says how to write a value: the tools find a number or a date
    anywhere in the text, and take a choice from its first word."""
    import datetime as dt
    kind = t[0]
    if not raw or SETUP_UNSET.match(raw):
        return None
    if kind == "date":
        m = re.search(r"(\d{4})-(\d{2})-(\d{2})", raw)
        if m:
            try:
                dt.date(int(m[1]), int(m[2]), int(m[3]))
                return None
            except ValueError:
                return "has a date that doesn't exist"
        m = re.search(r"\b(\d{1,2})-([A-Z][a-z]{2})-(\d{4})\b", raw)
        if m and m[2] in MONTHS:
            try:
                dt.date(int(m[3]), MONTHS.index(m[2]) + 1, int(m[1]))
                return None
            except ValueError:
                return "has a date that doesn't exist"
        return "has no date the tools can read (write it as DD-Mmm-YYYY, for example 02-Oct-2026)"
    if kind in ("days_text", "int_text"):
        lo, hi = (1, 3650) if kind == "days_text" else (t[1], t[2])
        m = re.search(r"\d+", raw)
        if not m:
            return f"has no number, so the tools use their default (write a number from {lo} to {hi})"
        if not lo <= int(m.group(0)) <= hi:
            return f"must be a number from {lo} to {hi}"
        return None
    if kind == "quality":
        if not re.search(r"\b(min|days)\s*\d+", raw):
            return 'has neither "min N" nor "days N", so kit-quality uses its defaults (write "min 3, days 90")'
        return None
    value = field_value(raw).strip("`\"'").rstrip(".").strip()
    if kind == "kit_id" and not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,39}", value.lower()):
        return "must be 3 to 40 lowercase letters, digits, and hyphens, so nothing is shared until it is"
    if kind == "yesno" and value.lower() not in ("yes", "no"):
        return 'must start with "yes" or "no"'
    if kind == "choice" and value.lower() not in t[1]:
        return "must be one of: " + ", ".join(t[1])
    if kind == "choices":
        items = [x.strip().strip("`").lower() for x in re.split(r"[,;]", value) if x.strip()]
        bad = [x for x in items if x not in t[1]]
        if bad:
            return f"has {len(bad)} that Kit doesn't know; it takes none, or some of: " + ", ".join(t[1])
    return None


# ---- the JSON Schema subset -----------------------------------------------------------------------------------
def _type_ok(v, t):
    if isinstance(t, list):
        return any(_type_ok(v, x) for x in t)
    return {"string": isinstance(v, str), "boolean": isinstance(v, bool), "null": v is None,
            "integer": isinstance(v, int) and not isinstance(v, bool),
            "number": isinstance(v, (int, float)) and not isinstance(v, bool),
            "array": isinstance(v, list), "object": isinstance(v, dict)}.get(t, False)


def _format_ok(v, fmt):
    if not isinstance(v, str):
        return True
    if fmt == "date":
        import datetime as dt
        try:
            dt.date.fromisoformat(v)
            return len(v) == 10
        except ValueError:
            return False
    if fmt == "regex":
        try:
            re.compile(v)
            return True
        except re.error:
            return False
    if fmt == "email":
        return bool(EMAIL.match(v))
    if fmt == "uri":
        return bool(re.match(r"^[a-z][a-z0-9+.-]*://\S+$", v))
    return True


def _resolve(ref, root):
    if not ref.startswith("#/"):
        raise SchemaError(f"$ref {ref!r}: only references inside the same schema (#/...) are supported")
    node = root
    for part in ref[2:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if not isinstance(node, dict) or part not in node:
            raise SchemaError(f"$ref {ref!r} doesn't resolve")
        node = node[part]
    return node


def _where(path):
    return path or "the file"


def validate(value, schema, root=None, path=""):
    """[problem] for VALUE against SCHEMA (the subset in KEYWORDS); ROOT resolves $ref."""
    root = root if root is not None else schema
    out = []
    if schema is True or schema == {}:
        return out
    if schema is False:
        return [f"{_where(path)}: not allowed here"]
    if "$ref" in schema:
        out += validate(value, _resolve(schema["$ref"], root), root, path)
    for sub in schema.get("allOf", []):
        out += validate(value, sub, root, path)
    if "anyOf" in schema and not any(not validate(value, s, root, path) for s in schema["anyOf"]):
        out.append(f"{_where(path)}: doesn't match any of the forms it may take")
    if "oneOf" in schema and sum(1 for s in schema["oneOf"] if not validate(value, s, root, path)) != 1:
        out.append(f"{_where(path)}: must match exactly one of the forms it may take")
    if "not" in schema and not validate(value, schema["not"], root, path):
        out.append(f"{_where(path)}: has a form it may not take")
    if "type" in schema and not _type_ok(value, schema["type"]):
        t = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        out.append(f"{_where(path)}: must be {' or '.join(TYPE_WORDS.get(x, x) for x in t)}, not {type_name(value)}")
        return out
    if "const" in schema and value != schema["const"]:
        out.append(f"{_where(path)}: must be {json.dumps(schema['const'])}")
    if "enum" in schema and value not in schema["enum"]:
        out.append(f"{_where(path)}: must be one of {', '.join(json.dumps(x) for x in schema['enum'])}")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            out.append(f"{_where(path)}: can't be empty" if schema.get("minLength") == 1 else
                       f"{_where(path)}: shorter than {schema['minLength']} characters")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            out.append(f"{_where(path)}: longer than {schema['maxLength']} characters")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            out.append(f"{_where(path)}: doesn't have the form it needs"
                       + (f" ({schema['x-kit-form']})" if schema.get("x-kit-form") else ""))
        if "format" in schema and not _format_ok(value, schema["format"]):
            out.append(f"{_where(path)}: not a valid {schema['format']}")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            out.append(f"{_where(path)}: below {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            out.append(f"{_where(path)}: above {schema['maximum']}")
        if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
            out.append(f"{_where(path)}: must be above {schema['exclusiveMinimum']}")
        if "exclusiveMaximum" in schema and value >= schema["exclusiveMaximum"]:
            out.append(f"{_where(path)}: must be below {schema['exclusiveMaximum']}")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            out.append(f"{_where(path)}: needs at least {schema['minItems']} item(s)")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            out.append(f"{_where(path)}: more than {schema['maxItems']} items")
        if schema.get("uniqueItems"):
            seen = []
            for i, v in enumerate(value):
                if v in seen:
                    out.append(f"{_where(path)}: item {i + 1} repeats an earlier one")
                    break
                seen.append(v)
        if "items" in schema:
            for i, v in enumerate(value):
                out += validate(v, schema["items"], root, f"{path}[{i}]")
    if isinstance(value, dict):
        props = schema.get("properties") or {}
        pats = schema.get("patternProperties") or {}
        for k in schema.get("required", []):
            if k not in value:
                out.append(f"{_where(path)}: needs {json.dumps(k)}")
        if len(value) < schema.get("minProperties", 0):
            out.append(f"{_where(path)}: needs at least {schema['minProperties']} entr(ies)")
        if "maxProperties" in schema and len(value) > schema["maxProperties"]:
            out.append(f"{_where(path)}: more than {schema['maxProperties']} entries")
        extra = schema.get("additionalProperties", True)
        for k, v in value.items():
            sub = f"{path}.{k}" if path else str(k)
            if "propertyNames" in schema and validate(k, schema["propertyNames"], root, ""):
                out.append(f"{_where(path)}: {json.dumps(k)[:60]} isn't a name it takes")
            matched = False
            if k in props:
                out += validate(v, props[k], root, sub)
                matched = True
            for pat, s in pats.items():
                if re.search(pat, k):
                    out += validate(v, s, root, sub)
                    matched = True
            if matched:
                continue
            if extra is False:
                close = difflib.get_close_matches(k, list(props), n=1, cutoff=0.75)
                out.append(f"{_where(path)}: {json.dumps(k)[:60]} isn't a key it takes"
                           + (f" (did you mean {json.dumps(close[0])}?)" if close else ""))
            elif isinstance(extra, dict):
                out += validate(v, extra, root, sub)
    return out


TYPE_WORDS = {"string": "text", "array": "a list", "object": "an object", "integer": "a whole number",
              "number": "a number", "boolean": "true or false", "null": "null"}


def type_name(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true or false"
    if isinstance(v, (int, float)):
        return "a number"
    if isinstance(v, str):
        return "text"
    if isinstance(v, list):
        return "a list"
    return "an object"


def unsupported(schema, path="schema"):
    """[(where, keyword)] for keywords in SCHEMA this validator doesn't implement (x- annotations aside)."""
    out = []
    if isinstance(schema, dict):
        for k, v in schema.items():
            if k.startswith("x-"):
                continue
            if k not in KEYWORDS and k not in ANNOTATIONS:
                out.append((path, k))
            if k in ("properties", "patternProperties", "$defs"):
                for name, sub in (v or {}).items():
                    out += unsupported(sub, f"{path}.{k}.{name}")
            elif k in ("items", "additionalProperties", "propertyNames", "not") and isinstance(v, dict):
                out += unsupported(v, f"{path}.{k}")
            elif k in ("anyOf", "oneOf", "allOf"):
                for i, sub in enumerate(v):
                    out += unsupported(sub, f"{path}.{k}[{i}]")
    return out


# ---- the checks --------------------------------------------------------------------------------------------------
def problem(file, message, line=None, key=None, level="warn"):
    return {"file": file, "line": line, "key": key, "message": message, "level": level}


def unquote(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        v = v[1:-1]
    return v


def shell_problem(raw):
    """What the shell, or Kit's own readers, would get wrong in a config line's value (RAW, after the =), or None.
    The scheduled runs read the file as shell; Kit's Python tools read KEY="value" and take the value as it
    stands, so a comment after it, or a second word, reads differently in each."""
    v = raw.strip()
    if not v:
        return None
    if v[0] in "\"'":
        q, i = v[0], 1
        while i < len(v):
            if q == '"' and v[i] == "\\":
                i += 2
                continue
            if v[i] == q:
                break
            i += 1
        else:
            return "has a quote that isn't closed, so the scheduled runs can't read the config past this line"
        rest = v[i + 1:]
        if not rest:
            return None
        if rest[:1].isspace() and rest.lstrip().startswith("#"):
            return ("has a comment after the value, which Kit's own tools read as part of it; put the comment on "
                    "its own line")
        return "has more after its closing quote; write it as KEY=\"value\""
    word, _, rest = v.partition(" ") if " " in v else (v, "", "")
    if "\t" in word:
        word, _, rest = word.partition("\t")
    if rest.strip():
        if rest.lstrip().startswith("#"):
            return ("has a comment after the value, which Kit's own tools read as part of it; put the comment on "
                    "its own line")
        return ("has spaces but no quotes, so the shell sets only the first word and runs the rest as a command; "
                "write it as KEY=\"value with spaces\"")
    if re.search(r"[;&|<>`()\"']", word):
        return "has a shell character (; & | < > ` ( ) or a quote) outside quotes; write it as KEY=\"value\""
    return None


def check_config(kit=None, platform=None):
    """Problems in the run config: [Problem]."""
    kit = kit_dir(kit)
    path = kit / CONFIG_REL
    rel = CONFIG_REL
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError) as e:
        return [problem(rel, f"can't be read ({e})")]
    try:
        schema, bad = config_schema(kit)
    except SchemaError as e:
        return [problem("shared/schema", str(e))]
    out = [problem(f, b) for f, b in bad]
    known = list(schema.get("properties") or {})
    seen = {}
    for n, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        m = CONFIG_LINE.match(line)
        if not m:
            hint = ""
            lk = re.match(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=", line)
            if lk and lk.group(1).upper() in known and not line.lstrip().startswith("export"):
                hint = f" (keys are upper case: {lk.group(1).upper()})"
            elif lk:
                hint = " (write it as KEY=\"value\", with nothing before the key)"
            out.append(problem(rel, "isn't a setting line Kit reads" + hint, line=n))
            continue
        key, raw = m.group(1), m.group(2)
        if key in seen:
            seen[key].append(n)
        else:
            seen[key] = [n]
        sp = shell_problem(raw)
        if sp:
            out.append(problem(rel, f"{key} {sp}", line=n, key=key))
            continue
        spec = key_spec(schema, key)
        if spec is None:
            close = difflib.get_close_matches(key, known, n=1, cutoff=0.8)
            out.append(problem(rel, f"{key} isn't a setting Kit knows" +
                               (f" (did you mean {close[0]}?)" if close else
                                f"; if a tool of your own reads it, add it to {EXT_REL}/"), line=n, key=key))
            continue
        t = kind_tuple(xkit(spec).get("value"))
        if t is None:
            continue
        value = unquote(raw)
        try:
            check_kind(t, value, platform=platform, policy=False)
        except Invalid as e:
            out.append(problem(rel, f"{key} {e}", line=n, key=key))
    for key, lines in seen.items():
        if len(lines) > 1:
            out.append(problem(rel, f"{key} is set {len(lines)} times (lines {', '.join(map(str, lines))}); the "
                                    f"runs use the last one", line=lines[-1], key=key))
    return out


def parse_fields(text):
    """[(line number, field, value)] for each '- **Field:** value' line; the value runs on over its wrapped lines."""
    lines = text.splitlines()
    out, i = [], 0
    while i < len(lines):
        m = FIELD_LINE.match(lines[i])
        if not m:
            i += 1
            continue
        parts, j = [m.group(2).strip()], i + 1
        while j < len(lines) and lines[j].strip() and lines[j][:1] in (" ", "\t"):
            parts.append(lines[j].strip())
            j += 1
        out.append((i + 1, m.group(1), " ".join(p for p in parts if p)))
        i = j
    return out


def field_value(raw):
    """What the tools read from a field: a backticked word or path at its start, else the text before its first
    sentence's full stop (as kit-publish and kit_compliance read them)."""
    v = (raw or "").strip()
    b = re.match(r"`([^`]+)`", v)
    return b.group(1) if b else re.split(r"\.(?:\s|$)", v, maxsplit=1)[0].strip()


def check_setup(kit=None):
    """Problems in the setup files: [Problem]. Path fields are the health check's own "Setup paths" line."""
    kit = kit_dir(kit)
    ctx = kit / "memory/context"
    try:
        schema, bad = setup_schema(kit)
    except SchemaError as e:
        return [problem("shared/schema", str(e))]
    out = []
    for fname, spec in sorted((schema.get("$defs") or {}).items()):
        path = ctx / fname
        try:
            text = path.read_text(encoding="utf-8")
        except (FileNotFoundError, NotADirectoryError):
            continue
        except (OSError, UnicodeDecodeError) as e:           # there and unreadable was passed over like one that isn't there (1.10)
            out.append(problem(f"memory/context/{fname}", f"can't be read ({getattr(e, 'strerror', '') or 'it is not UTF-8 text'})"))
            continue
        rel = f"memory/context/{fname}"
        props = spec.get("properties") or {}
        fields = parse_fields(text)
        present = {f for _, f, _ in fields}
        for n, field, raw in fields:
            fs = props.get(field)
            if fs is None:
                missing = [k for k in props if k not in present]
                close = difflib.get_close_matches(field, missing, n=1, cutoff=0.85)
                if close:
                    out.append(problem(rel, f"\"{field}\" isn't a field Kit reads here (did you mean \"{close[0]}\"?); "
                                            f"the tools read \"{close[0]}\" as not set", line=n, key=field))
                continue
            t = kind_tuple(xkit(fs).get("value"), setup=True)
            if t is None or t[0] == "setup_path":
                continue
            why = read_problem(t, raw)
            if why:
                out.append(problem(rel, f"{field} {why}", line=n, key=field))
    return out


def json_lines(text):
    """{path: line} for every key and list item in JSON text, each path written as validate() writes it: a.b, a.list[2].c."""
    out, stack, line, at = {}, [], 1, 0                       # a stack of [path, list item or None, the key being read or None]
    for m in re.finditer(r'"(?:[^"\\]|\\.)*"|[{}\[\],:]|[^\s{}\[\],:"]+', text):
        t, line, at = m.group(), line + text.count("\n", at, m.start()), m.start()
        top = stack[-1] if stack else None
        if t in "}]":
            stack.pop()
        elif t == ",":
            if top[1] is None:
                top[2] = None
            else:
                top[1] += 1
        elif t == ":":
            continue
        elif top and top[1] is None and top[2] is None:
            top[2] = f"{top[0]}.{json.loads(t)}" if top[0] else json.loads(t)
            out.setdefault(top[2], line)
        else:
            here = "" if not top else top[2] if top[1] is None else f"{top[0]}[{top[1]}]"
            out.setdefault(here, line)
            if t in "{[":
                stack.append([here, 0 if t == "[" else None, None])
    return out


def line_for(lines, msg):
    """The line of what MSG ("a.b[2].c: why") is about, by json_lines(): the nearest thing above it that's there, or 1."""
    where = max((p for p in lines if p and msg.startswith(p + ":")), key=len, default=msg.split(":", 1)[0])
    while where and where not in lines:
        where = re.sub(r"(?:\.?[^.\[\]]+|\[\d+\]|.)$", "", where)
    return lines.get(where, 1)


def check_json(kit=None, only=None):
    """Problems in the JSON files that have a schema: [Problem]. ONLY limits it to those schema names."""
    kit = kit_dir(kit)
    out = []
    for name, rel in json_files():
        if only and name not in only:
            continue
        for path in sorted(kit.glob(rel)) if any(c in rel for c in "*?[") else [kit / rel]:
            if not path.is_file():
                continue
            r = path.relative_to(kit).as_posix()
            try:
                text = path.read_text(encoding="utf-8-sig")
                data = json.loads(text)
            except UnicodeDecodeError:
                out.append(problem(r, "isn't UTF-8 text"))
                continue
            except ValueError as e:
                out.append(problem(r, f"isn't valid JSON ({e})", line=getattr(e, "lineno", None)))
                continue
            except OSError as e:
                out.append(problem(r, f"can't be read ({e.strerror or e})"))
                continue
            try:
                schema = load(name)
                found = validate(data, schema)
            except SchemaError as e:
                out.append(problem(f"shared/schema/{name}.schema.json", str(e)))
                continue
            lines = json_lines(text) if found else {}
            for msg in found:
                out.append(problem(r, msg, line=None if msg.startswith("the file:") else line_for(lines, msg)))
    return out


def check(kit=None, platform=None):
    """Every configuration file against its schema: [Problem], files in a fixed order."""
    for n in ("config", "setup"):
        try:
            load(n)
        except SchemaError as e:
            return [problem("shared/schema", f"{e}: the configuration files can't be checked")]
    return check_config(kit, platform) + check_setup(kit) + check_json(kit)


def checked_files(kit=None):
    """The configuration files check() reads that exist, from Kit's folder."""
    kit = kit_dir(kit)
    out = [CONFIG_REL] if (kit / CONFIG_REL).is_file() else []
    try:
        defs = load("setup").get("$defs") or {}
    except SchemaError:
        defs = {}
    out += [f"memory/context/{f}" for f in sorted(defs) if (kit / "memory/context" / f).is_file()]
    for _, rel in json_files():
        out += [p.relative_to(kit).as_posix() for p in (sorted(kit.glob(rel)) if any(c in rel for c in "*?[")
                                                        else [kit / rel]) if p.is_file()]
    return out


def describe(p):
    """One line for a Problem."""
    where = p["file"] + (f":{p['line']}" if p.get("line") else "")
    return f"{where}: {p['message']}"


# ---- the mail and calendar tools' exclusion lists ------------------------------------------------------------------
EXCLUSIONS = {"mail": ".install/mail/config.json", "calendar": ".install/calendar/config.json"}


def exclusions_problem(kind, kit=None, path=None):
    """Why KIND's (mail, calendar) config can't be trusted to say what to leave out, or None. No file at all is
    fine: nothing is excluded, as before. A file that can't be read, isn't JSON, or doesn't match its schema
    (an exclude that isn't a list of names, say) is a problem, and the tool reads nothing. PATH: that file
    instead of the one in Kit's folder."""
    rel = EXCLUSIONS[kind]
    path = pathlib.Path(path) if path else kit_dir(kit) / rel
    rel = str(path) if path != kit_dir(kit) / rel else rel
    try:
        os.lstat(path)                                       # a link to a file that's gone is a list that can't be read, not no list (1.10)
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError as e:
        return f"{rel} can't be read ({e})"
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError) as e:
        return f"{rel} can't be read ({e})"
    except ValueError as e:
        return f"{rel} isn't valid JSON ({e})"
    try:
        found = validate(data, load(f"{kind}-config"))
    except SchemaError as e:
        return f"{rel} can't be checked ({e})"
    return f"{rel}: " + "; ".join(found[:3]) if found else None


def main(argv):
    if len(argv) in (2, 4) and argv[0] == "exclusions" and argv[1] in EXCLUSIONS and \
            (len(argv) == 2 or argv[2] == "--file"):
        why = exclusions_problem(argv[1], path=argv[3] if len(argv) == 4 else None)
        if why:
            print(f"{argv[1]}: {why}, so nothing is read until it's fixed (the health check names the problem too)",
                  file=sys.stderr)
            return 1
        return 0
    print("usage: kit_schema.py exclusions mail|calendar [--file PATH]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

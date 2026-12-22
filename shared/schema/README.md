# Kit's configuration schemas

Machine-readable schemas for Kit's configuration files, in JSON Schema (draft 2020-12). The health check
(`doctor.py`, whose problems go in the brief) checks every file against its schema in one line,
"Configuration files"; `kit-schema check` lists each finding with its file and line. Findings name keys and
fields, never their values.

| Schema | The file it checks (in `~/Claude/Agents/kit/`) | Read by |
|---|---|---|
| `config.schema.json` | `.install/shared/morning/config`, the run config | the scheduled runs, and nearly every tool |
| `setup.schema.json` | `memory/context/*.md`, the setup fields (one `$defs` entry per file) | the agents and tools that name each file |
| `connector-guard.schema.json` | `memory/context/connector-guard.json` | connector-guard, kit-connect, the health check |
| `sharing-policy.schema.json` | `memory/context/sharing-policy.json` | kit-publish, kit-team |
| `sharing-db.schema.json` | `memory/context/sharing-db.json` | kit-publish, kit-team (Transport sql) |
| `retention.schema.json` | `memory/context/retention.json` | kit-retention |
| `vsdx-finish.schema.json` | `memory/context/vsdx-finish.json` | vsdx-finish |
| `drawio-styles.schema.json` | `memory/context/drawio-styles.json` | kit-drawio |
| `models.schema.json` | `models.json` | kit-models (whose own check reads what it means) |
| `dates.schema.json` | `dates.json` | kit-dates |
| `expiry.schema.json` | `expiry.json` | kit-expiry |
| `touch.schema.json` | `touch.json` | kit-touch |
| `mail-config.schema.json` | `.install/mail/config.json`, the mail accounts never read | kitmail |
| `calendar-config.schema.json` | `.install/calendar/config.json`, the calendars never read | kitcal, kit-textback |

A JSON schema names its file in `x-kit-file`, so a new schema here is checked with no code change. Keys starting
with `_` are comments in every JSON file. Files whose place you choose are checked by their own tools: a diagram
lint rules file by `kit-diaglint`, a docs manifest by `kit-docs plan`.

## The run config and the setup files

These aren't JSON, so their schemas describe them as objects: each run config key is a property of
`config.schema.json` (a key that's neither a property nor matches a `patternProperties` pattern, such as
`ALLOW_TOOLS_<RUN>`, isn't a setting Kit knows), and each setup file's fields are properties of its `$defs` entry
in `setup.schema.json` (fields Kit doesn't ship are left alone: Kit keeps notes in those files too). Kit's own
annotations are under `x-kit`:

- `value`: the kind of value the setting takes, and its limits, below. No `value` means free text.
- `group`, `label`: where the settings page (`kit-settings ui`) shows a run config key, and its name there; the
  property's `description` is its help.
- `edit`: the settings page may change it. Only keys and fields with `edit` and a `value` are editable there; a
  value is checked by its kind before anything is written.
- `readonly`: why the settings page leaves a setup file, or one field, alone. `edit` on a field overrides its
  file's `readonly`.
- `read_by`: for a setup path field, who reads it (the health check's "Setup paths" line names them).
- `default`: the value "Reset to default" writes, where `config.example` doesn't give one.

The settings page and `kit-settings` take their editable keys, labels, groups, and kinds from these two schemas,
so the page, the command line, and the health check agree.

### Value kinds

| Kind | Takes |
|---|---|
| `onoff`, `yesno` | `on` or `off`; `yes` or `no` |
| `choice` (`values`) | one of the values |
| `choices` (`values`) | none, or some of the values, separated by commas (a setup field) |
| `int`, `float` (`min`, `max`, `empty`) | a whole number, or a number, from min to max; `empty` allows none |
| `window` | minutes from 1 to 1000, or `off` |
| `days` (`empty`) | weekday numbers 1 (Monday) to 7, separated by spaces |
| `waits` | seconds, 0 to 3600, separated by spaces |
| `hours` | two times, like `22:00-07:00`, or empty |
| `modes` | run kinds separated by spaces |
| `channels` (`side`), `todo` (`side`) | delivery channels; a to-do app (`apple` or `outlook`), with the platform each works on |
| `name`, `ident`, `email`, `phone_or_email`, `names`, `scope` | a person's name; a field name; an address; a number or an address; connector or entry names separated by spaces; `all`, `mine`, or names |
| `path` | a full path, or one starting with `~/`; in a setup file, a backticked path first in the field |
| `model` (`empty`) | `opus`, `sonnet`, `haiku`, `fable`, `inherit`, or a full `claude-...` id |
| `url` (`empty`) | an address starting with `https://` (or `http://`) |
| `rules` | permission rules (`Tool` or `Tool(what)`) separated by semicolons |
| `tools` | tool names or rules separated by spaces |
| `mcp_tools` | full connector tool names (`mcp__<server>__<tool>`) separated by semicolons |
| `protect` | folders, files, or rules separated by semicolons |
| `date`, `days_text`, `int_text` (`min`, `max`), `kit_id`, `quality` | setup fields: a date (DD-Mmm-YYYY); a number of days; a number; a Kit id; `min N, days N` |

The health check reads setup fields the way the tools do: a number or a date anywhere in the text, a choice from
its first word. The settings page asks for the plain form when you write one.

## Keys for your own tools

Tools of your own (in `.install/bin`, say) that read the run config or a setup file add their keys in
`.install/schema.d/*.json`, which stays in your Kit and is never shared or published:

```json
{
  "_about": "Keys for the tools in .install/bin.",
  "config": {
    "properties": {
      "MY_TOOL_TIMEOUT": {"type": "string", "description": "my-tool's time limit (s)",
                          "x-kit": {"value": {"kind": "int", "min": 60, "max": 3600}}},
      "MY_TOOL_FOLDER": {"type": "string"}
    },
    "patternProperties": {"^MY_TOOL_[A-Z]+_DAYS$": {"type": "string"}}
  },
  "setup": {"my-notes.md": {"properties": {"Folder": {"type": "string", "x-kit": {"value": {"kind": "path"}}}}}}
}
```

A key with no `value` is known and never checked. A key Kit's own schema already has keeps Kit's definition.

## The validator

`shared/kit_schema.py` implements the part of JSON Schema these files use: `type`, `enum`, `const`, `pattern`,
`format` (`date`, `regex`, `email`, `uri`), `minLength`, `maxLength`, `minimum`, `maximum`, `exclusiveMinimum`,
`exclusiveMaximum`, `items`, `minItems`, `maxItems`, `uniqueItems`, `properties`, `patternProperties`,
`additionalProperties`, `required`, `propertyNames`, `minProperties`, `maxProperties`, `anyOf`, `oneOf`, `allOf`,
`not`, and `$ref` within a schema. `tests/test_schema.py` fails when a schema here uses any other keyword, so
nothing in a schema is quietly ignored.

The mail and calendar commands check their exclusion lists against `mail-config.schema.json` and
`calendar-config.schema.json` before they read anything: a list that doesn't match its schema stops them,
rather than letting an excluded account or calendar through.

# SITE_TITLE

A personal how-to site built by `kit-docsite`: how-tos, links, reference notes, and Kit's own docs.

## Build and open

    kit-docsite build      # refreshes the generated pages, builds site/, checks it
    kit-docsite open       # opens site/index.html
    kit-docsite check      # page rules and the built site's outside fetches

Search works from the file (offline plugin, with the iframe-worker shim vendored in `docs/assets/javascripts/`).
No server runs, and nothing is fetched from the internet when you open it.

## Layout

- `docs/`: the pages, in plain Markdown. Edit these.
- `docs/_templates/how-to.md`: the page template `kit-docsite new` copies.
- `docs/kit/` and `docs/reference/glossary.md`: **generated** on every build from Kit's docs and Kit's glossary.
  Edit the sources, not these.
- `site/`: the built site. Disposable.

## Writing rules (so the site can move to SharePoint or Confluence later)

- Every page starts with front matter: `title`, `tags`, `owner`, `reviewed` (DD-Mmm-YYYY).
- Use only headings, lists, tables, links, code blocks, callouts (`!!! note`, `!!! warning`, `!!! tip`),
  collapsible sections (`??? note`), tabs, and task lists. Each has a Confluence macro or SharePoint web part.
- No raw HTML, no secrets (refer to credentials by Keychain or Credential Manager entry name).
- Links between pages are relative Markdown links (`../links.md`).

`kit-docsite check` enforces these.

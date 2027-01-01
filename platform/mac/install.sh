#!/bin/bash
# install.sh: install Kit, your Claude Code agent, on this Mac.
#
#   bash install.sh
#
# Everything Kit needs is copied into ~/Claude/Agents/kit, including this installer, so the
# downloaded copy can be deleted afterward (it offers to do that for you). Outside that folder,
# it adds one line to ~/.claude/CLAUDE.md and some entries to ~/.claude/settings.json, after
# backing both up. Claude Code's auto memory is left alone.
# Safe to re-run: Kit's memory, queue, status, lessons, and preferences are never overwritten.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"   # platform/mac within the package
ROOT="$(cd "$SRC/../.." && pwd)"                        # package root (holds kit/, shared/, platform/)
die() { printf 'install: %s\n' "$*" >&2; exit 1; }
[ "$#" -eq 0 ] || die "install.sh takes no options."

PY="$(command -v python3 || true)"
[ -n "$PY" ] || die "python3 not found. Run: xcode-select --install   then run this installer again."
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' 2>/dev/null \
  || die "python3 didn't run, or it's older than 3.8. If macOS offered to install the command line developer tools, accept, then run this again."
[ -f "$ROOT/shared/kit_setup.py" ] && [ -d "$ROOT/kit" ] \
  || die "run this from the unzipped kit-agent folder, or from ~/Claude/Agents/kit/.install/platform/mac."
command -v claude > /dev/null 2>&1 \
  || printf 'install: note: Claude Code (claude) is not on your PATH yet. Kit will be ready once it is.\n'

umask 077
# Before anything changes: a snapshot of the current configuration, when an earlier install has kit-config
# (kit-config list shows it; kit-config restore ID puts it back).
KC="$HOME/Claude/Agents/kit/.install/shared/bin/kit-config"
if [ -f "$KC" ]; then
  "$PY" "$KC" snapshot --note "before install" --quiet || printf 'install: note: no configuration snapshot was taken.\n'
fi
"$PY" "$ROOT/shared/kit_setup.py" check
"$PY" "$ROOT/shared/kit_setup.py" scaffold
"$PY" "$ROOT/shared/kit_setup.py" activate
# Put the everyday commands on the PATH (~/.local/bin), pointing at Kit's own copy.
mkdir -p "$HOME/.local/bin"
# >>> kit-commands: written by kit-commands sync from shared/commands.json; edit the registry, not these lines
for tool in todo kit kit-queue kit-meetprep kit-triage kit-awaiting kit-threads kit-handoffs kit-heatmap kit-commitments kit-actions kit-closure kit-holds kit-oneonone kit-wins kit-feedback kit-decision-journal kit-edits kit-cooloff kit-meetload kit-tradeinsights kit-author kit-dates kit-touch kit-memo kit-imposter kit-errands kit-offline kit-quarter kit-lent kit-meals kit-household kit-library kit-textback kit-letter kit-settings kit-docs-archive kit-config kit-airegister kit-answers kit-bundle kit-recovery kit-fitness kit-refarch kit-precedent kit-sysprofile kit-signoff kit-inplace kit-spcheck kit-derive kit-pdfdiff kit-render kit-cover kit-legibility kit-comments kit-diagtext kit-dedupe kit-acronyms kit-glossary kit-tables kit-pages kit-docsite kit-upkeep kit-audio-brief kit-facts kit-drift kit-docs kit-selfeval kit-360 kit-timeoff kit-trace kit-iadrift kit-csf kit-sizing kit-diagram-diff kit-diaglint kit-onepager kit-readtime kit-patterns kit-preread kit-review-loop kit-second-opinion kit-rehearse kit-boardasks kit-notecoach kit-decisions kit-principles kit-revisit kit-links kit-viewpoints kit-coverage kit-controls kit-exceptions kit-pbc kit-vendors kit-cmdb kit-wsjf kit-oncall kit-golive kit-incidents kit-interface kit-digest kit-archradar kit-questions kit-templatecheck kit-holes kit-precheck kit-alerts kit-stakeholders kit-labcheck kit-lifecycle kit-depradar kit-timeline kit-roadmap kit-techdebt kit-project kit-quality kit-team kit-teammap kit-peer-lessons kit-peers kit-plugin kit-models kit-homelab kit-lane kit-delegate kit-chat kit-run kit-evals kit-brieflint kit-reportcard kit-pause kit-permissions kit-connect kit-mcp-env kit-ppmx kit-backup kit-selftest kit-audit-export kit-restday kit-unsent kit-textaudit kit-audience kit-a11y kit-power kit-storage kit-sandbox kit-sync-doctor kit-hooks kit-tasks kit-logs kit-upgrades kit-quietday kit-changes kit-approvals kit-sections kit-tuning kit-shortcuts kit-retention kit-outlook kit-calcache kit-degraded kit-whatsnew kit-life kit-wrap kit-sessions kit-reliability kit-replay kit-undo kit-why kit-home kit-preview kit-try kit-privacy kit-cost kit-expiry kit-tickets kit-mcp-watch kit-toolwatch kit-metrics kit-update kit-formats kit-version kit-schema kit-commands kit-sign kit-audit; do
# <<< kit-commands
  ln -sf "$HOME/Claude/Agents/kit/.install/shared/bin/$tool" "$HOME/.local/bin/$tool"
done
# A name you switched off for a trial, or took off, stays off (1.10.1; kit-commands retire trials).
"$PY" "$HOME/Claude/Agents/kit/.install/shared/kit_trialoff.py" --again || printf 'install: note: names you had switched off are on again.\n'
case ":$PATH:" in
  *":$HOME/.local/bin:"*) ;;
  *) printf 'install: note: add ~/.local/bin to your PATH to run todo, kit-settings, kit-update, and the other kit- commands by name.\n' ;;
esac
# How the brief reaches you and which app your to-dos sync with. Asks only when someone is at the
# keyboard; change it any time with: kit-settings
"$PY" "$ROOT/shared/bin/kit-settings" setup || printf 'install: note: settings skipped; run kit-settings setup later.\n'
chmod -R go-rwx "$HOME/Claude/Agents/kit"
# Run the connector guard's hooks in ~/.claude/agents as Claude Code would. Claude Code lets a call
# through when a hook can't start, so a guard that can't run would leave connector calls unguarded.
"$PY" "$ROOT/shared/kit_setup.py" guardcheck \
  || die "Kit is installed, but its connector guard doesn't work (see above). Fix that, then run this installer again."
# Policy drift test: does every ask rule still fire when its command is chained or wrapped, and does an allow rule let
# one through? Read only and never fatal: it prints the gaps and the rule that would close each (POLICY_DRIFT="off"
# skips it).
"$PY" "$ROOT/shared/bin/kit-permissions" drift --installer \
  || printf 'install: note: the policy drift test did not run; run kit-permissions drift later.\n'

cat <<MSG

Kit is installed in $HOME/Claude/Agents/kit (only your account can open it).

Next:
  1. Start Claude Code in any folder:   claude
  2. Run /context and check that KIT.md is listed under Memory files.
  3. Say: Kit, introduce yourself.

To take Kit out of Claude Code:  bash ~/Claude/Agents/kit/.install/platform/mac/uninstall.sh
To put it back later:            bash ~/Claude/Agents/kit/.install/platform/mac/install.sh
MSG

# Offer to remove the downloaded installer. Only a folder named kit-agent* directly inside
# ~/Downloads qualifies, and only when someone is at the keyboard to say yes.
case "$ROOT" in
  "$HOME/Downloads/"*/*) ;;   # nested deeper than ~/Downloads/<folder>: leave it alone
  "$HOME/Downloads/"kit-agent*)
    if [ -t 0 ] && [ -t 1 ]; then
      printf '\nKit has its own copy of the installer now. Delete the download (%s' "$ROOT"
      ZIP="$HOME/Downloads/kit-agent.zip"
      [ -f "$ZIP" ] && printf ' and %s' "$ZIP"
      printf ')? [y/N] '
      answer=""
      read -r answer || answer=""
      case "$answer" in
        y|Y|yes|Yes|YES)
          rm -rf "$ROOT"
          [ -f "$ZIP" ] && rm -f "$ZIP"
          printf 'Deleted. Nothing from Kit is left in ~/Downloads.\n' ;;
        *)
          printf 'Kept. You can delete %s whenever you like.\n' "$ROOT" ;;
      esac
    fi ;;
esac
exit 0

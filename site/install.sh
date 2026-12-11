#!/bin/sh
# BitRoot installer (ADR 0029). Read it before running it:
#   curl -LsSf https://bitroot-delta.vercel.app/install.sh | less
#
# Install or upgrade:  curl -LsSf https://bitroot-delta.vercel.app/install.sh | sh
# Install only:        curl -LsSf https://bitroot-delta.vercel.app/install.sh | sh -s -- --no-setup
# Uninstall:           curl -LsSf https://bitroot-delta.vercel.app/install.sh | sh -s -- --remove
#
# What it does: checks for uv (asks before installing it), downloads BitRoot 0.1.0b20
# from this site, checks its SHA-256, and installs the `bitroot` command with
# `uv tool install`. If that command's folder is not on your PATH, it runs
# `uv tool update-shell` so new terminals find it (BITROOT_NO_MODIFY_PATH=1 skips this).
# Then, in a terminal, it offers to set up a project: you drag its folder in, pick your
# agent, and it runs `bitroot setup` there (ADR 0053), which asks before changing the
# agent's settings. It needs no sudo, never writes into your projects, and sends
# nothing anywhere. Your data stays in ~/.bitroot (or $BITROOT_HOME).
set -eu

BASE="${BITROOT_INSTALL_BASE:-https://bitroot-delta.vercel.app}"
VERSION="0.1.0b20"
WHEEL="bitroot-0.1.0b20-py3-none-any.whl"
URL_PATH="dl/283329cb6e74b8a0/bitroot-0.1.0b20-py3-none-any.whl"
SHA256="283329cb6e74b8a0616324f66882ea30892a5743a255124ffbc8d27d6d581c23"

say() { printf '%s\n' "$*"; }
fail() { printf 'bitroot install: %s\n' "$*" >&2; exit 1; }

case "$(uname -s)" in
  Darwin | Linux) ;;
  *) fail "this installer supports macOS and Linux. On Windows, use WSL for now." ;;
esac

# uv may be installed but not on PATH in a fresh shell.
for dir in "$HOME/.local/bin" "$HOME/.cargo/bin"; do
  if ! command -v uv >/dev/null 2>&1 && [ -x "$dir/uv" ]; then PATH="$dir:$PATH"; fi
done

SETUP=1
[ "${1:-}" = "--no-setup" ] && SETUP=0
# An agent name (`sh -s cursor`, or --agent NAME) skips the agent question.
AGENT="${BITROOT_AGENT:-}"
prev=""
for arg in "$@"; do
  [ "$prev" = "--agent" ] && AGENT="$arg"
  case "$arg" in
    --agent=*) AGENT="${arg#--agent=}" ;;
    claude | codex | cursor | gemini | copilot | windsurf | opencode) AGENT="$arg" ;;
    --agent | --no-setup | --remove) ;;
    *) [ "$prev" = "--agent" ] ||
      fail "unknown option '$arg' (use --no-setup, --remove, --agent NAME or an agent name)" ;;
  esac
  prev="$arg"
done
case "$AGENT" in
  "" | claude | codex | cursor | gemini | copilot | windsurf | opencode) ;;
  *) fail "unknown agent '$AGENT' (claude, codex, cursor, gemini, copilot, windsurf or opencode)" ;;
esac

if [ "${1:-}" = "--remove" ]; then
  command -v uv >/dev/null 2>&1 || fail "uv is not installed, so neither is bitroot."
  if ! uv tool list 2>/dev/null | grep -q '^bitroot '; then
    say "BitRoot is not installed; nothing to remove."
    exit 0
  fi
  uv tool uninstall bitroot
  say "Removed the bitroot command. Data in ${BITROOT_HOME:-$HOME/.bitroot} was kept."
  say "Agents you connected still list it; remove it in each one (for Claude Code: 'claude mcp remove bitroot')."
  exit 0
fi

if ! command -v uv >/dev/null 2>&1; then
  say "BitRoot installs with uv (Astral's Python package manager), which was not found."
  answer=""
  if (exec </dev/tty) 2>/dev/null; then
    printf 'Install uv now with its official installer, https://astral.sh/uv/install.sh? [Y/n] '
    read -r answer </dev/tty || answer="n"
  else
    answer="${BITROOT_INSTALL_UV:-n}"
  fi
  case "$answer" in
    "" | y | Y | yes | Yes)
      curl -LsSf https://astral.sh/uv/install.sh | sh
      PATH="$HOME/.local/bin:$PATH"
      command -v uv >/dev/null 2>&1 || fail "uv did not install; see https://docs.astral.sh/uv/"
      ;;
    *) fail "install uv (https://docs.astral.sh/uv/), then run this again." ;;
  esac
fi

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT INT TERM

say "Downloading BitRoot ${VERSION}…"
curl -fsSL "$BASE/$URL_PATH" -o "$tmp/$WHEEL" || fail "download failed: $BASE/$URL_PATH"

if command -v shasum >/dev/null 2>&1; then
  got="$(shasum -a 256 "$tmp/$WHEEL" | cut -d' ' -f1)"
elif command -v sha256sum >/dev/null 2>&1; then
  got="$(sha256sum "$tmp/$WHEEL" | cut -d' ' -f1)"
else
  fail "need shasum or sha256sum to check the download."
fi
[ "$got" = "$SHA256" ] || fail "the download's checksum does not match; nothing was installed."

say "Installing… (uv fetches Python and the dependencies if needed)"
uv tool install --force --reinstall --quiet --python ">=3.12" "bitroot[mcp,api] @ file://$tmp/$WHEEL" \
  || fail "uv could not install BitRoot."

bin_dir="$(uv tool dir --bin)"
bitroot="$bin_dir/bitroot"
say "Installed $("$bitroot" --version)"
case ":$PATH:" in
  *":$bin_dir:"*) on_path=1 ;;
  *)
    on_path=0
    shell_out=""
    if [ "${BITROOT_NO_MODIFY_PATH:-0}" = 1 ]; then
      shell_out="skipped"
    elif shell_out="$(uv tool update-shell 2>&1)"; then
      shell_out="added"
    fi
    case "$shell_out" in
      added) say "Added $bin_dir to your PATH for new terminals (uv tool update-shell)." ;;
      *"already up-to-date"*) say "New terminals already find $bin_dir." ;;
      *) say "Note: $bin_dir is not on your PATH. Run 'uv tool update-shell', then open a new terminal." ;;
    esac
    ;;
esac

# Set up a project now, in the same window: no new terminal, no second command.
if [ "$SETUP" = 1 ] && (exec </dev/tty) 2>/dev/null; then
  here=""
  if [ -d "$PWD/.git" ] && [ "$PWD" != "$HOME" ]; then here="$PWD"; fi
  say ""
  say "Set up a project for your coding agent now (about 10 seconds)."
  if [ -n "$here" ]; then
    printf 'Project folder [Return for %s, or drag another folder here, or s to skip]: ' "$here"
  else
    printf 'Drag your project folder into this window and press Return (or Return to skip): '
  fi
  read -r project </dev/tty || project=""
  # A dragged folder arrives as /path/My\ Project or 'path', often with a trailing space.
  project="$(printf '%s' "$project" | sed -e 's/[[:space:]]*$//' -e "s/^'\(.*\)'$/\1/" \
    -e 's/^"\(.*\)"$/\1/' -e 's/\\\(.\)/\1/g' -e "s|^~|$HOME|")"
  if [ -z "$project" ] && [ -n "$here" ]; then project="$here"; fi
  case "$project" in "" | s | S | skip) project="" ;; esac
  if [ -n "$project" ] && [ ! -d "$project" ]; then
    say "No folder at $project; skipping. Run 'bitroot setup' in your project later."
    project=""
  fi
  if [ -n "$project" ]; then
    # Offer the agents found on this machine first; Claude Code when none is found.
    agents=""
    command -v claude >/dev/null 2>&1 && agents="$agents claude"
    command -v codex >/dev/null 2>&1 && agents="$agents codex"
    { command -v cursor >/dev/null 2>&1 || [ -d /Applications/Cursor.app ]; } && agents="$agents cursor"
    command -v gemini >/dev/null 2>&1 && agents="$agents gemini"
    command -v copilot >/dev/null 2>&1 && agents="$agents copilot"
    { command -v windsurf >/dev/null 2>&1 || [ -d /Applications/Windsurf.app ]; } && agents="$agents windsurf"
    command -v opencode >/dev/null 2>&1 && agents="$agents opencode"
    for a in claude codex cursor gemini copilot windsurf opencode; do
      case " $agents " in *" $a "*) ;; *) agents="$agents $a" ;; esac
    done
    set -- $agents
    [ -n "$AGENT" ] && set -- "$AGENT"
    if [ "$#" -gt 1 ]; then
    say "Which agent?"
    n=0
    for a in "$@"; do
      n=$((n + 1))
      case "$a" in
        claude) label="Claude Code" ;; codex) label="Codex" ;; cursor) label="Cursor" ;;
        gemini) label="Gemini CLI" ;; copilot) label="GitHub Copilot CLI" ;;
        windsurf) label="Windsurf" ;; *) label="OpenCode" ;;
      esac
      say "  $n) $label"
    done
    printf 'Number [1]: '
    read -r pick </dev/tty || pick=""
    case "$pick" in "" | *[!0-9]*) pick=1 ;; esac
    [ "$pick" -ge 1 ] && [ "$pick" -le "$n" ] || pick=1
    eval "agent=\${$pick}"
    else
      agent="$1"
      say "Agent: $agent"
    fi
    say ""
    if ! "$bitroot" setup "$project" --agent "$agent" </dev/tty; then
      say ""
      say "Setup stopped. To finish later: cd \"$project\" && bitroot setup --agent $agent"
      [ "$on_path" = 1 ] || say "(Open a new terminal first so 'bitroot' is found.)"
      exit 0
    fi
    say ""
    if [ "$agent" = claude ] && command -v claude >/dev/null 2>&1; then
      printf 'Start Claude Code in that folder now? [Y/n] '
      read -r answer </dev/tty || answer="n"
      case "$answer" in
        "" | y | Y | yes | Yes) cd "$project" && exec "$bitroot" claude </dev/tty ;;
      esac
    fi
    run="bitroot"
    [ "$on_path" = 1 ] || run="$bitroot"
    if [ "$agent" = claude ]; then
      say "Done. Next time, start with: cd \"$project\" && $run claude (plain 'claude' works too)"
    else
      say "Done. Open that folder in your agent; BitRoot is connected."
    fi
    exit 0
  fi
fi

say ""
say "Next, start Claude Code in your project with BitRoot connected:"
say "  cd /path/to/your/project && bitroot claude"
say "(It sets the project up the first time. After that, plain 'claude' gets BitRoot too.)"
say ""
say "Other agents:"
say "  bitroot setup --agent codex     # or cursor, gemini, copilot, windsurf, opencode"
say "  bitroot setup --agent print     # settings for any other MCP client"
[ "$on_path" = 1 ] || say "(Open a new terminal first so 'bitroot' is found.)"

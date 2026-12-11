#!/bin/sh
# Install the `bitroot` command for your user, from this folder.
#
#   ./install.sh            install or upgrade
#   ./install.sh --remove   uninstall the command (your indexes and memories are kept)
#
# Needs uv (https://docs.astral.sh/uv/). Installs nothing else and changes nothing
# outside uv's tool folders. Your data stays in ~/.bitroot (or $BITROOT_HOME).
set -eu
cd "$(dirname "$0")"

if ! command -v uv >/dev/null 2>&1; then
  echo "BitRoot installs with uv, which was not found."
  echo "Install it first (for example: brew install uv), then run ./install.sh again."
  echo "See https://docs.astral.sh/uv/getting-started/installation/"
  exit 1
fi

if [ "${1:-}" = "--remove" ]; then
  uv tool uninstall bitroot
  echo "Removed the bitroot command. Data in ${BITROOT_HOME:-$HOME/.bitroot} was kept."
  exit 0
fi

uv tool install --force --reinstall --quiet --python 3.13 ".[mcp,api]"
bin_dir="$(uv tool dir --bin)"
echo "Installed $("$bin_dir/bitroot" --version) at $bin_dir/bitroot"

case ":$PATH:" in
  *":$bin_dir:"*) ;;
  *) echo "Note: $bin_dir is not on your PATH. Run 'uv tool update-shell' and open a new terminal." ;;
esac

echo
echo "Next, in the repository you want your agent to understand:"
echo "  cd /path/to/your/project"
echo "  bitroot setup"

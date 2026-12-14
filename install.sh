#!/bin/sh
# Skillshuttle one-line installer for macOS / Linux (no pip needed).
#
# Downloads the single-file zipapp from the GitHub Release (through a
# community mirror by default so it works from mainland China), installs it
# as ~/.local/bin/skillshuttle (executable via its embedded shebang), and
# smoke-runs `skillshuttle version`.
#
# The script is intentionally short and readable: read it before running it.
# It only writes to ~/.local/bin.
#
# Usage:
#   sh install.sh                       # latest release, mirror source
#   sh install.sh 1.2.0 github          # explicit version + direct source
set -eu

VERSION="${1:-}"
SOURCE="${2:-mirror}"
BIN_DIR="$HOME/.local/bin"

# --- resolve the version ---------------------------------------------------
if [ -z "$VERSION" ]; then
  if command -v curl >/dev/null 2>&1; then
    VERSION=$(curl -fsSL --max-time 10 -H "User-Agent: skillshuttle-installer" \
      "https://api.github.com/repos/yxdwind/skillshuttle/releases/latest" \
      | sed -n 's/.*"tag_name": *"\([^"]*\)".*/\1/p' | sed 's/^v//')
  fi
  if [ -z "$VERSION" ]; then
    echo "Could not resolve the latest release (network?). Pass it explicitly:" >&2
    echo "  sh install.sh 1.2.0" >&2
    exit 1
  fi
fi

# --- build the download URL -------------------------------------------------
ASSET="releases/download/v$VERSION/skillshuttle-$VERSION.pyz"
case "$SOURCE" in
  mirror) URL="https://ghproxy.net/https://github.com/yxdwind/skillshuttle/$ASSET" ;;
  github) URL="https://github.com/yxdwind/skillshuttle/$ASSET" ;;
  *) echo "unknown source: $SOURCE (mirror|github)" >&2; exit 1 ;;
esac

# --- download + install ------------------------------------------------------
mkdir -p "$BIN_DIR"
TMP="$BIN_DIR/.skillshuttle.$$.tmp"
echo "Downloading $URL"
if command -v curl >/dev/null 2>&1; then
  curl -fsSL --max-time 120 -o "$TMP" "$URL"
else
  wget -qO "$TMP" --timeout=120 "$URL"
fi
[ "$(wc -c < "$TMP")" -lt 102400 ] && { echo "Download looks wrong ($TMP too small)." >&2; exit 1; }
mv "$TMP" "$BIN_DIR/skillshuttle"
chmod +x "$BIN_DIR/skillshuttle"

# --- PATH hint ---------------------------------------------------------------
case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) echo "NOTE: $BIN_DIR is not on your PATH - add it:  export PATH=\"$BIN_DIR:\$PATH\"" ;;
esac

# --- smoke -------------------------------------------------------------------
"$BIN_DIR/skillshuttle" version
echo "Done. Usage: skillshuttle status / sync / audit ...  (upgrade: re-run with a newer version)"

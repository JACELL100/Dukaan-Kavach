#!/usr/bin/env bash
# Render build for dukaan-kavach-api: Python deps, plus the calling line (OpenLine gateway on Node 22).
set -euo pipefail
cd "$(dirname "$0")"

pip install -r requirements.txt -r requirements-calling.txt

# ---- Node >= 22.13 (the gateway uses the built-in node:sqlite)
need_node() {
  command -v node >/dev/null 2>&1 || return 0
  node -e 'const [a,b]=process.versions.node.split(".").map(Number);process.exit(a>22||(a===22&&b>=13)?1:0)'
}
NODE_DIR="$PWD/.node"
if [ -x "$NODE_DIR/bin/node" ]; then
  export PATH="$NODE_DIR/bin:$PATH"
elif need_node; then
  base="https://nodejs.org/dist/latest-v22.x"
  file=$(curl -fsSL "$base/SHASUMS256.txt" | awk '/linux-x64\.tar\.gz$/ {print $2}')
  echo "installing $file"
  rm -rf "$NODE_DIR" && mkdir -p "$NODE_DIR"
  curl -fsSL "$base/$file" | tar -xz -C "$NODE_DIR" --strip-components=1
  export PATH="$NODE_DIR/bin:$PATH"
else
  mkdir -p "$NODE_DIR/bin" && ln -sf "$(command -v node)" "$NODE_DIR/bin/node"
fi
echo "node $(node -v)"

# ---- OpenLine gateway, pinned
OPENLINE_REF=41d922a6430bd161214827ced0151a2ff90ad00e
if [ ! -f .openline/REF ] || [ "$(cat .openline/REF)" != "$OPENLINE_REF" ] || [ ! -f .openline/server/dist/index.js ]; then
  rm -rf .openline && mkdir -p .openline
  curl -fsSL "https://codeload.github.com/Manohar-k-Reddy/openline/tar.gz/$OPENLINE_REF" | tar -xz -C .openline --strip-components=1
  (cd .openline/server && npm ci --no-audit --no-fund && npm run build && npm prune --omit=dev)
  echo "$OPENLINE_REF" > .openline/REF
fi
echo "openline gateway built at $OPENLINE_REF"

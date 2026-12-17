#!/usr/bin/env bash
# Compila solamente. No publica dist ni reinicia servicios.
set -euo pipefail
cd "$(dirname "$0")/../frontend"
node -p '"Node " + process.version + " " + process.platform + "/" + process.arch'
npm --version
node -e '
  const [major, minor, patch] = process.versions.node.split(".").map(Number);
  if (!(major >= 26 || (major === 24 && minor >= 15) || (major === 22 && (minor > 22 || (minor === 22 && patch >= 2))))) {
    console.error("La versión instalada no cumple los requisitos de jsdom. Se recomienda Node 24.15+ LTS.");
    process.exit(1);
  }
'
npm ci --include=dev --include=optional
npm ls --include=dev vite esbuild
npm run build

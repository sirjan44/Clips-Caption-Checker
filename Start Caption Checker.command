#!/bin/bash
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
  echo "Clips Caption Checker is not set up on this Mac yet."
  echo "Follow \"Set up on a Mac\" in README.md, then open this file again."
  read -r -p "Press Return to close."
  exit 1
fi
.venv/bin/python app.py || read -r -p "Press Return to close."

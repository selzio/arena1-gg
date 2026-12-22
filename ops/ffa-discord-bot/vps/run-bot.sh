#!/bin/sh
set -eu
# Systemd supplies one read-only private token file. No logging or lexical
# evaluation of the token contents; do not enable shell tracing.
: "${CREDENTIALS_DIRECTORY:?systemd credential directory required}"
DISCORD_TOKEN=$(cat "$CREDENTIALS_DIRECTORY/discord.token")
test -n "$DISCORD_TOKEN"
export DISCORD_TOKEN
exec /opt/arena1-bot/venv/bin/python -B bot.py

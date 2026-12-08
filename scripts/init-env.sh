#!/bin/sh
# Make .env from .env.example with random passwords. Leaves an existing .env alone.
set -eu
cd "$(dirname "$0")/.."
[ -f .env ] && exit 0

umask 077   # only you can read the file
random() { od -An -N24 -tx1 /dev/urandom | tr -d ' \n'; }
while IFS= read -r line; do
    case "$line" in
        [A-Z]*=change-me*) echo "${line%%=*}=$(random)" ;;
        *) echo "$line" ;;
    esac
done < .env.example > .env
echo "Created .env with random passwords. The back office login is in it (BACKOFFICE_ADMIN_PASSWORD)."

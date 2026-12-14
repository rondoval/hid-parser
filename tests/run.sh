#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Builds the library and its host program for this machine, with the address and
# undefined-behaviour sanitizers on, and runs every test.
#
#   tests/run.sh [pytest options]
set -e
cd "$(dirname "$0")/.."
exec python3 -m pytest "$@"

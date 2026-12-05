#!/bin/sh
set -e
python3 -m pytest -q tests
python3 src/fetch.py 2
python3 src/analyze.py | tee results/run_output.txt

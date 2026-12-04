#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 -m pip install -q -r requirements.txt
python3 promptfoo/_generate_golden_cases.py
python3 run_evals.py
python3 -m pytest tests -q

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
py -3 -m pip install -q -r requirements.txt
py -3 promptfoo/_generate_golden_cases.py
py -3 run_evals.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
py -3 -m pytest tests -q
exit $LASTEXITCODE

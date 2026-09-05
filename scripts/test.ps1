$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
python tests/test_log_format.py -v
python tests/test_all.py -v

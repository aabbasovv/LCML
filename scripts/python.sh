#!/usr/bin/env bash
if [ -n "${LCML_PYTHON:-}" ]; then
    py="$LCML_PYTHON"
elif [ -x .venv/Scripts/python.exe ]; then
    py=.venv/Scripts/python.exe
else
    py=.venv/bin/python
fi
exec "$py" -X utf8 "$@"

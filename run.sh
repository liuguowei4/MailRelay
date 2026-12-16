#!/bin/sh
set -eu
cd "$(dirname "$0")"
venv_py=.venv/bin/python
stamp=.venv/mailrelay-requirements.txt

check_python() {
    "$1" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || {
        echo 'Python 3.11+ required. Check the existing .venv or set PYTHON to a Python executable.' >&2
        exit 1
    }
}

if [ ! -x "$venv_py" ]; then
    python_bin=${PYTHON:-python3}
    check_python "$python_bin"
    "$python_bin" -m venv .venv
fi
check_python "$venv_py"
if ! cmp -s requirements.txt "$stamp"; then
    "$venv_py" -m pip install --disable-pip-version-check -r requirements.txt
    cp requirements.txt "$stamp"
fi
exec "$venv_py" main.py

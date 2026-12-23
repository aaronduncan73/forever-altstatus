# Installs python.org's Python, which holds both kinds of Mac program, and puts it first on the path.
set -euo pipefail
package="$RUNNER_TEMP/python.pkg"
curl -fsSL -o "$package" https://www.python.org/ftp/python/3.12.10/python-3.12.10-macos11.pkg
echo "Downloaded after $SECONDS s"
pkgutil --check-signature "$package" | tee /dev/stderr | grep -q "Python Software Foundation (BMM5U3QVKW)"
sudo installer -pkg "$package" -target /
/Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12 -m venv "$RUNNER_TEMP/python"
echo "$RUNNER_TEMP/python/bin" >> "$GITHUB_PATH"
echo "Installed after $SECONDS s"

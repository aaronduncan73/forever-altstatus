# $1 = the patched 0.0.1 app. Open it from /Applications; it should turn itself into the newest release.
note() { echo "::notice title=$1::$(printf '%s' "$2" | tr '\n' '|' | cut -c1-3500)"; }
ditto "$1" "/Applications/Forever Alt Status.app"
A="/Applications/Forever Alt Status.app"
S="$HOME/Library/Application Support/Forever Alt Status"; mkdir -p "$S"
echo '{"auto_download":false,"portraits":false,"setup_shown":true,"check_updates_on_start":false,"auto_refresh":false}' > "$S/altstatus-settings.json"
python3 - <<'P'
import sys; sys.path.insert(0,'tools')
import smoke_package, pathlib
r=pathlib.Path('/tmp/trialsv'); r.mkdir(); smoke_package.sample(r)
P
note before "$(sw_vers) $(uname -m) $(defaults read "$A/Contents/Info.plist" CFBundleShortVersionString)"
open --env ALTSTATUS_SV=/tmp/trialsv/WTF/Account/MAIN/SavedVariables --env ALTSTATUS_SMOKE=/tmp/started.json "$A"
for i in $(seq 1 90); do test -e /tmp/started.json && break; sleep 2; done
sleep 5
note seconds "$SECONDS"
note old "$(cat /tmp/started.json.old)"
note new "$(cat /tmp/started.json 2>&1)"
note after "$(defaults read "$A/Contents/Info.plist" CFBundleShortVersionString); left: $(ls -A /Applications | grep -i forever)"
note xattr "$(xattr -l "$A" 2>&1); $(codesign --verify --deep --strict "$A" 2>&1 && echo signature ok)"
note tcc "$(log show --last 5m --style compact --predicate 'subsystem == "com.apple.TCC" AND eventMessage CONTAINS "AppBundles"' 2>/dev/null | tail -8)"
note errors "$(cat "$S/altstatus-error.log" 2>&1 | tail -30)"
screencapture -x /tmp/screen.png || true
test -e /tmp/started.json

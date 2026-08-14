#!/bin/bash
# Run once with: sudo bash scripts/setup-hostname.sh
# Makes http://topnews resolve to this app on port 8000.

set -e

# 1. Add hostname alias if not already present
if grep -q "topnews" /etc/hosts; then
    echo "✓ /etc/hosts already has topnews"
else
    echo "127.0.0.1 topnews" >> /etc/hosts
    echo "✓ Added topnews to /etc/hosts"
fi

# 2. Write pf anchor under com.apple/* (already referenced in macOS pf.conf)
ANCHOR_FILE="/etc/pf.anchors/topnews"
cat > "$ANCHOR_FILE" << 'EOF'
rdr pass on lo0 proto tcp from any to 127.0.0.1 port 80 -> 127.0.0.1 port 8000
EOF
echo "✓ Wrote pf anchor to $ANCHOR_FILE"

# 3. Write LaunchDaemon to reload the rule at every boot
DAEMON_PLIST="/Library/LaunchDaemons/com.newsprovider.portforward.plist"
cat > "$DAEMON_PLIST" << 'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.newsprovider.portforward</string>
    <key>ProgramArguments</key>
    <array>
        <string>/sbin/pfctl</string>
        <string>-a</string>
        <string>com.apple/topnews</string>
        <string>-f</string>
        <string>/etc/pf.anchors/topnews</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
</dict>
</plist>
EOF
echo "✓ Wrote LaunchDaemon to $DAEMON_PLIST"

# 4. Enable pf and load the rule now
pfctl -e 2>/dev/null || true
pfctl -a com.apple/topnews -f /etc/pf.anchors/topnews
echo "✓ pf rule loaded"

# 5. Load the LaunchDaemon for next boots
launchctl load "$DAEMON_PLIST" 2>/dev/null || true

echo ""
echo "Done. Try opening http://topnews in your browser."

#!/bin/zsh
# Build KitMail.app (the mail tool) and put `kitmail` on your PATH.
# macOS asks once to let "KitMail" control Mail. A rebuild changes the app's signature, so macOS
# may ask again afterward.
set -e
cd "$(dirname "$0")"
rm -rf KitMail.app
mkdir -p KitMail.app/Contents/MacOS
swiftc -swift-version 5 -O kitmail.swift -o KitMail.app/Contents/MacOS/kitmail
cat > KitMail.app/Contents/Info.plist <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleExecutable</key><string>kitmail</string>
  <key>CFBundleIdentifier</key><string>local.kit.kitmail</string>
  <key>CFBundleName</key><string>KitMail</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>LSUIElement</key><true/>
  <key>LSMinimumSystemVersion</key><string>14.0</string>
  <key>NSAppleEventsUsageDescription</key>
  <string>Kit reads your mail and opens drafts for you to review. It never sends anything.</string>
</dict>
</plist>
PLIST
codesign --force --sign - --identifier local.kit.kitmail KitMail.app
# The kitmail command is the wrapper beside this script (it checks the exclusion list first, then runs the
# app); it ships with Kit, so an install updates it without a rebuild.
chmod +x kitmail
mkdir -p "$HOME/.local/bin"
ln -sf "$PWD/kitmail" "$HOME/.local/bin/kitmail"
echo "Built KitMail.app; kitmail is on your PATH."

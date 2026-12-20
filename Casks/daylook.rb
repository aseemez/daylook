cask "daylook" do
  arch arm: "arm64"

  version "0.2.0"
  sha256 "eee9218304e156b70af386733421f5d64ea11749f978e6b71dcff2e8df4adb0b"

  url "https://github.com/aseemez/daylook/releases/download/v#{version}/Daylook-#{version}-#{arch}.dmg"
  name "Daylook"
  desc "Local-first macOS menu-bar journal for Mac, iPhone, and iPad activity"
  homepage "https://github.com/aseemez/daylook"

  depends_on arch: :arm64
  depends_on macos: ">= :monterey"

  app "Daylook.app"

  caveats <<~EOS
    Daylook is currently ad-hoc signed (not Apple-notarized).
    If macOS blocks first launch, install with --no-quarantine or run:
      xattr -dr com.apple.quarantine /Applications/Daylook.app

    Permissions:
      1. Screen Recording (required for Mac titles & Apple Vision OCR)
      2. Full Disk Access (optional, for iPhone & iPad Screen Time sync via Apple Biome)
  EOS

  zap trash: [
    "~/.daylook",
    "~/Library/Preferences/com.daylook.app.plist",
  ]
end

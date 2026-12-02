# Homebrew formula template.  After tagging a release, set `url` to the tag
# tarball and `sha256` to `shasum -a 256` of that file, then copy this file
# into a tap (for example github.com/nyimbi/homebrew-tap, Formula/libero.rb).
class Libero < Formula
  desc "Finite state machine code generator"
  homepage "https://github.com/nyimbi/libero"
  url "https://github.com/nyimbi/libero/archive/refs/tags/v2.32.tar.gz"
  sha256 "REPLACE_WITH_TARBALL_SHA256"
  license any_of: ["GPL-2.0-only", "MPL-2.0"]

  def install
    system "make", "-C", "src", "install", "PREFIX=#{prefix}"
  end

  test do
    (testpath/"t.l").write <<~EOS
      After-Init:
          (--) Ok -> Done
                + Terminate-The-Program
      Done:
          (--) Ok ->
                + Terminate-The-Program
    EOS
    system bin/"lr", "-lint", "t"
  end
end

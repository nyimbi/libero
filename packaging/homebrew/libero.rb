# Copy of the formula in github.com/nyimbi/homebrew-tap (Formula/libero.rb).
# For a new release: set `url` to the tag tarball and `sha256` to its checksum.
class Libero < Formula
  desc "Finite state machine code generator"
  homepage "https://github.com/nyimbi/libero"
  url "https://github.com/nyimbi/libero/archive/refs/tags/v2.33.0.tar.gz"
  sha256 "605f920b8169f69ac4f5e61e8ff2d1cde12c069a88773014d323f14e646b8d20"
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

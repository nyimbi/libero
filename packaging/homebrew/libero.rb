# Copy of the formula in github.com/nyimbi/homebrew-tap (Formula/libero.rb).
# For a new release: set `url` to the tag tarball and `sha256` to its checksum.
class Libero < Formula
  desc "Finite state machine code generator"
  homepage "https://github.com/nyimbi/libero"
  url "https://github.com/nyimbi/libero/archive/refs/tags/v3.0.0.tar.gz"
  sha256 "87d082cc2e44d83eaef1c13b605cf49f29b8d3386d4a5a2f663ccb67766601c4"
  license any_of: ["GPL-2.0-only", "MPL-2.0"]

  def install
    # lr finds lrmesg.txt and the lrschema.* files through PATH, so they stay
    # beside the real binary in libexec and a wrapper puts that on PATH.
    system "make", "-C", "src", "install", "PREFIX=#{libexec}", "MANDIR=#{man1}"
    (bin/"lr").write_env_script libexec/"bin/lr", PATH: "#{libexec}/bin:$PATH"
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

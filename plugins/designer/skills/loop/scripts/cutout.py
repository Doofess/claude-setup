"""Remove an image's background with rembg's birefnet-general model, and print the PNG's path.

Usage: python cutout.py <image> <out.png>
Exit 3 when rembg is not installed under Python 3.13. The model's first use downloads it (928 MB) to ~\\.rembg.
"""
import shutil
import subprocess
import sys

from render import missing

MODEL = "birefnet-general"  # its licence allows commercial use, unlike some of rembg's other models
REMBG = "from rembg.cli import main; main(prog_name='rembg')"


def main(argv):
    if len(argv) != 2:
        print(__doc__.strip(), file=sys.stderr)
        sys.exit(2)
    py = shutil.which("py")
    if not py or subprocess.run([py, "-3.13", "-c", "import rembg.cli"], capture_output=True).returncode:
        missing("rembg under Python 3.13", "where py -3.13 reaches it")
    r = subprocess.run([py, "-3.13", "-c", REMBG, "i", "-m", MODEL, argv[0], argv[1]], capture_output=True, text=True)
    if r.returncode:
        print("rembg failed on %s: %s" % (argv[0], (r.stderr or r.stdout).strip()), file=sys.stderr)
        sys.exit(1)
    print(argv[1])


if __name__ == "__main__":
    main(sys.argv[1:])

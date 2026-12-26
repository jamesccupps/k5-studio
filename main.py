"""Entry point for K5 Studio."""
import sys

if sys.platform != "win32":
    raise SystemExit("K5 Studio is Windows only.")

from k5studio.gui import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

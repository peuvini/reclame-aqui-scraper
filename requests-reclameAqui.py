from pathlib import Path
import sys


ROOT_DIR = Path(__file__).resolve().parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from reclameaqui_extraction.cli import get_parser, run


if __name__ == "__main__":
    arguments = get_parser().parse_args()
    run(arguments)

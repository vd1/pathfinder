"""python -m pathfinder: the command line, for a frozen copy run with PYTHONPATH and no installed script."""
import sys
from .cli import main

sys.exit(main())

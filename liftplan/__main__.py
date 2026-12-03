"""So that `python -m liftplan ...` works."""
import sys

from .cli import main

sys.exit(main())

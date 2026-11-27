import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

# The tests never read the site's house_rules.yaml, which the screen's switch writes: they start with no house
# rules and add the ones they need. Set before any test module calls load_rules().
import gate.gate  # noqa: E402

gate.gate.HOUSE_RULES = Path(tempfile.mkdtemp()) / "house_rules.yaml"

"""Try Ripple from the terminal: python -m throughline <repo> <graph.json> <file> <line>"""

import json
import sys
from pathlib import Path

from throughline.ripple import find_ripple


def main() -> None:
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    repo, graph, file, line = sys.argv[1:]
    result = find_ripple(Path(repo), json.loads(Path(graph).read_text()), file, int(line))
    print(f"Changing {', '.join(result['targets']) or 'nothing'} ({file}:{line}) could affect:")
    for effect in result["effects"]:
        site, test = effect["site"], " [test]" if effect["test"] else ""
        print(
            f"{effect['distance']:>2}  {site['file']}:{site['line']}{test}  {effect['reason']}  ({effect['confidence']})"
        )
    if not result["complete"]:
        print("There are more; only the first are shown.")


if __name__ == "__main__":
    main()

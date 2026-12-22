import os
# Sandbox entrypoint: hand PREDICTED.json to the grader.
import shutil
import sys
from pathlib import Path

def main() -> int:
    script_dir = Path(__file__).parent
    candidates = [
        script_dir / "PREDICTED.json",
        Path("/bot/PREDICTED.json"),
    ]
    src = None
    for c in candidates:
        if c.is_file():
            src = c
            break
    
    dst_dir = Path("/output")
    dst_dir.mkdir(parents=True, exist_ok=True)
    dst = dst_dir / "PREDICTED.json"
    
    if src is None:
        print("WARNING: PREDICTED.json not found in any expected location", file=sys.stderr)
        return 0
    
    shutil.copy2(src, dst)
    print(f"Copied {src} -> {dst}")
    return 0

if __name__ == "__main__":
    sys.exit(main())

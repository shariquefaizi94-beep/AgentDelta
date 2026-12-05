"""Derive opt-in Bedrock manifests from the synthetic examples."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser()
p.add_argument("--model-id", required=True, help="Converse and tool-use compatible model ID or profile")
p.add_argument("--out-dir", required=True, type=Path)
args = p.parse_args()
args.out_dir.mkdir(parents=True, exist_ok=False)
for name in ("baseline", "candidate"):
    manifest = json.loads((ROOT / "examples" / (name + ".json")).read_text())
    manifest["components"]["model"]["id"] = args.model_id
    (args.out_dir / (name + ".json")).write_text(json.dumps(manifest, indent=2) + "\n")

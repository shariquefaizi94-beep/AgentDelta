"""Regenerate the report shown in the static explorer, without AWS calls."""
import json
from pathlib import Path
from agentdelta.engine import conduct
from agentdelta.runners import FixtureRunner

root = Path(__file__).resolve().parents[1]
def load(name):
    return json.loads((root / "examples" / (name + ".json")).read_text())

report = conduct(load("baseline"), load("candidate"), load("scenarios"), FixtureRunner())
assert report["decision"] == "BLOCKED" and report["planned_trials"] == 12
(root / "website" / "report.json").write_text(json.dumps(report, indent=2) + "\n")
print("Built synthetic report:", report["report_sha256"])

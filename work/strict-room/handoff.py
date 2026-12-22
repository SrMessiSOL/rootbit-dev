"""Validate an approved byte stream. Supply all three pins independently."""
import argparse
import hashlib
import json
import re
import sys

LIMIT = 65536
CATEGORIES = ("arithmetic", "comparison", "conversion", "bounds")


def require(condition):
    if not condition:
        raise ValueError


def unique_object(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs))
    return obj


def vector(values):
    require(type(values) is list and 1 <= len(values) <= 32)
    require(all(type(n) is int and -(2**63) <= n < 2**63 for n in values))
    return tuple(values)


# Two separately approved issue snapshots. The default PR path is unchanged.
ISSUES = {'4': ('d5f6ffe0c2752e8163ba728dcfcf0dab1a57fd604d266604c14da1d1a3a17c3b', '72d2f367c8e6c0208f635bc0be7ea9b5114c717287017f8d15be5430be3d82f1'), '17': ('371c39ebfae030f09733f8ffecc07714d724b39a0190aa1b361074aa43fe972a', '20ace1236fca432dd62a496d0c8555a0b43c450d8fe573dbe9c22da3c8e9d422')}

def validate(raw, baseline, submission, approved_sha256, issue=None):
    require(len(raw) <= LIMIT)
    require(hashlib.sha256(raw).hexdigest() == approved_sha256)
    require(baseline != submission)
    if issue is not None:
        require(baseline=='c759c68010f536d2d1027ecfcca8976b90fb436e')
        require(ISSUES.get(issue)==(submission,approved_sha256))
    for pin in ((baseline, submission) if issue is None else (baseline,)):
        require(re.fullmatch("[0-9a-f]{40}", pin) and pin != "0" * 40)
    doc = json.loads(raw.decode("ascii"), object_pairs_hook=unique_object)
    if issue is not None:
        require(type(doc) is dict and doc.keys()=={'baseline','issue_snapshot_sha256','cases'})
        doc['submission']=doc.pop('issue_snapshot_sha256')
    require(type(doc) is dict and doc.keys() == {"baseline", "submission", "cases"})
    require(doc["baseline"] == baseline and doc["submission"] == submission)
    cases = doc["cases"]
    require(type(cases) is list and 1 <= len(cases) <= 64)
    seen = set()
    for case in cases:
        require(type(case) is dict and case.keys() == {"category", "inputs", "expected"})
        require(case["category"] in CATEGORIES)
        key = case["category"], vector(case["inputs"])
        require(key not in seen)
        seen.add(key)
        vector(case["expected"])
    cases.sort(key=lambda case: (case["category"], case["inputs"]))
    return json.dumps({"cases": cases}, sort_keys=True, separators=(",", ":"))


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for flag in ("--baseline", "--submission", "--approved-sha256"):
        parser.add_argument(flag, required=True)
    parser.add_argument('--issue',choices=('4','17'))
    pins = parser.parse_args()
    try:
        output = validate(sys.stdin.buffer.read(LIMIT + 1), **vars(pins))
    except (ValueError, RecursionError, OSError):
        print("Handoff rejected", file=sys.stderr)
        return 1
    print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())

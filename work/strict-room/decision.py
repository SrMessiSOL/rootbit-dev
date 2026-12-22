"""Evaluate approved nonnegative signed 32-bit immediate bounds cases."""
import json
import sys

def require(condition):
    if not condition:
        raise ValueError


def vector(values):
    require(type(values) is list and 1 <= len(values) <= 32)
    require(all(type(n) is int and 0 <= n < 2**63 for n in values))
    return tuple(values)


def unique_object(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs))
    return obj


LIMIT = 65536


def decide(value):
    require(value >= 0)
    return int(value < 2**31)


def main():
    try:
        raw = sys.stdin.buffer.read(LIMIT + 1)
        require(len(raw) <= LIMIT)
        doc = json.loads(raw.decode("ascii"), object_pairs_hook=unique_object)
        require(type(doc) is dict and doc.keys() == {"cases"})
        cases = doc["cases"]
        require(type(cases) is list and 1 <= len(cases) <= 64)
        results = []
        for case in cases:
            require(type(case) is dict and case.keys() == {"category", "inputs", "expected"})
            require(case["category"] == "bounds")
            computed = tuple(decide(n) for n in vector(case["inputs"]))
            require(computed == vector(case["expected"]))
            results.append(computed)
    except (ValueError, RecursionError, OSError):
        sys.exit("Invalid bounds case or result mismatch")
    print(json.dumps(results, separators=(",", ":")))


if __name__ == "__main__":
    main()

"""Sharp count bounds for an as-of snapshot in a closed partition."""
from datetime import datetime, timezone
from dataclasses import dataclass
import json
from pathlib import Path


def instant(s):
    d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if d.tzinfo is None:
        raise ValueError("Use timestamps with an explicit offset")
    return d.astimezone(timezone.utc)


def natural(n):
    if type(n) is not int or n < 0:
        raise ValueError("Expected a nonnegative integer")
    return n


@dataclass(frozen=True)
class Tree:
    children: dict
    caps: dict
    root: str

    @classmethod
    def parse(cls, spec):
        children, caps, seen = {}, {}, set()

        def visit(name, node):
            if not isinstance(name, str) or not name or name in seen:
                raise ValueError("Nodes must have distinct, nonempty names")
            seen.add(name)
            if isinstance(node, dict):
                if not node:
                    raise ValueError("Empty branch")
                children[name] = sorted(node)
                for child in children[name]:
                    visit(child, node[child])
            else:
                caps[name] = natural(node)

        if len(spec) != 1:
            raise ValueError("Expected a single root")
        root, = spec
        visit(root, spec[root])
        return cls(children, caps, root)


def screen(tree, events, target, as_of, measure):
    """Latest *visible* revision first. A scope correction can remove evidence."""
    target, as_of = instant(target), instant(as_of)
    if target > as_of:
        raise ValueError("Not a retrospective snapshot")
    pending, seen, trace = {}, set(), {}
    for row in events:
        stream, version = row["source"], natural(row["rev"])
        if not isinstance(stream, str) or not stream or (stream, version) in seen:
            raise ValueError("Invalid source or duplicate revision")
        seen.add((stream, version))
        if instant(row["published"]) > as_of:
            continue
        tag = f"{stream}:{version}"
        trace[tag] = "revision:superseded"
        if stream not in pending or pending[stream][0]["rev"] < version:
            pending[stream] = row, tag

    constraints = {}
    for row, tag in pending.values():
        if row["kind"] == "withdrawn":
            trace[tag] = "revision:withdrawn"
        elif instant(row["observed"]) != target or instant(row["published"]) < target:
            trace[tag] = "clock:not-target-observation"
        elif row["kind"] != measure:
            trace[tag] = "scope:wrong-measure"
        else:
            name = row["node"]
            if name not in tree.caps and name not in tree.children:
                raise ValueError("Node outside declared universe")
            lo, hi = map(natural, row["bounds"])
            if lo > hi:
                raise ValueError("Reversed interval")
            trace[tag] = "overlap:included"
            constraints.setdefault(name, []).append((lo, hi))
    return constraints, dict(sorted(trace.items()))


def solve(tree, constraints, threshold):
    """Bottom-up interval intersection, then top-down attainable witnesses."""
    k = natural(threshold)
    bounds = {}
    if constraints.keys() - tree.caps.keys() - tree.children.keys():
        raise ValueError("Unknown node")

    def visit(node):
        if node in tree.caps:
            lo, hi = 0, tree.caps[node]
        else:
            parts = [visit(c) for c in tree.children[node]]
            lo, hi = sum(a for a, _ in parts), sum(b for _, b in parts)
        for a, b in constraints.get(node, []):
            if natural(a) > natural(b):
                raise ValueError("Reversed interval")
            lo, hi = max(lo, a), min(hi, b)
        bounds[node] = lo, hi
        return lo, hi

    low, high = visit(tree.root)
    # Dict insertion order is postorder: report the first local contradiction.
    for node, (a, b) in bounds.items():
        if a > b:
            return {"verdict": "CONFLICT", "node": node, "floor": a, "ceiling": b}

    def witness(total):
        allocation = {}

        def give(node, count):
            if node in tree.caps:
                allocation[node] = count
                return
            children = tree.children[node]
            spare = count - sum(bounds[c][0] for c in children)
            for c in children:
                a, b = bounds[c]
                extra = min(b - a, spare)
                give(c, a + extra)
                spare -= extra
            if spare:
                raise RuntimeError("Infeasible witness")
        give(tree.root, total)
        return allocation

    decision = "YES" if low >= k else "NO" if high < k else "OPEN"
    return {"verdict": decision, "range": [low, high],
            "minimum": witness(low), "maximum": witness(high)}


def replay(case, at):
    tree = Tree.parse(case["partition"])
    claims, trace = screen(tree, case["reports"], case["snapshot"], at, case["measure"])
    return {"as_of": at, **solve(tree, claims, case["threshold"]), "trace": trace}


def timeline():
    case = json.loads(Path(__file__).with_name("case.json").read_text())
    return [replay(case, t) for t in case["replays"]]


if __name__ == "__main__":
    for row in timeline():
        print(row["as_of"], row["verdict"].ljust(8), row.get("range", row.get("node")),
              row.get("minimum", ""), row.get("maximum", ""))

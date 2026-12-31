"""Build and replay the five policy lookups. Requires the pinned npm packages."""
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

from cutline import timeline

HERE = Path(__file__).resolve().parent
DEPS = Path(os.environ.get("KNOLO_DEPS", HERE / "node_modules")).resolve()
PROOF = HERE / "proof"
IMAGE = PROOF / "skills.v5"
QUERIES = {
    "clock": "observation publication",
    "revision": "corrected versions",
    "scope": "shipments active deployments",
    "overlap": "nested totals",
    "decision": "threshold verdict"
}


def check(flag, detail):
    if not flag:
        raise ValueError(detail)


def read(path):
    return json.loads(path.read_text())


def dump(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def command(pkg, *args):
    return ["node", DEPS / "@knolo" / pkg / "bin" /
            ("knolo.mjs" if pkg == "cli" else f"knolo-{pkg}.mjs"), *args]


def run(pkg, *args):
    p = sp.run(command(pkg, *args), text=True, capture_output=True, timeout=30)
    if p.returncode:
        raise RuntimeError(p.stderr or p.stdout)
    return p.stdout


def search(config, pin):
    proc = sp.Popen(command("mcp", "--config", config), text=True,
                    stdin=sp.PIPE, stdout=sp.PIPE)

    def rpc(index, method, **kw):
        msg = dict(jsonrpc="2.0", method=method, params=kw)
        if index:
            msg["id"] = index
        print(json.dumps(msg), file=proc.stdin, flush=True)
        if index:
            reply = json.loads(proc.stdout.readline())
            check(reply.get("id") == index and "result" in reply, reply)
            check(not reply["result"].get("isError"), reply)
            return reply["result"]

    found = {}
    try:
        rpc(1, "initialize", protocolVersion="2025-06-18", capabilities={},
            clientInfo=dict(name="cutline", version="1.0.0"))
        rpc(0, "notifications/initialized")
        for i, (k, q) in enumerate(QUERIES.items(), 2):
            r = rpc(i, "tools/call", name="knolo_search",
                    arguments=dict(imageIds=["skills"], query=q))["structuredContent"]
            hit, = r["hits"]
            source = f"skills/{k}/SKILL.md"
            check(hit["match"] == "all" and hit["stateRoot"] == pin["stateRoot"], k)
            excerpt = hit["excerpt"]
            body = (HERE / source).read_text(encoding="utf-8").strip()
            check(excerpt.startswith("source: " + source + "\n"), (k, excerpt))
            check(excerpt.split("\n\n", 1)[1].strip() == body, (k, excerpt))
            found[k] = hit
    finally:
        proc.stdin.close()
        try:
            proc.wait(timeout=8)
        except sp.TimeoutExpired:
            proc.kill()
            proc.wait()
    check(proc.returncode == 0, "MCP stopped unexpectedly")
    return found


def verify(file, hits, key, pin):
    verified = json.loads(run("cli", "receipt", "verify", file, "--pack", IMAGE))
    citation = json.loads(run("cli", "receipt", "cite", file, "--pack", IMAGE))
    check(verified["ok"] and verified["decision"] == "allow"
          and verified["integrity"] == "record-and-replay", key)
    check(verified["stateRoot"] == pin["stateRoot"] and
          verified["byteSha256"] == pin["sha256"], key)
    check(citation["bundleSha256"] == "sha256-" +
          hashlib.sha256(file.read_bytes()).hexdigest(), key)
    row = read(file)["receipt"]
    check(row["query"] == QUERIES[key] and row["hitCount"] == 1, key)
    check(row["returned"][0]["objectId"] == hits[key]["objectId"], key)
    return {"verify": verified, "cite": citation}


def main(create=False):
    pin = read(PROOF / "pin.json")
    check(hashlib.sha256(IMAGE.read_bytes()).hexdigest() == pin["sha256"], "pin")
    with TemporaryDirectory() as tmp:
        home = Path(tmp).resolve()
        os.environ["HOME"] = str(home)
        config = home / "mount.json"
        mount = dict(pin, path=str(IMAGE), policyPath=str(PROOF / "policy.json"),
                     id="skills", agents=["reader"], principal="box:reader")
        dump(config, dict(agentId="reader", auditDir=str(home / "audit"), mounts=[mount]))
        hits = search(config, pin)
        checks = {}
        citations = {}
        for k, hit in hits.items():
            # A new mount produces fresh IDs. Verify both old and new receipts.
            fname = f"{k}.receipt.json"
            fresh = home / fname
            saved = PROOF / fname
            run("cli", "receipt", "export", hit["receiptId"], "--config",
                config, "--out", fresh, "--redact")
            verify(fresh, hits, k, pin)
            if create:
                with saved.open("xb") as out:
                    out.write(fresh.read_bytes())
            checks[k] = verify(saved, hits, k, pin)
            citations[k] = dict(rule=f"skills/{k}/SKILL.md", receipt=f"proof/{fname}",
                                objectId=hit["objectId"], **checks[k]["cite"])
            print(k, checks[k]["verify"]["receiptId"], "allow, replayed")
        # Rebuild from only the five original files, never a personal home.
        managed = home / "empty"
        managed.mkdir()
        build = home / "build.json"
        run("box", "init", "--config", build, "--skills", HERE / "skills",
            "--managed-skills", managed, "--agent", "reader")
        spec = read(build)
        for name in ("files", "memory", "transcripts"):
            check(not spec["scopes"][name]["roots"], name)
        run("box", "build", "--config", build)
        rebuilt = Path(spec["output"]) / "skills.v5"
        check(rebuilt.read_bytes() == IMAGE.read_bytes(), "image rebuild differs")
        print("Rebuilt V5 image matches the distributed bytes.")
        record = {"rules": citations, "snapshots": timeline()}
        for name, value in [("outputs", checks), ("replay", record)]:
            path = PROOF / (name + ".json")
            if create:
                with path.open("x") as out:
                    out.write(json.dumps(value, indent=2) + "\n")
            check(read(path) == value, name)
        print("Saved verify/cite outputs, rule bindings and decision replay match.")


if __name__ == "__main__":
    main(sys.argv[1:] == ["--create"])

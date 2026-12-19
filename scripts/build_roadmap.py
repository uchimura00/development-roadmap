"""Build the public diagram from the versioned, project-independent process."""
from collections import defaultdict
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROCESS = ROOT / "process"
PUBLIC = ROOT / "public" / "generic.json"
STATES = {"draft": "草案", "confirmed": "確定", "verified": "検証済み"}
SCOPES = {"project": "案件全体", "affected-requirements": "関係する要求", "release": "リリース"}
TIMING = {"start": "着手時", "finalize": "確定時"}
OUTCOMES = {"supports": "要求を裏付ける結果", "approved": "承認済み"}
VERSIONS = {"same-build": "同一ビルド", "reviewed-revision": "確認した版"}


def load(name):
    return json.loads((PROCESS / (name + ".json")).read_text(encoding="utf-8"))


def condition(edge):
    parts = [STATES[edge["requiredState"]], SCOPES[edge["scope"]]]
    for key, labels in [("requiredOutcome", OUTCOMES), ("versionPolicy", VERSIONS)]:
        if key in edge:
            parts.append(labels[edge[key]])
    if edge["applicability"] == "conditional":
        parts.append("条件付き・" + edge["when"])
    return "／".join(parts)


def describe(edge):
    return f'【{TIMING[edge["timing"]]}】{condition(edge)}\n{edge["reason"]}'


def relation(edges, reciprocal):
    if reciprocal:
        return "mutual"
    if any(e["applicability"] == "conditional" for e in edges):
        return "conditional"
    times = {e["timing"] for e in edges}
    if len(times) == 2:
        return "base"
    return "start" if "start" in times else "decision"


def connect(nodes, dependencies):
    links = defaultdict(list)
    for edge in dependencies:
        links[edge["from"], edge["to"]].append(edge)
    for (source, target), edges in links.items():
        node = nodes[target]
        node["refs"][source] = "\n".join(map(describe, edges))
        node["kinds"][source] = relation(edges, (target, source) in links)
        if any(e["timing"] == "finalize" and e["applicability"] == "required" for e in edges):
            node["requiredRefs"].append(source)


def overview(nodes, rows):
    """Prefer short links. Clicking a node always shows every direct connection."""
    rank = {key: i for i, row in enumerate(row for phase in rows for row in phase) for key in row}
    result = []
    for key, node in nodes.items():
        candidates = [s for s in node["refs"] if rank[s] <= rank[key]]
        if candidates:
            source = max(candidates, key=lambda s: (rank[s], s in node["requiredRefs"]))
            result.append([source, key])
    linked = {s for s, _ in result}
    for key, node in nodes.items():
        if key in linked or node["gate"] or node["cross"]:
            continue
        choices = [n for n in nodes if key in nodes[n]["refs"] and rank[n] > rank[key]]
        if choices:
            result.append([key, min(choices, key=rank.get)])
    return result


def build():
    phases = load("phases")
    tasks = load("tasks")
    gates = {g["id"]: g for g in load("gates")}
    groups = [{"id": doc["id"], "name": doc["name"], "rows": []} for doc in load("deliverables")]
    docs = {g["id"]: g for g in groups}
    nodes, rows = {}, []
    for index, phase in enumerate([*phases, {"id": None}]):
        members = [t for t in tasks if t["phase"] == phase["id"]]
        ids = [t["id"] for t in members]
        band = [ids[i:i + 3] for i in range(0, len(ids), 3)]
        if phase.get("gate"):
            members.append(gates[phase["gate"]])
            band.append([phase["gate"]])
        rows.append(band)
        for item in members:
            key = item["id"]
            deliverables = item.get("deliverables", [])
            for doc in deliverables:
                docs[doc]["rows"].append([key])
            nodes[key] = {
                "id": key, "name": item["name"], "p": index,
                "gate": key in gates, "cross": phase["id"] is None,
                "out": item.get("purpose", phase.get("purpose", "")),
                "criteria": item["completionCriteria"], "deliverables": deliverables,
                "when": item.get("when"), "approval": item.get("approvalRequired", False),
                "refs": {}, "kinds": {}, "requiredRefs": [],
            }
    connect(nodes, load("dependencies"))
    return {
        "version": (PROCESS / "VERSION").read_text().strip(),
        "phases": [p["name"] for p in phases] + ["工程横断"], "groups": groups,
        "rows": rows, "nodes": list(nodes.values()), "arrows": overview(nodes, rows),
    }


if __name__ == "__main__":
    PUBLIC.write_text(json.dumps(build(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

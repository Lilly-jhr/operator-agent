"""Owner, products, agents and message blocks as schema-checked records. An entry that fails its schema never becomes active."""
import copy
import json
from pathlib import Path

import jsonschema
import yaml

ROOT = Path(__file__).resolve().parents[2] / "registry"
RANK = {"act": 0, "tell": 1, "approve_template": 2, "approve": 3, "never": 4}
# The floor. A registry entry may be stricter than this and is refused if it is looser.
FLOOR = {"price": "approve", "pilot_terms": "approve", "pilot_order": "approve", "first_contact": "approve_template",
         "free_text": "tell", "contact_opted_out": "never"}


class RegistryError(ValueError):
    pass


def check(kind, doc):
    schema = yaml.safe_load((ROOT / "schemas" / f"{kind}.schema.yaml").read_text())
    errors = [e.message for e in jsonschema.Draft202012Validator(schema).iter_errors(doc)]
    if kind == "owner":
        for action, least in FLOOR.items():
            if RANK.get(doc.get("tiers", {}).get(action, "never"), 4) < RANK[least]:
                errors.append(f"tier for {action} is looser than the floor '{least}'")
    if errors:
        raise RegistryError(f"{kind} {doc.get('id')}: " + "; ".join(errors[:3]))


def inherit(base, entry):
    out = copy.deepcopy(base)
    for k, v in entry.items():
        if k in base.get("locked", []) and v != base[k]:
            raise RegistryError(f"agent {entry['id']}: '{k}' is locked by the base agent")
        out[k] = v if k != "instructions" else base["instructions"] + v
    return out


class Registry:
    def __init__(self, db):
        self.db = db

    def load(self, root=ROOT):
        """Files are the reviewed starting point. Versions made while running are kept in the database."""
        read = lambda p: yaml.safe_load(Path(p).read_text())
        base = read(root / "agents/base.yaml")
        docs = [("owner", read(root / "owner.yaml")), ("blocks", read(root / "blocks.yaml"))]
        docs += [("product", read(p)) for p in sorted((root / "products").glob("*.yaml"))]
        docs += [("agent", inherit(base, read(p))) for p in sorted((root / "agents").glob("*.yaml")) if p.stem != "base"]
        for kind, doc in docs:
            check(kind, doc)
        with self.db.tx():
            for kind, doc in docs:
                if not self.db.one("SELECT 1 FROM registry WHERE kind=? AND id=?", kind, doc["id"]):
                    self._save(kind, doc)

    def _save(self, kind, doc):
        self.db.q("UPDATE registry SET active=0 WHERE kind=? AND id=?", kind, doc["id"])
        self.db.q("INSERT INTO registry VALUES(?,?,?,?,1)", kind, doc["id"], doc["version"], json.dumps(doc))

    def get(self, kind, id):
        r = self.db.one("SELECT doc FROM registry WHERE kind=? AND id=? AND active=1", kind, id)
        if not r:
            raise RegistryError(f"no active {kind} '{id}'")
        return json.loads(r[0])

    def all(self, kind):
        return [json.loads(r[0]) for r in self.db.all("SELECT doc FROM registry WHERE kind=? AND active=1 ORDER BY id", kind)]

    @property
    def owner(self):
        return self.all("owner")[0]

    def update(self, kind, id, patch, by, why, at=0):
        """A change is a new version of the entry, checked before it is used. Only the owner may make one."""
        if by != self.owner["id"]:
            raise RegistryError(f"{by} may not change the registry")
        doc = {**self.get(kind, id), **patch}
        doc["version"] += 1
        doc["lineage"] = doc.get("lineage", []) + [{"version": doc["version"], "by": by, "at": at, "why": why}]
        check(kind, doc)
        with self.db.tx():
            self._save(kind, doc)
        return doc

    def versions(self):
        return {f"{r['kind']}:{r['id']}": r["version"] for r in self.db.all("SELECT kind,id,version FROM registry WHERE active=1")}

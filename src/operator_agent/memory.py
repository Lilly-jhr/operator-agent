"""Memory in three scopes: prospect, work, business. Every entry has a source, a time and a trust label.

A later entry replaces an earlier one and links to it. Prospects' own words never enter the business scope.
"""
from .security import address_hash

SCOPES = {"prospect", "work", "business"}


class Memory:
    def __init__(self, db):
        self.db = db

    def remember(self, scope, subject, key, value, source, trust, at):
        if scope not in SCOPES:
            raise ValueError(scope)
        if scope == "business" and trust != "owner":
            raise PermissionError("only the owner writes business memory")
        with self.db.tx():
            old = self.db.one("SELECT id,value,source FROM memory WHERE scope=? AND subject=? AND key=? AND replaced_by IS NULL AND forgotten IS NULL", scope, subject, key)
            if old and (old["value"], old["source"]) == (str(value), source):
                return old["id"]
            new = self.db.q("INSERT INTO memory(scope,subject,key,value,source,trust,at) VALUES(?,?,?,?,?,?,?)", scope, subject, key, str(value), source, trust, at).lastrowid
            if old:
                self.db.q("UPDATE memory SET replaced_by=? WHERE id=?", new, old["id"])
        return new

    def recall(self, scope, subject):
        return self.db.all("SELECT key,value,source,trust,at FROM memory WHERE scope=? AND subject=? AND replaced_by IS NULL AND forgotten IS NULL ORDER BY id", scope, subject)

    def suppress(self, person, reason, source, at):
        p = self.db.one("SELECT address FROM people WHERE id=?", person)
        if not p or not p["address"]:
            return              # erased already; the fingerprint is on file
        self.db.q("INSERT OR IGNORE INTO suppression VALUES(?,?,?,?)", address_hash(p["address"]), reason, source, at)

    def suppressed(self, person):
        p = self.db.one("SELECT address FROM people WHERE id=?", person)
        return p is None or not p["address"] or self.db.one("SELECT 1 FROM suppression WHERE address_hash=?", address_hash(p["address"])) is not None

    def forget(self, person, at):
        """Erase what we hold about a person. Only a one-way fingerprint of the address stays, so we never write again by mistake."""
        with self.db.tx():
            self.suppress(person, "asked to be forgotten", "forget", at)
            self.db.q("UPDATE memory SET value='[forgotten]', forgotten=? WHERE scope='prospect' AND subject=?", at, person)
            self.db.q("UPDATE inbound SET text='[forgotten]', reading=NULL WHERE person=?", person)
            self.db.q("UPDATE outbox SET text='[forgotten]' WHERE person=?", person)
            self.db.q("UPDATE outbox SET status='refused', reason='forgotten' WHERE person=? AND status IN ('held','ready')", person)
            self.db.q("UPDATE drafts SET draft=json_remove(draft,'$.free_line') WHERE thread IN (SELECT thread FROM outbox WHERE person=?)", person)
            self.db.q("UPDATE approvals SET subject='[forgotten]' WHERE id IN (SELECT approval FROM outbox WHERE person=?)", person)
            self.db.q("UPDATE promises SET status='void', text='[forgotten]' WHERE person=?", person)
            self.db.q("UPDATE people SET first='[forgotten]', role='', address='' WHERE id=?", person)

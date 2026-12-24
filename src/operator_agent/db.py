"""One SQLite file holds every business fact. LangGraph's checkpoints live in a second file and hold only ids."""
import json
import sqlite3
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS control(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS registry(kind TEXT, id TEXT, version INT, doc TEXT, active INT, PRIMARY KEY(kind,id,version));
CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, kind TEXT, due INT, payload TEXT, status TEXT DEFAULT 'new', tries INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS teams(id TEXT PRIMARY KEY, name TEXT, size INT, stack TEXT, page TEXT, stage TEXT DEFAULT 'new',
  reason TEXT, product TEXT, signal TEXT, score INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS people(id TEXT PRIMARY KEY, team TEXT, first TEXT, role TEXT, address TEXT, step INT DEFAULT 0, last_out INT, replied INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS suppression(address_hash TEXT PRIMARY KEY, reason TEXT, source TEXT, at INT);
CREATE TABLE IF NOT EXISTS inbound(id TEXT PRIMARY KEY, person TEXT, at INT, text TEXT, reading TEXT, saved INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS memory(id INTEGER PRIMARY KEY, scope TEXT, subject TEXT, key TEXT, value TEXT, source TEXT, trust TEXT,
  at INT, replaced_by INT, forgotten INT);
CREATE TABLE IF NOT EXISTS promises(id INTEGER PRIMARY KEY, person TEXT, text TEXT, due INT, status TEXT DEFAULT 'open', source TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS drafts(thread TEXT PRIMARY KEY, draft TEXT);
CREATE TABLE IF NOT EXISTS approvals(id TEXT PRIMARY KEY, kind TEXT, digest TEXT, subject TEXT, status TEXT DEFAULT 'waiting', asked INT,
  decided INT, by TEXT, decision_id TEXT, why TEXT);
CREATE TABLE IF NOT EXISTS outbox(key TEXT PRIMARY KEY, thread TEXT, person TEXT, action TEXT, text TEXT, digest TEXT, meta TEXT, status TEXT,
  approval TEXT, made INT, sent INT, tries INT DEFAULT 0, reason TEXT);
CREATE TABLE IF NOT EXISTS quotes(id INTEGER PRIMARY KEY, person TEXT, product TEXT, version INT, price INT, units INT, at INT, key TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, person TEXT, team TEXT, product TEXT, price INT, units INT, status TEXT, state TEXT, approval TEXT, at INT, since INT);
CREATE TABLE IF NOT EXISTS calls(person TEXT PRIMARY KEY, slot TEXT, at INT);
CREATE TABLE IF NOT EXISTS forecasts(week INT PRIMARY KEY, contacts INT, replies INT, wins INT, actual TEXT, change TEXT);
CREATE TABLE IF NOT EXISTS lessons(find TEXT PRIMARY KEY, put TEXT, source TEXT, at INT);
CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY, at INT, what TEXT, ref TEXT, UNIQUE(what, ref));
CREATE TABLE IF NOT EXISTS usage(day INT, agent TEXT, calls INT, tokens_in INT, tokens_out INT, cost REAL, PRIMARY KEY(day,agent));
"""


class DB:
    def __init__(self, path):
        self.c = sqlite3.connect(path, isolation_level=None)
        self.c.row_factory = sqlite3.Row
        self.c.executescript("PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL; PRAGMA secure_delete=ON;" + SCHEMA)
        self.depth = 0

    def q(self, sql, *a):
        return self.c.execute(sql, a)

    def one(self, sql, *a):
        return self.c.execute(sql, a).fetchone()

    def all(self, sql, *a):
        return self.c.execute(sql, a).fetchall()

    @contextmanager
    def tx(self):
        """Nested blocks join the outer transaction, so a set of changes lands whole or not at all."""
        if self.depth == 0:
            self.c.execute("BEGIN IMMEDIATE")
        self.depth += 1
        try:
            yield self
        except BaseException:
            self.depth -= 1
            if self.depth == 0:
                self.c.execute("ROLLBACK")
            raise
        self.depth -= 1
        if self.depth == 0:
            self.c.execute("COMMIT")

    def event(self, id, kind, due, **payload):
        """Queue work. The id is the identity of the work, so a repeated event changes nothing."""
        return self.q("INSERT OR IGNORE INTO events(id,kind,due,payload) VALUES(?,?,?,?)", id, kind, due, json.dumps(payload)).rowcount == 1

    def get(self, key, default=None):
        r = self.one("SELECT value FROM control WHERE key=?", key)
        return json.loads(r[0]) if r else default

    def put(self, key, value):
        self.q("INSERT INTO control VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", key, json.dumps(value))

    def alert(self, at, what, ref=""):
        self.q("INSERT OR IGNORE INTO alerts(at,what,ref) VALUES(?,?,?)", at, what, ref)

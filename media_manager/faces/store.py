"""What's been found, kept between runs (no Qt): an SQLite file in Media Manager's cache folder. Each photo's
faces and keywords; the user's answers; the faces they showed ("Show me", 0.7.102). And the suggestions made
from them."""

from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path

VERY_LIKELY, LIKELY, POSSIBLE = 0.55, 0.45, 0.38  # SFace cosine similarity (0.363 = "same person" by its makers)
SAMPLES = 3  # a face is compared with a person's closest faces (the mean of the best 3)


@dataclass
class Suggestion:
    path: str
    face: int
    box: tuple[float, float, float, float]
    similarity: float

    @property
    def sureness(self) -> str:
        return "very likely" if self.similarity >= VERY_LIKELY else "likely" if self.similarity >= LIKELY \
            else "possible"


class Store:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.lock = threading.Lock()
        with self.lock, self.db:
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS photos (path TEXT PRIMARY KEY, mtime REAL, size INTEGER,
                    keywords TEXT, faces INTEGER);
                CREATE TABLE IF NOT EXISTS faces (path TEXT, idx INTEGER, x REAL, y REAL, w REAL, h REAL,
                    score REAL, emb BLOB, PRIMARY KEY (path, idx));
                CREATE TABLE IF NOT EXISTS answers (person TEXT, path TEXT, idx INTEGER, yes INTEGER,
                    PRIMARY KEY (person, path, idx));
                CREATE TABLE IF NOT EXISTS shown (person TEXT, path TEXT, x REAL, y REAL, w REAL, h REAL,
                    emb BLOB);
            """)

    # -- photos --
    def known(self) -> dict[str, tuple[float, int]]:
        with self.lock:
            return {p: (m, s) for p, m, s in self.db.execute("SELECT path, mtime, size FROM photos")}

    def put(self, path: str, mtime: float, size: int, keywords: list[str], faces: list) -> None:  # type: ignore[type-arg]
        with self.lock, self.db:
            self.db.execute("DELETE FROM faces WHERE path = ?", (path,))
            self.db.execute("INSERT OR REPLACE INTO photos VALUES (?, ?, ?, ?, ?)",
                            (path, mtime, size, json.dumps(keywords), len(faces)))
            self.db.executemany("INSERT INTO faces VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                                [(path, i, *f.box, f.score, f.embedding) for i, f in enumerate(faces)])

    def set_keywords(self, path: str, keywords: list[str]) -> None:
        with self.lock, self.db:
            self.db.execute("UPDATE photos SET keywords = ? WHERE path = ?", (json.dumps(keywords), path))

    def add_keyword(self, path: str, keyword: str) -> None:
        """Tagged from the People window: known now (before the photo is looked at again)."""
        with self.lock, self.db:
            row = self.db.execute("SELECT keywords FROM photos WHERE path = ?", (path,)).fetchone()
            if row:
                kws = json.loads(row[0] or "[]")
                if keyword.lower() not in {k.lower() for k in kws}:
                    self.db.execute("UPDATE photos SET keywords = ? WHERE path = ?",
                                    (json.dumps(kws + [keyword]), path))

    def forget(self, paths: list[str]) -> None:
        with self.lock, self.db:
            for p in paths:
                self.db.execute("DELETE FROM photos WHERE path = ?", (p,))
                self.db.execute("DELETE FROM faces WHERE path = ?", (p,))

    def answer(self, person: str, path: str, idx: int, yes: bool) -> None:
        with self.lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO answers VALUES (?, ?, ?, ?)",
                            (person.lower(), path, idx, int(yes)))

    def show(self, person: str, path: str, box: tuple[float, float, float, float], embedding: bytes) -> None:
        """The user pointed at this face: it's them ("Show me"). Kept with its fingerprint, so a rescan of the
        photo (its faces numbered again) can't lose it."""
        with self.lock, self.db:
            self.db.execute("DELETE FROM shown WHERE person = ? AND path = ?", (person.lower(), path))
            self.db.execute("INSERT INTO shown VALUES (?, ?, ?, ?, ?, ?, ?)", (person.lower(), path, *box, embedding))

    def rename(self, old: str, new: str) -> None:
        """A person's keyword renamed (0.7.108): their answers and shown faces follow (merged if new had some)."""
        if old.lower() == new.lower():
            return
        with self.lock, self.db:
            self.db.execute("UPDATE OR IGNORE answers SET person = ? WHERE person = ?", (new.lower(), old.lower()))
            self.db.execute("DELETE FROM answers WHERE person = ?", (old.lower(),))
            self.db.execute("UPDATE shown SET person = ? WHERE person = ?", (new.lower(), old.lower()))

    def forget_shown(self, person: str) -> None:
        """"Choose their face again…" (0.7.105): the faces the user showed for them are forgotten (answers kept)."""
        with self.lock, self.db:
            self.db.execute("DELETE FROM shown WHERE person = ?", (person.lower(),))

    def photos_with(self, person: str, limit: int = 60) -> list[str]:
        """Photos already tagged with the person, those with several faces first (the ones to point them out in)."""
        key = person.lower()
        with self.lock:
            rows = list(self.db.execute("SELECT path, keywords, faces FROM photos"))
        found = [(p, n) for p, kws, n in rows if key in {k.lower() for k in json.loads(kws or "[]")}]
        found.sort(key=lambda r: (r[1] < 2, r[0].casefold()))
        return [p for p, _ in found[:limit]]

    def all_keywords(self) -> list[str]:
        seen: dict[str, str] = {}
        with self.lock:
            for (kws,) in self.db.execute("SELECT keywords FROM photos"):
                for k in json.loads(kws or "[]"):
                    seen.setdefault(k.lower(), k)
        return sorted(seen.values(), key=str.casefold)

    # -- learning and suggesting --
    def suggestions(self, people: list[str]) -> tuple[dict[str, list[Suggestion]], dict[str, int]]:
        """For each person: the faces (best first) in photos without their keyword that look most like them
        (each face is offered for one person only: the one it's most like), and how many faces they were
        learned from (photos with their keyword and only one face, faces they said yes to, faces they showed)."""
        import numpy as np

        with self.lock:
            photos = {p: ({k.lower() for k in json.loads(kws or "[]")}, n)
                      for p, kws, n in self.db.execute("SELECT path, keywords, faces FROM photos")}
            rows = list(self.db.execute("SELECT path, idx, x, y, w, h, emb FROM faces"))
            noes = {(person, p, i) for person, p, i in
                    self.db.execute("SELECT person, path, idx FROM answers WHERE yes = 0")}
            yeses = list(self.db.execute("SELECT person, path, idx FROM answers WHERE yes = 1"))
            shown = list(self.db.execute("SELECT person, emb FROM shown"))
        people = [p.lower() for p in people]
        out: dict[str, list[Suggestion]] = {p: [] for p in people}
        learned = {p: 0 for p in people}
        if not rows or not people:
            return out, learned
        emb = np.frombuffer(b"".join(r[6] for r in rows), dtype="float32").reshape(len(rows), -1)
        at = {(r[0], r[1]): n for n, r in enumerate(rows)}
        samples = {}
        for person in people:
            idx = [n for n, r in enumerate(rows) if person in photos.get(r[0], (set(), 0))[0]
                   and photos[r[0]][1] == 1]
            idx += [at[(p, i)] for who, p, i in yeses if who == person and (p, i) in at and at[(p, i)] not in idx]
            mine = [np.frombuffer(e, dtype="float32") for who, e in shown if who == person]
            learned[person] = len(idx) + len(mine)
            if idx or mine:
                samples[person] = np.vstack([emb[idx]] + ([np.vstack(mine)] if mine else []))
        if not samples:
            return out, learned
        names = list(samples)
        scores = np.zeros((len(rows), len(names)), dtype="float32")
        for j, person in enumerate(names):
            sims = emb @ samples[person].T  # cosine (all normalised)
            k = min(SAMPLES, sims.shape[1])
            scores[:, j] = np.sort(sims, axis=1)[:, -k:].mean(axis=1)
        best = scores.argmax(axis=1)
        for n, r in enumerate(rows):
            person = names[best[n]]
            sim = float(scores[n, best[n]])
            keywords = photos.get(r[0], (set(), 0))[0]
            if sim < POSSIBLE or person in keywords or (person, r[0], r[1]) in noes:
                continue
            if photos.get(r[0], (set(), 0))[1] == 1 and keywords & set(people):
                continue  # a one-face photo already tagged with one of the people: that face is known
            out[person].append(Suggestion(r[0], r[1], (r[2], r[3], r[4], r[5]), sim))
        for person in out:
            # one face per photo (the most alike), best first
            per_photo: dict[str, Suggestion] = {}
            for s in out[person]:
                if s.path not in per_photo or s.similarity > per_photo[s.path].similarity:
                    per_photo[s.path] = s
            out[person] = sorted(per_photo.values(), key=lambda s: -s.similarity)
        return out, learned

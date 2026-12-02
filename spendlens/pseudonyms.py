"""Replace staff names with pseudonyms before any output is drawn.

Each person gets "Staff 001", "Staff 002" and so on. The numbering follows a hash of
their email, not the alphabet or the staff list order, so a pseudonym gives nothing away
about who it is. The same staff list always gives the same pseudonyms. Shared services
(such as a chatbot) keep their names, because they are not people. Teams are kept.
"""

from __future__ import annotations

import hashlib

import pandas as pd


def mapping(person_ids) -> dict[str, str]:
    ids = sorted(set(person_ids), key=lambda p: hashlib.sha256(p.encode()).hexdigest())
    width = max(3, len(str(len(ids))))
    return {pid: f"Staff {i:0{width}d}" for i, pid in enumerate(ids, start=1)}


def pseudonymise(rows: pd.DataFrame, staff: pd.DataFrame) -> pd.DataFrame:
    rows = rows.copy()
    people = set(staff["person_id"]) | set(rows.loc[~rows["is_service"], "person_id"])
    m = mapping(people)
    named = ~rows["is_service"]
    rows.loc[named, "person"] = rows.loc[named, "person_id"].map(m)
    rows.loc[named, "person_id"] = rows.loc[named, "person"]
    rows["owner"] = rows["owner"].map(lambda o: m.get(o, o) if isinstance(o, str) else o)
    # A personal API key's name (eg "Finance forecasting script") can identify someone, so it
    # becomes tool plus pseudonym. Sources that are just the tool name stay as they are, so
    # spikes are grouped exactly as they are without pseudonyms.
    personal_key = named & (rows["source"] != rows["tool"])
    rows.loc[personal_key, "source"] = (rows.loc[personal_key, "tool"] + " ("
                                        + rows.loc[personal_key, "person"] + ")")
    return rows

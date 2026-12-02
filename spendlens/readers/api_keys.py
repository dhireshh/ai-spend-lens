"""Turn an API key (or project or workspace id) into a person or a named service.

Vendors bill API use by key, not by person, so settings.yaml carries a list like:

    api_keys:
      - vendor: openai
        key_id: key_abc123
        name: Customer service chatbot
        service: true
        team: Customer service
        owner:            # blank means nobody owns this spend
      - vendor: anthropic
        key_id: apikey_01xyz
        name: Finance forecasting script
        person: jo.smith@client.example
"""

from __future__ import annotations

from typing import Any

from spendlens.common import norm_id


def key_lookup(api_keys: list[dict[str, Any]], vendor: str) -> dict[str, dict[str, Any]]:
    return {str(k["key_id"]): k for k in api_keys if str(k.get("vendor", "")).lower() == vendor}


def resolve(key_id: str | None, lookup: dict[str, dict[str, Any]], vendor_label: str) -> dict[str, Any]:
    """Return person_id, is_service, person, team, owner and source for one key."""
    key_id = key_id or "no key"
    entry = lookup.get(str(key_id))
    if entry is None:
        name = f"Unmapped {vendor_label} key {key_id}"
        return {"person_id": name, "is_service": True, "person": name, "team": "Unassigned",
                "owner": None, "source": name}
    if entry.get("person") and not entry.get("service"):
        return {"person_id": norm_id(entry["person"]), "is_service": False, "person": None,
                "team": None, "owner": norm_id(entry.get("owner") or entry["person"]),
                "source": entry.get("name", key_id)}
    name = entry.get("name", key_id)
    owner = entry.get("owner")
    return {"person_id": name, "is_service": True, "person": name,
            "team": entry.get("team") or "Unassigned",
            "owner": norm_id(owner) if owner else None, "source": name}

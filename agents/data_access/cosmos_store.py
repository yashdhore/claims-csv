"""
CSV Store - drop-in replacement for CosmosStore using local CSV files.

Same interface as the Cosmos DB version so all agents work unchanged.
"""

import os
import csv
import re
from pathlib import Path
from typing import Dict, List, Any, Optional

DATA_DIR = Path(__file__).parent.parent.parent / "data"


def _csv_path(name: str) -> Path:
    return DATA_DIR / f"{name}.csv"


def _read_csv(name: str) -> List[Dict[str, Any]]:
    path = _csv_path(name)
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _write_csv(name: str, rows: List[Dict[str, Any]]) -> None:
    if not rows:
        return
    path = _csv_path(name)
    # Union of all keys across all rows so no field is missing
    fieldnames = list(dict.fromkeys(k for row in rows for k in row.keys()))
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


class CsvContainer:
    """Mimics a Cosmos DB container backed by a CSV file."""

    def __init__(self, name: str):
        self.name = name

    def query_items(self, query: str = "", parameters: List[Dict] = None,
                    enable_cross_partition_query: bool = True) -> List[Dict]:
        rows = _read_csv(self.name)
        if not parameters:
            return rows
        match = re.search(r"c\.(\w+)\s*=\s*@(\w+)", query)
        if not match:
            return rows
        field, param_name = match.group(1), match.group(2)
        value = next((p["value"] for p in parameters if p["name"] == f"@{param_name}"), None)
        if value is None:
            return rows
        return [r for r in rows if r.get(field) == str(value)]

    def upsert_item(self, item: Dict[str, Any]) -> Dict[str, Any]:
        rows = _read_csv(self.name)
        # Detect the id field
        for candidate in ("claim_id", "policy_id", "adjuster_id", "event_id", "payment_id", "task_id", "document_id", "note_id", "id"):
            if candidate in item:
                id_field = candidate
                break
        else:
            id_field = "id"
        item_id = str(item.get(id_field, ""))
        flat = {k: str(v) for k, v in item.items()}
        updated = False
        for i, row in enumerate(rows):
            if row.get(id_field) == item_id:
                rows[i] = {**row, **flat}
                updated = True
                break
        if not updated:
            if rows:
                template = {k: "" for k in rows[0].keys()}
                flat = {**template, **flat}
            rows.append(flat)
        _write_csv(self.name, rows)
        return flat


class CosmosStore:
    """CSV-backed store with the same public interface as the Cosmos DB version."""

    def get_container(self, container_name: str) -> CsvContainer:
        return CsvContainer(container_name)

    def get_claim(self, claim_id: str) -> Optional[Dict[str, Any]]:
        for row in _read_csv("claims"):
            if row.get("claim_id") == claim_id or row.get("id") == claim_id:
                return row
        return None

    def get_all_claims(self) -> List[Dict[str, Any]]:
        return _read_csv("claims")

    def insert_claim(self, claim_data: Dict[str, Any]) -> Dict[str, Any]:
        return self.get_container("claims").upsert_item(claim_data)

    def update_claim(self, claim_data: Dict[str, Any]) -> Dict[str, Any]:
        return self.insert_claim(claim_data)

    def insert_agent_event(self, event_data: Dict[str, Any]) -> Dict[str, Any]:
        return self.get_container("agent_events").upsert_item(event_data)

    def get_agent_events(self, claim_id: str) -> List[Dict[str, Any]]:
        return [r for r in _read_csv("agent_events") if r.get("claim_id") == claim_id]


# Same name so all agents import without any changes
cosmos_store = CosmosStore()

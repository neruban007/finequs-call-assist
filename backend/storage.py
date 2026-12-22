import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Protocol

import boto3
from botocore.exceptions import ClientError

from .domain import Entry, Lead

AUTH = "#auth"


class Store(Protocol):
    def leads(self) -> list[Lead]: ...
    def read(self, key: str) -> tuple[int, str] | None: ...
    def history(self, key: str) -> list[Entry]: ...
    def write(self, key: str, version: int, body: str, entry: Entry | None = None) -> bool:
        """Insert version zero or replace the previous version, optionally appending a call."""
        ...


class SQLite:
    def __init__(self, path: str):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS leads (
                    lead_id TEXT PRIMARY KEY, version INTEGER NOT NULL, body TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS call_logs (
                    lead_id TEXT NOT NULL REFERENCES leads(lead_id),
                    call_id TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY(lead_id, call_id)
                );
            """)

    def leads(self):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("SELECT body FROM leads WHERE lead_id != ?", (AUTH,))
            return [Lead.model_validate_json(row[0]) for row in rows]

    def read(self, key):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("SELECT version, body FROM leads WHERE lead_id=?", (key,)).fetchone()

    def history(self, key):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("SELECT body FROM call_logs WHERE lead_id=?", (key,))
            return [Entry.model_validate_json(row[0]) for row in rows]

    def write(self, key, version, body, entry=None):
        try:
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute("PRAGMA foreign_keys=ON")
                if version == 0:
                    result = db.execute("INSERT OR IGNORE INTO leads VALUES (?, 0, ?)", (key, body))
                else:
                    result = db.execute(
                        "UPDATE leads SET version=?, body=? WHERE lead_id=? AND version=?",
                        (version, body, key, version - 1))
                if not result.rowcount:
                    return False
                if entry:
                    db.execute("INSERT INTO call_logs VALUES (?, ?, ?)",
                               (key, entry.call.id, entry.model_dump_json()))
            return True
        except sqlite3.IntegrityError:
            return False


class Dynamo:
    def __init__(self, leads_table: str, calls_table: str):
        self.client = boto3.client("dynamodb")
        self.leads_table = leads_table
        self.calls_table = calls_table

    def leads(self):
        pages = self.client.get_paginator("scan").paginate(TableName=self.leads_table, ConsistentRead=True)
        return [Lead.model_validate_json(item["body"]["S"]) for page in pages
                for item in page["Items"] if item["lead_id"]["S"] != AUTH]

    def read(self, key):
        item = self.client.get_item(TableName=self.leads_table, Key={"lead_id": {"S": key}},
                                    ConsistentRead=True).get("Item")
        if item:
            return int(item["version"]["N"]), item["body"]["S"]

    def history(self, key):
        pages = self.client.get_paginator("query").paginate(
            TableName=self.calls_table, ConsistentRead=True,
            KeyConditionExpression="lead_id = :id", ExpressionAttributeValues={":id": {"S": key}})
        return [Entry.model_validate_json(item["body"]["S"]) for page in pages for item in page["Items"]]

    def write(self, key, version, body, entry=None):
        put = dict(TableName=self.leads_table, Item={
            "lead_id": {"S": key}, "version": {"N": str(version)}, "body": {"S": body}},
            ConditionExpression="attribute_not_exists(lead_id)")
        if version:
            put.update(ConditionExpression="#v = :old", ExpressionAttributeNames={"#v": "version"},
                       ExpressionAttributeValues={":old": {"N": str(version - 1)}})
        try:
            if entry:
                append = dict(TableName=self.calls_table, Item={
                    "lead_id": {"S": key}, "call_id": {"S": entry.call.id},
                    "body": {"S": entry.model_dump_json()}},
                    ConditionExpression="attribute_not_exists(call_id)")
                self.client.transact_write_items(TransactItems=[{"Put": put}, {"Put": append}])
            else:
                self.client.put_item(**put)
            return True
        except ClientError as exc:
            code = exc.response["Error"]["Code"]
            if code == "ConditionalCheckFailedException":
                return False
            if code == "TransactionCanceledException" and any(
                reason["Code"] in ("ConditionalCheckFailed", "TransactionConflict")
                for reason in exc.response.get("CancellationReasons", [])
            ):
                return False
            raise

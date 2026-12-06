#!/usr/bin/env python3
"""Creates every DynamoDB table and index heartcortex.ai uses. Safe to run again.

SPDX-License-Identifier: Apache-2.0

Every table name starts with DYNAMODB_TABLE_PREFIX (default "heartaispec-"). For each table this:
  1. creates it if it is missing (on-demand billing: an idle site costs nothing),
  2. adds any global secondary index that is missing (one at a time, as DynamoDB requires),
  3. turns on TTL for the "ttl" attribute, so DynamoDB deletes old rows itself,
  4. tags it project=heartaispec.
Nothing is ever deleted or changed in a way that loses data.

Usage:
  python3 CreateALLTables.py            # create what is missing
  python3 CreateALLTables.py --check    # only report what exists and what is missing

Credentials: AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_REGION and DYNAMODB_TABLE_PREFIX from the
environment; any that are not set are read from ~/.config/heart/b2_etc.env.

The Worker that uses these tables is heart-monitor/src/worker.src.js (built into FrontEnd/worker.js).
"""
import os
import pathlib
import sys
import time

import boto3
from botocore.exceptions import ClientError

ENV_FILE = pathlib.Path.home() / ".config" / "heart" / "b2_etc.env"

# ---------------------------------------------------------------- the tables
# Every table has the key pk (partition) + sk (sort), both strings, and the TTL attribute "ttl".
TABLES = [
    {
        "name": "user",
        "about": "accounts, email addresses, sign-in codes, sessions, sign-in alerts and rate counters",
        "rows": [
            "USER#<user_id> / PROFILE             primary_email, email_count, created_at, last_login_at, status",
            "USER#<user_id> / EMAIL#<email>       one row per verified address on the account",
            "USER#<user_id> / SEEN#<hash>         browsers and countries seen before (new sign-in alerts)",
            "EMAIL#<email> / EMAIL                user_id: address -> account (unique)",
            "CANON#<canonical email> / CANON      one person, one account (Gmail dots, +tags)",
            "OTP#<purpose>#<email> / OTP          code_hash, expires_at, attempts, sends, window_start",
            "OTPREQ#<email> / OTPREQ              24-hour request counter and hold",
            "OTPFAIL#<email>#<day> / OTPFAIL      wrong codes today; OTPFAIL30#... per 30 days",
            "NEWOK#<email> / NEWOK                new-account checks passed (1 hour)",
            "SESSION#<token hash> / SESSION       user_id, expires_at, browser, country, ip",
            "RATE#<key>#<window ms>#<n> / RATE    rate-limit counters",
        ],
        "indexes": [
            # Every row of one account, such as all its sessions for "sign out everywhere else".
            {"name": "by-user", "hash": "user_id", "range": "sk"},
        ],
    },
    {
        "name": "monitor",
        "about": "HEART Monitor devices and their alerts",
        "rows": [
            "DEVICE#<id> / DEVICE                 claim_hash, key_hash, owner (user_id), name, share, last_seen, status",
            "DEVICE#<id> / ALERT#<uuid>           code, severity, status, detected, resolved",
        ],
        "indexes": [
            # A person's devices, and (scanned) every registered device for the Flatline check.
            # Sparse: unregistered devices have no owner, so they are not in it.
            {"name": "by-owner", "hash": "owner", "range": "pk"},
        ],
    },
]


def load_env_file():
    if not ENV_FILE.exists():
        return
    for line in ENV_FILE.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.replace("export ", "").strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def say(table, text):
    print(f"{table:<26} {text}", flush=True)


def wait_active(client, name):
    """Waits until the table and all its indexes are ACTIVE."""
    while True:
        t = client.describe_table(TableName=name)["Table"]
        busy = [i["IndexName"] for i in t.get("GlobalSecondaryIndexes", []) if i["IndexStatus"] != "ACTIVE"]
        if t["TableStatus"] == "ACTIVE" and not busy:
            return t
        time.sleep(5)


def describe(client, name):
    try:
        return client.describe_table(TableName=name)["Table"]
    except ClientError as e:
        if e.response["Error"]["Code"] == "ResourceNotFoundException":
            return None
        raise


def gsi_spec(ix):
    return {
        "IndexName": ix["name"],
        "KeySchema": [{"AttributeName": ix["hash"], "KeyType": "HASH"}, {"AttributeName": ix["range"], "KeyType": "RANGE"}],
        "Projection": {"ProjectionType": "ALL"},
    }


def ensure_table(client, prefix, spec, check_only):
    name = prefix + spec["name"]
    existing = describe(client, name)

    if existing is None:
        if check_only:
            say(name, "MISSING")
            return False
        attrs = {"pk", "sk"} | {ix["hash"] for ix in spec["indexes"]} | {ix["range"] for ix in spec["indexes"]}
        client.create_table(
            TableName=name,
            BillingMode="PAY_PER_REQUEST",
            AttributeDefinitions=[{"AttributeName": a, "AttributeType": "S"} for a in sorted(attrs)],
            KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}],
            GlobalSecondaryIndexes=[gsi_spec(ix) for ix in spec["indexes"]],
            Tags=[{"Key": "project", "Value": "heartaispec"}],
        )
        say(name, f"creating ({spec['about']})")
        existing = wait_active(client, name)
        say(name, "created")
    else:
        keys = {k["AttributeName"]: k["KeyType"] for k in existing["KeySchema"]}
        if keys != {"pk": "HASH", "sk": "RANGE"}:
            raise SystemExit(f"{name} exists with a different key {keys}: expected pk (HASH) + sk (RANGE). Fix it by hand.")
        say(name, f"exists ({existing['TableStatus'].lower()}, {existing.get('ItemCount', 0)} items)")

    # Indexes: add any that are missing, one at a time.
    have = {i["IndexName"]: i for i in existing.get("GlobalSecondaryIndexes", [])}
    ok = True
    for ix in spec["indexes"]:
        if ix["name"] in have:
            got = [k["AttributeName"] for k in have[ix["name"]]["KeySchema"]]
            if got != [ix["hash"], ix["range"]]:
                raise SystemExit(f"{name}: index {ix['name']} has keys {got}, expected {[ix['hash'], ix['range']]}. Fix it by hand.")
            say(name, f"index {ix['name']} ({ix['hash']}, {ix['range']}): {have[ix['name']]['IndexStatus'].lower()}")
            continue
        if check_only:
            say(name, f"index {ix['name']}: MISSING")
            ok = False
            continue
        client.update_table(
            TableName=name,
            AttributeDefinitions=[{"AttributeName": a, "AttributeType": "S"} for a in (ix["hash"], ix["range"])],
            GlobalSecondaryIndexUpdates=[{"Create": gsi_spec(ix)}],
        )
        say(name, f"index {ix['name']}: adding (can take several minutes)")
        wait_active(client, name)
        say(name, f"index {ix['name']}: active")

    # TTL on "ttl": DynamoDB deletes expired codes, sessions, counters, old alerts and unregistered devices.
    ttl = client.describe_time_to_live(TableName=name)["TimeToLiveDescription"]
    if ttl.get("TimeToLiveStatus") in ("ENABLED", "ENABLING"):
        say(name, f"TTL on \"{ttl.get('AttributeName')}\": {ttl['TimeToLiveStatus'].lower()}")
    elif check_only:
        say(name, "TTL: OFF")
        ok = False
    else:
        client.update_time_to_live(TableName=name, TimeToLiveSpecification={"Enabled": True, "AttributeName": "ttl"})
        say(name, "TTL on \"ttl\": turned on")
    return ok


def main():
    check_only = "--check" in sys.argv[1:]
    load_env_file()
    if not os.environ.get("AWS_ACCESS_KEY_ID") or not os.environ.get("AWS_SECRET_ACCESS_KEY"):
        raise SystemExit(f"No AWS keys: set AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY, or put them in {ENV_FILE}")
    region = os.environ.get("AWS_REGION", "us-east-1")
    prefix = os.environ.get("DYNAMODB_TABLE_PREFIX", "heartaispec-")
    if not prefix:
        raise SystemExit("DYNAMODB_TABLE_PREFIX is empty: every heartaispec table must have a prefix")
    client = boto3.client("dynamodb", region_name=region)
    print(f"DynamoDB in {region}, prefix \"{prefix}\"{' (check only)' if check_only else ''}\n")
    ok = all([ensure_table(client, prefix, spec, check_only) for spec in TABLES])
    if check_only and not ok:
        print("\nSome tables or indexes are missing: run without --check to create them.")
        sys.exit(1)
    print("\nAll tables and indexes are in place.")


if __name__ == "__main__":
    main()

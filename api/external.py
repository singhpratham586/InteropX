"""Explicitly enabled read-only sources. No caller-supplied connection secrets."""
import http.client
import ipaddress
import json
import os
import re
import socket
import ssl
from urllib.parse import urlsplit

from . import engine
from .imports import MAX_BYTES, MAX_ROWS, decode, records
from .store import Fault


def rest(text):
    allowed = {s.strip().lower() for s in os.getenv("INTEROPX_REST_HOSTS", "").split(",") if s.strip()}
    try:
        url = urlsplit(text)
        host = url.hostname
        if (url.scheme != "https" or not host or host not in allowed or url.netloc.lower() != host
                or url.query or url.fragment or not re.fullmatch(r"[a-z0-9.-]+", host)
                or not re.fullmatch(r"[/a-zA-Z0-9_.~-]*", url.path) or ".." in url.path):
            raise Fault("Use a public HTTPS URL on INTEROPX_REST_HOSTS without credentials, query or custom port.")
        addresses = {entry[4][0] for entry in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
        for address in addresses:
            ip = ipaddress.ip_address(address)
            if not ip.is_global or ip.is_multicast or getattr(ip, "ipv4_mapped", None):
                raise Fault("Destination must use public unicast addresses.")
        if not addresses:
            raise Fault("No public destination found.")
        # Connect to the checked address. Preserve hostname for TLS verification and HTTP Host.
        client = http.client.HTTPSConnection(host, timeout=5)
        with socket.create_connection((sorted(addresses)[0], 443), timeout=5) as sock:
            client.sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
            try:
                headers = {"Accept": "application/json"}
                token = os.getenv("INTEROPX_REST_TOKEN_" + re.sub("[.-]", "_", host.upper()))
                if token:
                    headers["Authorization"] = "Bearer " + token
                client.request("GET", url.path or "/", headers=headers)
                response = client.getresponse()
                if response.status != 200:
                    raise Fault(f"REST read returned HTTP {response.status}. Redirects are disabled.")
                payload = response.read(MAX_BYTES + 1)
                if len(payload) > MAX_BYTES:
                    raise Fault("REST response exceeds byte limit.")
            finally:
                client.close()
        rows = records(decode(payload))
        return rows, engine.infer(rows)
    except (OSError, ValueError, http.client.HTTPException):
        raise Fault("REST read failed. Check the destination and contract.") from None


def postgres(key):
    if not re.fullmatch(r"[A-Z][A-Z0-9_]{0,40}", key):
        raise Fault("Supply a configured uppercase PostgreSQL alias.")
    name = "INTEROPX_PG_" + key
    dsn = os.getenv(name)
    table = os.getenv(name + "_TABLE", "")
    if not dsn or not re.fullmatch(r"[a-z_][a-z_0-9]*\.[a-z_][a-z_0-9]*", table):
        raise Fault("Configure an allowed PostgreSQL alias and schema.table on the server.")
    try:
        import psycopg
        from psycopg import sql
        from psycopg.rows import dict_row
    except ImportError:
        raise Fault("The optional psycopg driver is required for PostgreSQL.") from None
    schema, relation = table.split(".")
    try:
        with psycopg.connect(dsn, connect_timeout=5, row_factory=dict_row) as conn:
            conn.execute("SET TRANSACTION READ ONLY")
            conn.execute("SET LOCAL statement_timeout='5s'")
            metadata = conn.execute("""
                SELECT c.column_name,c.data_type,c.is_nullable,tc.constraint_type,
                       ref.table_name ref_table, ref.column_name ref_column
                FROM information_schema.columns c
                LEFT JOIN information_schema.key_column_usage k
                  ON (k.table_schema,k.table_name,k.column_name)=(c.table_schema,c.table_name,c.column_name)
                LEFT JOIN information_schema.table_constraints tc
                  ON (tc.constraint_schema,tc.constraint_name,tc.table_name)=(k.constraint_schema,k.constraint_name,k.table_name)
                LEFT JOIN information_schema.constraint_column_usage ref
                  ON (ref.constraint_schema,ref.constraint_name)=(k.constraint_schema,k.constraint_name)
                WHERE c.table_schema=%s AND c.table_name=%s ORDER BY c.ordinal_position
            """, (schema, relation)).fetchall()
            query = sql.SQL("SELECT * FROM {} LIMIT %s").format(sql.Identifier(schema, relation))
            batch = conn.execute(query, (MAX_ROWS,)).fetchall()
        if not batch:
            raise Fault("The selected relation must contain sample rows.")
        rows = records(decode(json.dumps(batch, default=str, allow_nan=False)))
        fields = engine.infer(rows)
        for field in fields:
            for col in metadata:
                if col["column_name"] != field["name"]:
                    continue
                field["required"] = col["is_nullable"] == "NO"
                field["databaseType"] = col["data_type"]
                if col["constraint_type"] == "PRIMARY KEY":
                    field["primary"] = True
                if col["constraint_type"] == "FOREIGN KEY" and col["ref_table"]:
                    field["references"] = f'{col["ref_table"]}.{col["ref_column"]}'
        return rows, fields
    except (psycopg.Error, TypeError, ValueError):
        raise Fault("PostgreSQL read failed. Check driver, credentials and read permissions.") from None

"""One encrypted SQLite database per account, committed by conditional replacement.

Wire format follows Vercel Blob API v13 (@vercel/blob 3.0.1). The synchronous Python
SDK 0.6.6 does not expose If-Match on put_blob or useCache=False on get_blob.
"""
import base64
import hashlib
import hmac
import http.client
import json
import os
import re
import zlib
from urllib.parse import urlencode

from cryptography.fernet import Fernet, InvalidToken

from .store import Fault, dump

LIMIT = 12 * 1024 * 1024
MAX_BLOB = 3 * 1024 * 1024
CONFLICT = "Another request changed your account. Reload the workspace before trying again."
UNAVAILABLE = "Account storage is unavailable. Reload and check the latest state before retrying."


def name_for(username):
    return hashlib.sha256(("interopx.account.v1:" + username).encode()).hexdigest()


def _cipher(identifier):
    # Bind the ciphertext to the storage path so account files cannot be interchanged.
    key = base64.urlsafe_b64decode(os.environ["INTEROPX_ACCOUNT_KEY"])
    subkey = hmac.digest(key, ("sqlite.v1." + identifier).encode(), "sha256")
    return Fernet(base64.urlsafe_b64encode(subkey))


def seal(identifier, path):
    if path.stat().st_size > LIMIT:
        raise Fault("This account database has reached its size limit.", 413)
    encrypted = _cipher(identifier).encrypt(zlib.compress(path.read_bytes(), 3))
    if len(encrypted) > MAX_BLOB:
        raise Fault("This account database has reached its storage limit.", 413)
    return encrypted


def restore(identifier, body, path):
    try:
        data = _cipher(identifier).decrypt(body)
        stream = zlib.decompressobj()
        database = stream.decompress(data, LIMIT + 1)
        if not stream.eof or len(database) > LIMIT or not database.startswith(b"SQLite format 3"):
            raise Fault(UNAVAILABLE, 503)
        path.write_bytes(database)
    except (InvalidToken, zlib.error):
        raise Fault(UNAVAILABLE, 503) from None


class PrivateStore:
    def __init__(self, identifier):
        self.token = os.environ.get("BLOB_READ_WRITE_TOKEN", "")
        parts = self.token.split("_")
        if (len(parts) < 5 or not re.fullmatch(r"[A-Za-z0-9]+", parts[3])
                or not re.fullmatch("[a-f0-9]{64}", identifier)):
            raise Fault(UNAVAILABLE, 503)
        self.host = parts[3].lower() + ".private.blob.vercel-storage.com"
        self.path = "accounts/v1/" + identifier + ".db.enc"

    def _request(self, method, host, path, headers=None, body=None):
        conn = http.client.HTTPSConnection(host, timeout=10)
        try:
            conn.request(method, path, body=body, headers={
                "Authorization": "Bearer " + self.token, **(headers or {})})
            response = conn.getresponse()
            payload = response.read(MAX_BLOB + 1)
            if len(payload) > MAX_BLOB:
                raise Fault(UNAVAILABLE, 503)
            if 200 <= response.status < 300:
                return payload, response.getheader("ETag")
            if method == "GET" and response.status == 404:
                return None, None
            if response.status in (409, 412):
                raise Fault(CONFLICT, 409)
            if response.status == 400:
                try:
                    code = json.loads(payload)["error"]["code"]
                except (ValueError, KeyError, TypeError):
                    code = None
                if code in ("precondition_failed", "blob_already_exists"):
                    raise Fault(CONFLICT, 409)
            print("account storage", method, response.status, flush=True)
            raise Fault(UNAVAILABLE, 503)
        except (OSError, http.client.HTTPException):
            raise Fault(UNAVAILABLE, 503) from None
        finally:
            conn.close()

    def read(self):
        raw, etag = self._request("GET", self.host, "/" + self.path + "?cache=0")
        if raw is not None and not etag:
            raise Fault(UNAVAILABLE, 503)
        return raw, etag

    def write(self, encrypted, etag):
        headers = {"x-api-version": "13", "x-vercel-blob-access": "private",
                   "x-add-random-suffix": "0", "x-content-type": "application/octet-stream",
                   "x-allow-overwrite": "1" if etag else "0"}
        if etag:
            headers["x-if-match"] = etag
        self._request("PUT", "vercel.com", "/api/blob?" + urlencode({"pathname": self.path}),
                      headers, encrypted)

    def delete(self, etag):
        if not etag:
            raise Fault(CONFLICT, 409)
        self._request("POST", "vercel.com", "/api/blob/delete",
                      {"x-api-version": "13", "x-if-match": etag, "Content-Type": "application/json"},
                      dump({"urls": ["https://" + self.host + "/" + self.path]}).encode())

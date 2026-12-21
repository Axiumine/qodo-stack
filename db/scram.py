"""SCRAM-SHA-256 verifier of a password, as PostgreSQL stores it: the server never needs the clear password.

    printf '%s' "$password" | python3 -I scram.py        prints  SCRAM-SHA-256$4096:<salt>$<StoredKey>:<ServerKey>
"""
import base64
import hashlib
import hmac
import os
import sys


def verifier(password, iterations=4096, salt=None):
    salt = salt or os.urandom(16)
    salted = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    client_key = hmac.new(salted, b"Client Key", hashlib.sha256).digest()
    stored_key = hashlib.sha256(client_key).digest()
    server_key = hmac.new(salted, b"Server Key", hashlib.sha256).digest()
    b64 = lambda data: base64.b64encode(data).decode()  # noqa: E731
    return f"SCRAM-SHA-256${iterations}:{b64(salt)}${b64(stored_key)}:{b64(server_key)}"


if __name__ == "__main__":
    print(verifier(sys.stdin.read()))

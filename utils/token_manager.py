import json
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials


def ensure_dirs(*paths: Path) -> None:
    for path in paths:
        path.mkdir(parents=True, exist_ok=True)


def _load_or_create_key(key_file: Path) -> bytes:
    key_file.parent.mkdir(parents=True, exist_ok=True)
    if key_file.exists():
        return key_file.read_bytes()

    key = Fernet.generate_key()
    key_file.write_bytes(key)
    return key


def _cipher(key_file: Path) -> Fernet:
    key = _load_or_create_key(key_file)
    return Fernet(key)


def save_credentials(credentials: Credentials, token_file: Path, key_file: Path) -> None:
    token_file.parent.mkdir(parents=True, exist_ok=True)
    cipher = _cipher(key_file)
    encrypted = cipher.encrypt(credentials.to_json().encode("utf-8"))
    token_file.write_bytes(encrypted)


def load_credentials(token_file: Path, key_file: Path, scopes: list[str]) -> Credentials | None:
    if not token_file.exists():
        return None

    cipher = _cipher(key_file)
    try:
        decrypted = cipher.decrypt(token_file.read_bytes()).decode("utf-8")
    except InvalidToken as exc:
        raise RuntimeError(
            "Could not decrypt token file. If this is a new machine, run auth.py again."
        ) from exc

    token_info = json.loads(decrypted)
    return Credentials.from_authorized_user_info(token_info, scopes)


def refresh_token_if_needed(credentials: Credentials) -> Credentials:
    if credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())
    return credentials


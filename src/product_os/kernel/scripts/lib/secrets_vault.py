#!/usr/bin/env python3
"""
PRODUCT OS - ENCRYPTED SECRETS VAULT

Mã hóa thông tin tài khoản và token nhạy cảm (META_ACCESS_TOKEN,
META_AD_ACCOUNT_ID, GA4/GSC/Backend tokens...) bằng Fernet (AES-128-CBC + HMAC-SHA256)
kết hợp PBKDF2-HMAC-SHA256.

Nguyên tắc bảo mật:
  - Dữ liệu mã hóa lưu tại 07_ANALYTICS/data/.secrets.enc (gitignored, chmod 600).
  - Master key lưu NGOÀI repo tại ~/.config/product-os/master.key (chmod 600),
    hoặc truyền qua biến môi trường PRODUCT_OS_SECRETS_KEY.
  - Không bao giờ lưu plaintext secret trong config.yaml, DB SQLite, hay git.
  - Hàm list_keys() chỉ trả về tên key và giá trị đã che (masked).

Usage:
    ./.venv/bin/python scripts/lib/secrets_vault.py set META_ACCESS_TOKEN
    ./.venv/bin/python scripts/lib/secrets_vault.py list
    ./.venv/bin/python scripts/lib/secrets_vault.py delete META_ACCESS_TOKEN
"""

import argparse
import base64
import getpass
import json
import os
import stat
import sys
from pathlib import Path
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _ws import WS_ROOT
REPO_ROOT = WS_ROOT
DEFAULT_VAULT_PATH = REPO_ROOT / "07_ANALYTICS" / "data" / ".secrets.enc"
DEFAULT_KEY_PATH = Path.home() / ".config" / "product-os" / "master.key"


def _chmod_600(path: Path) -> None:
    try:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass


def _derive_fernet_key(secret_material: bytes, salt: bytes) -> bytes:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=480_000,
    )
    return base64.urlsafe_b64encode(kdf.derive(secret_material))


def _get_or_create_master_secret(key_path: Path = DEFAULT_KEY_PATH, create: bool = True) -> bytes:
    env_key = os.environ.get("PRODUCT_OS_SECRETS_KEY", "").strip()
    if env_key:
        return env_key.encode("utf-8")
    if key_path.is_file():
        return key_path.read_bytes().strip()
    if not create:
        raise FileNotFoundError(f"Chưa có master key tại {key_path} và chưa set PRODUCT_OS_SECRETS_KEY.")
    key_path.parent.mkdir(parents=True, exist_ok=True)
    generated = base64.urlsafe_b64encode(os.urandom(32))
    key_path.write_bytes(generated)
    _chmod_600(key_path)
    return generated


def mask_value(val: str) -> str:
    """Che giá trị nhạy cảm khi hiển thị."""
    if len(val) <= 6:
        return "***"
    return f"{val[:3]}***{val[-3:]}"


def load_vault(vault_path: Path = DEFAULT_VAULT_PATH, key_path: Path = DEFAULT_KEY_PATH) -> dict[str, str]:
    """Đọc và giải mã toàn bộ vault. Trả dict rỗng nếu chưa tồn tại."""
    if not vault_path.is_file():
        return {}
    raw = json.loads(vault_path.read_text(encoding="utf-8"))
    salt = base64.b64decode(raw["salt"])
    token = raw["ciphertext"].encode("utf-8")
    secret = _get_or_create_master_secret(key_path=key_path, create=False)
    fernet = Fernet(_derive_fernet_key(secret, salt))
    try:
        plaintext = fernet.decrypt(token)
    except InvalidToken as e:
        raise ValueError("Sai master key hoặc dữ liệu vault bị hỏng.") from e
    return json.loads(plaintext.decode("utf-8"))


def save_vault(data: dict[str, str], vault_path: Path = DEFAULT_VAULT_PATH, key_path: Path = DEFAULT_KEY_PATH) -> None:
    """Mã hóa và ghi vault xuống đĩa với quyền 0600."""
    vault_path.parent.mkdir(parents=True, exist_ok=True)
    salt = os.urandom(16)
    secret = _get_or_create_master_secret(key_path=key_path, create=True)
    fernet = Fernet(_derive_fernet_key(secret, salt))
    ciphertext = fernet.encrypt(json.dumps(data, ensure_ascii=False).encode("utf-8")).decode("utf-8")
    payload = {
        "version": 1,
        "kdf": "pbkdf2_sha256_480000",
        "salt": base64.b64encode(salt).decode("ascii"),
        "ciphertext": ciphertext,
    }
    vault_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    _chmod_600(vault_path)


def set_secret(key: str, value: str, vault_path: Path = DEFAULT_VAULT_PATH, key_path: Path = DEFAULT_KEY_PATH) -> None:
    data = load_vault(vault_path=vault_path, key_path=key_path) if vault_path.is_file() else {}
    data[key.strip()] = value.strip()
    save_vault(data, vault_path=vault_path, key_path=key_path)


def get_secret(key: str, vault_path: Path = DEFAULT_VAULT_PATH, key_path: Path = DEFAULT_KEY_PATH) -> Optional[str]:
    if not vault_path.is_file():
        return None
    data = load_vault(vault_path=vault_path, key_path=key_path)
    return data.get(key.strip())


def delete_secret(key: str, vault_path: Path = DEFAULT_VAULT_PATH, key_path: Path = DEFAULT_KEY_PATH) -> bool:
    if not vault_path.is_file():
        return False
    data = load_vault(vault_path=vault_path, key_path=key_path)
    if key.strip() not in data:
        return False
    del data[key.strip()]
    save_vault(data, vault_path=vault_path, key_path=key_path)
    return True


def list_masked(vault_path: Path = DEFAULT_VAULT_PATH, key_path: Path = DEFAULT_KEY_PATH) -> dict[str, str]:
    data = load_vault(vault_path=vault_path, key_path=key_path)
    return {k: mask_value(v) for k, v in sorted(data.items())}


def main() -> int:
    parser = argparse.ArgumentParser(description="Product OS Encrypted Secrets Vault")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_set = sub.add_parser("set", help="Lưu và mã hóa một secret (nhập ẩn nếu bỏ trống value)")
    p_set.add_argument("key")
    p_set.add_argument("value", nargs="?", default="")

    sub.add_parser("list", help="Liệt kê các secret đã lưu (giá trị luôn được che)")

    p_del = sub.add_parser("delete", help="Xóa một secret khỏi vault")
    p_del.add_argument("key")

    args = parser.parse_args()
    if args.cmd == "set":
        val = args.value or getpass.getpass(f"Nhập giá trị cho {args.key} (ẩn): ")
        if not val.strip():
            print("[!] Giá trị rỗng, hủy lưu.")
            return 1
        set_secret(args.key, val)
        print(f"[+] Đã mã hóa và lưu '{args.key}' ({mask_value(val.strip())}) vào vault.")
        return 0
    if args.cmd == "list":
        masked = list_masked()
        if not masked:
            print("[i] Vault trống.")
            return 0
        for k, v in masked.items():
            print(f"  {k:<28} : {v}")
        return 0
    if args.cmd == "delete":
        ok = delete_secret(args.key)
        print(f"[+] Đã xóa '{args.key}'." if ok else f"[!] Không thấy '{args.key}' trong vault.")
        return 0 if ok else 1
    return 1


if __name__ == "__main__":
    sys.exit(main())

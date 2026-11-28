from pwdlib import PasswordHash
from pwdlib.hashers.bcrypt import BcryptHasher

password_hasher = PasswordHash((BcryptHasher(),))
_DUMMY_PASSWORD_HASH = password_hasher.hash("nonexistent-account-password")


def hash_password(password: str) -> str:
    if len(password.encode("utf-8")) > 72:
        raise ValueError("Bcrypt passwords cannot exceed 72 UTF-8 bytes")
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    if len(password.encode("utf-8")) > 72:
        return False
    return password_hasher.verify(password, password_hash)


def verify_dummy_password(password: str) -> None:
    verify_password(password, _DUMMY_PASSWORD_HASH)

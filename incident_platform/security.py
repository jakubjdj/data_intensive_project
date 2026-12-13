"""Salted PBKDF2 password storage using Python's standard library."""
import hashlib
import hmac
import secrets


def hash_password(password):
    """Return a salted PBKDF2-SHA256 string; reject passwords under 10 characters."""
    if len(password) < 10:
        raise ValueError("Use at least 10 characters for passwords.")
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 310000).hex()
    return f"pbkdf2_sha256$310000${salt}${digest}"


def verify_password(password, stored):
    """Return whether plaintext matches a stored hash; reject malformed formats."""
    try:
        algorithm, rounds, salt, expected = stored.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(rounds)).hex()
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False

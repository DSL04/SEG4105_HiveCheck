"""Password hashing for the predefined demo accounts."""
import hashlib
import hmac
import secrets

ITERATIONS = 600_000  # Slow password hashing limits guessing attempts.


def hash_password(password):
    salt = secrets.token_hex(16)  # Generate a different salt for each account.
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), ITERATIONS)
    return f"{salt}${digest.hex()}"  # Store the salt and hash, not the password.


def verify_password(password, stored_hash):
    salt, expected = stored_hash.split("$", 1)  # Recover the stored salt.
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), ITERATIONS)
    return hmac.compare_digest(digest.hex(), expected)  # Compare without early exit.

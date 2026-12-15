import os
from pathlib import Path

from dotenv import load_dotenv
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from flask_jwt_extended import JWTManager

# Neon deploy writes DATABASE_URL into the repo-root .env.local. App secrets
# stay in backend/.env. Existing process env wins so tests can pin SQLite.
_BACKEND_DIR = Path(__file__).resolve().parent
_ROOT_DIR = _BACKEND_DIR.parent
load_dotenv(_BACKEND_DIR / ".env")
load_dotenv(_ROOT_DIR / ".env")
load_dotenv(_ROOT_DIR / ".env.local")
if not os.getenv("PASSWORD_PEPPER"):
    load_dotenv(_BACKEND_DIR / ".env.example")


jwt = JWTManager()
PEPPER = os.getenv('PASSWORD_PEPPER')
if not PEPPER:
    raise RuntimeError("PASSWORD_PEPPER is missing from your .env")

hidden = PasswordHasher(memory_cost=65536, time_cost=4, parallelism=3)

def Hashing(password: str) -> str:
    peppered = f"{password}{PEPPER}"
    return hidden.hash(peppered)



def Verifier(stored_hash: str, password: str) -> bool:
    try:
        peppered = f"{password}{PEPPER}"
        hidden.verify(stored_hash, peppered)
        return True
    except VerifyMismatchError:
        return False
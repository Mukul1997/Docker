import bcrypt

def get_password_hash(password: str) -> str:
    """
    Hashes a plain text password using bcrypt.
    """
    # 1. Convert string to bytes
    pwd_bytes = password.encode('utf-8')
    # 2. Generate a salt and hash the password
    salt = bcrypt.gensalt()
    hashed_password = bcrypt.hashpw(pwd_bytes, salt)
    # 3. Decode back to string for MongoDB storage
    return hashed_password.decode('utf-8')

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Checks if a plain text password matches the stored hash.
    """
    # Convert both to bytes for the comparison
    return bcrypt.checkpw(
        plain_password.encode('utf-8'), 
        hashed_password.encode('utf-8')
    )
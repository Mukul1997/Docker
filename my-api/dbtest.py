import asyncio
from motor.motor_asyncio import AsyncIOMotorClient
from hashish import get_password_hash 

async def seed_user():
    client = AsyncIOMotorClient("mongodb://admin:admin123@localhost:27017")
    db = client.scraper_db
    
    # Use the raw bcrypt hash function
    password_hash = get_password_hash("jd69")
    
    test_user = {
        "username": "johndoe",
        "email": "johndoe@example.com",
        "full_name": "John Doe",
        "hashed_password": password_hash,
        "disabled": False
    }
    
    # Optional: Clear old buggy data first
    await db.users.delete_one({"username": "johndoe"})
    
    await db.users.insert_one(test_user)
    print("✅ User 'johndoe' created successfully with a valid bcrypt hash.")

if __name__ == "__main__":
    asyncio.run(seed_user())
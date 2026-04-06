import httpx
from bs4 import BeautifulSoup
from fastapi import FastAPI, Depends, HTTPException, status, BackgroundTasks
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from motor.motor_asyncio import AsyncIOMotorClient
from datetime import datetime, timedelta, timezone
from jose import jwt, JWTError
import traceback
import os

from hashish import get_password_hash, verify_password

app = FastAPI()

# --- 1. CONFIGURATION & DB ---
MONGODB_URL = os.getenv("MONGODB_URL", "mongodb://admin:admin123@localhost:27017")
# MONGODB_URL = "mongodb://admin:admin123@localhost:27017"
SECRET_KEY = "your-secret-key-keep-it-safe"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

client = AsyncIOMotorClient(MONGODB_URL)
db = client.scraper_db
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

# --- 2. AUTHENTICATION HELPERS ---
async def get_user(username: str):
    return await db.users.find_one({"username": username})

async def get_current_user(token: str = Depends(oauth2_scheme)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
        
    user = await get_user(username)
    if user is None:
        raise credentials_exception
    return user

# --- 3. SCRAPER LOGIC (The "Hands-on" Service) ---   
async def background_scrape_task(target_url: str, current_user: str):
    """
    PROTECTED: Requires a valid JWT.
    Scrapes a URL and saves the result to MongoDB.
    """
    print(f"Starting background scrape for: {target_url}")
    data = await run_scraper(target_url)
    if not data:
        print(f"❌ Background scrape failed for: {target_url}")
        raise HTTPException(status_code=400, detail="Failed to scrape URL")
    else:
        # Associate the data with the user who triggered it
        data["owner"] = current_user
        await db.scraped_results.insert_one(data)
        print(f"✅ Background scrape complete for: {target_url}")

async def run_scraper(url: str):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "DNT": "1", # Do Not Track request
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1"
    }
    try:
        async with httpx.AsyncClient(timeout=5.0, verify=False) as client:
            # Adding a User-Agent header makes you look like a browser, not a bot
            # headers = {"User-Agent": "Mozilla/5.0"}
            response = await client.get(url, headers=headers)
            response.raise_for_status() # This triggers an error for 404/500 responses
            
            soup = BeautifulSoup(response.text, "html.parser")
            return {
                "title": soup.title.string if soup.title else "No Title",
                "url": url,
                "scraped_at": datetime.now(timezone.utc)
            }
    except Exception as e:
        print(f"Scraper Error: {e}") # This shows up in your terminal
        print("--- SCRAPER ERROR TRACEBACK ---")
        traceback.print_exc()
        return None

# --- 4. ENDPOINTS ---

@app.post("/token")
async def login(form_data: OAuth2PasswordRequestForm = Depends()):
    user = await get_user(form_data.username)
    # verify_password is your pure bcrypt function from the previous step
    if not user or not verify_password(form_data.password, user["hashed_password"]):
        raise HTTPException(status_code=400, detail="Incorrect username or password")
    
    access_token = jwt.encode(
        {"sub": user["username"], "exp": datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)},
        SECRET_KEY, algorithm=ALGORITHM
    )
    return {"access_token": access_token, "token_type": "bearer"}

@app.post("/scrape", status_code=202)
async def scrape_endpoint(target_url: str, background_tasks: BackgroundTasks, current_user: dict = Depends(get_current_user)):
    """
    Returns 202 Accepted immediately. 
    The scraping happens in the background.
    """
    # We "add" the task to the queue
    print(current_user["username"])
    background_tasks.add_task(background_scrape_task, target_url, current_user["username"])
    
    return {
        "message": "Scraping session started in the background",
        "target_url": target_url
    }

@app.get("/results")
async def get_results(current_user: dict = Depends(get_current_user)):
    """
    Returns all items scraped by the logged-in user.
    """
    cursor = db.scraped_results.find({"owner": current_user["username"]})
    results = await cursor.to_list(length=100)
    # Convert ObjectIds to strings for JSON serialization
    for r in results:
        r["_id"] = str(r["_id"])
    return results
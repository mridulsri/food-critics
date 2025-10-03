from fastapi import FastAPI, APIRouter, HTTPException, Depends, Request, Response
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List, Optional
import uuid
from datetime import datetime, timezone, timedelta
import httpx

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create the main app without a prefix
app = FastAPI(title="Food Critic API")

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# Models
class User(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    email: str
    name: str
    picture: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class UserSession(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    session_token: str
    expires_at: datetime
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class Restaurant(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    cuisine_type: str
    description: str
    address: str
    phone: Optional[str] = None
    price_range: str  # $, $$, $$$, $$$$
    image_url: str
    average_rating: float = 0.0
    total_reviews: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class RestaurantCreate(BaseModel):
    name: str
    cuisine_type: str
    description: str
    address: str
    phone: Optional[str] = None
    price_range: str
    image_url: str

class Review(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    restaurant_id: str
    user_id: str
    user_name: str
    user_picture: str
    rating: int  # 1-5 stars
    comment: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ReviewCreate(BaseModel):
    restaurant_id: str
    rating: int
    comment: str

# Helper function to prepare data for MongoDB
def prepare_for_mongo(data):
    if isinstance(data, dict):
        for key, value in data.items():
            if isinstance(value, datetime):
                data[key] = value.isoformat()
    return data

# Helper function to parse data from MongoDB
def parse_from_mongo(item):
    if isinstance(item.get('created_at'), str):
        item['created_at'] = datetime.fromisoformat(item['created_at'].replace('Z', '+00:00'))
    if isinstance(item.get('expires_at'), str):
        item['expires_at'] = datetime.fromisoformat(item['expires_at'].replace('Z', '+00:00'))
    return item

# Authentication helper functions
async def get_current_user(request: Request) -> Optional[User]:
    # Try to get session token from cookie first, then Authorization header
    session_token = request.cookies.get("session_token")
    
    if not session_token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            session_token = auth_header[7:]
    
    if not session_token:
        return None
    
    # Check if session exists and is not expired
    session = await db.user_sessions.find_one({
        "session_token": session_token,
        "expires_at": {"$gt": datetime.now(timezone.utc).isoformat()}
    })
    
    if not session:
        return None
    
    # Get user data
    user_doc = await db.users.find_one({"id": session["user_id"]})
    if not user_doc:
        return None
    
    return User(**parse_from_mongo(user_doc))

async def require_auth(request: Request) -> User:
    user = await get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required")
    return user

# Authentication endpoints
@api_router.post("/auth/session")
async def create_session(request: Request, response: Response):
    session_id = request.headers.get("X-Session-ID")
    if not session_id:
        raise HTTPException(status_code=400, detail="Session ID required")
    
    # Call Emergent auth service to get user data
    try:
        async with httpx.AsyncClient() as client:
            auth_response = await client.get(
                "https://demobackend.emergentagent.com/auth/v1/env/oauth/session-data",
                headers={"X-Session-ID": session_id},
                timeout=10.0
            )
            
        if auth_response.status_code != 200:
            raise HTTPException(status_code=400, detail="Invalid session")
            
        user_data = auth_response.json()
        
        # Check if user already exists
        existing_user = await db.users.find_one({"email": user_data["email"]})
        
        if existing_user:
            user = User(**parse_from_mongo(existing_user))
        else:
            # Create new user
            user = User(
                email=user_data["email"],
                name=user_data["name"],
                picture=user_data["picture"]
            )
            user_dict = prepare_for_mongo(user.dict())
            await db.users.insert_one(user_dict)
        
        # Create session
        session_token = user_data["session_token"]
        expires_at = datetime.now(timezone.utc) + timedelta(days=7)
        
        user_session = UserSession(
            user_id=user.id,
            session_token=session_token,
            expires_at=expires_at
        )
        
        session_dict = prepare_for_mongo(user_session.dict())
        await db.user_sessions.insert_one(session_dict)
        
        # Set httpOnly cookie
        response.set_cookie(
            key="session_token",
            value=session_token,
            httponly=True,
            secure=True,
            samesite="none",
            path="/",
            max_age=7 * 24 * 60 * 60  # 7 days
        )
        
        return {
            "user": {
                "id": user.id,
                "email": user.email,
                "name": user.name,
                "picture": user.picture
            },
            "session_token": session_token
        }
        
    except httpx.RequestError:
        raise HTTPException(status_code=500, detail="Authentication service error")

@api_router.get("/auth/me")
async def get_current_user_info(request: Request):
    user = await get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "picture": user.picture
    }

@api_router.post("/auth/logout")
async def logout(request: Request, response: Response):
    session_token = request.cookies.get("session_token")
    
    if session_token:
        # Delete session from database
        await db.user_sessions.delete_one({"session_token": session_token})
        
        # Clear cookie
        response.delete_cookie(
            key="session_token",
            path="/",
            secure=True,
            samesite="none"
        )
    
    return {"message": "Logged out successfully"}

# Restaurant endpoints
@api_router.get("/restaurants", response_model=List[Restaurant])
async def get_restaurants(cuisine: Optional[str] = None):
    query = {}
    if cuisine:
        query["cuisine_type"] = {"$regex": cuisine, "$options": "i"}
    
    restaurants = await db.restaurants.find(query).to_list(1000)
    return [Restaurant(**parse_from_mongo(restaurant)) for restaurant in restaurants]

@api_router.get("/restaurants/{restaurant_id}", response_model=Restaurant)
async def get_restaurant(restaurant_id: str):
    restaurant = await db.restaurants.find_one({"id": restaurant_id})
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    return Restaurant(**parse_from_mongo(restaurant))

@api_router.post("/restaurants", response_model=Restaurant)
async def create_restaurant(restaurant_data: RestaurantCreate):
    restaurant = Restaurant(**restaurant_data.dict())
    restaurant_dict = prepare_for_mongo(restaurant.dict())
    await db.restaurants.insert_one(restaurant_dict)
    return restaurant

# Review endpoints
@api_router.get("/restaurants/{restaurant_id}/reviews", response_model=List[Review])
async def get_restaurant_reviews(restaurant_id: str):
    reviews = await db.reviews.find({"restaurant_id": restaurant_id}).sort("created_at", -1).to_list(1000)
    return [Review(**parse_from_mongo(review)) for review in reviews]

@api_router.post("/restaurants/{restaurant_id}/reviews", response_model=Review)
async def create_review(restaurant_id: str, review_data: ReviewCreate, request: Request):
    # Require authentication
    user = await require_auth(request)
    
    # Check if restaurant exists
    restaurant = await db.restaurants.find_one({"id": restaurant_id})
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    
    # Create review with user information
    review = Review(
        restaurant_id=restaurant_id,
        user_id=user.id,
        user_name=user.name,
        user_picture=user.picture,
        rating=review_data.rating,
        comment=review_data.comment
    )
    
    review_dict = prepare_for_mongo(review.dict())
    await db.reviews.insert_one(review_dict)
    
    # Update restaurant average rating
    await update_restaurant_rating(restaurant_id)
    
    return review

async def update_restaurant_rating(restaurant_id: str):
    # Calculate new average rating
    pipeline = [
        {"$match": {"restaurant_id": restaurant_id}},
        {"$group": {"_id": None, "avg_rating": {"$avg": "$rating"}, "count": {"$sum": 1}}}
    ]
    result = await db.reviews.aggregate(pipeline).to_list(1)
    
    if result:
        avg_rating = round(result[0]["avg_rating"], 1)
        total_reviews = result[0]["count"]
        await db.restaurants.update_one(
            {"id": restaurant_id},
            {"$set": {"average_rating": avg_rating, "total_reviews": total_reviews}}
        )

# Search endpoint
@api_router.get("/search", response_model=List[Restaurant])
async def search_restaurants(q: str):
    query = {
        "$or": [
            {"name": {"$regex": q, "$options": "i"}},
            {"cuisine_type": {"$regex": q, "$options": "i"}},
            {"description": {"$regex": q, "$options": "i"}}
        ]
    }
    restaurants = await db.restaurants.find(query).to_list(1000)
    return [Restaurant(**parse_from_mongo(restaurant)) for restaurant in restaurants]

# Initialize sample data
@api_router.post("/init-data")
async def initialize_sample_data():
    # Check if data already exists
    existing = await db.restaurants.count_documents({})
    if existing > 0:
        return {"message": "Sample data already exists"}
    
    sample_restaurants = [
        {
            "name": "Bella Vista",
            "cuisine_type": "Italian",
            "description": "Authentic Italian dining with handmade pasta and wood-fired pizzas",
            "address": "123 Main St, Downtown",
            "phone": "(555) 123-4567",
            "price_range": "$$$",
            "image_url": "https://images.unsplash.com/photo-1414235077428-338989a2e8c0"
        },
        {
            "name": "Sakura Sushi",
            "cuisine_type": "Japanese",
            "description": "Fresh sushi and traditional Japanese dishes in an elegant setting",
            "address": "456 Oak Ave, Midtown",
            "phone": "(555) 987-6543",
            "price_range": "$$$$",
            "image_url": "https://images.unsplash.com/photo-1467003909585-2f8a72700288"
        },
        {
            "name": "The Grill House",
            "cuisine_type": "American",
            "description": "Classic American steakhouse with premium cuts and craft cocktails",
            "address": "789 Elm St, Uptown",
            "phone": "(555) 456-7890",
            "price_range": "$$$",
            "image_url": "https://images.unsplash.com/photo-1550367363-ea12860cc124"
        },
        {
            "name": "Taco Libre",
            "cuisine_type": "Mexican",
            "description": "Vibrant Mexican street food with fresh ingredients and bold flavors",
            "address": "321 Pine St, South Side",
            "phone": "(555) 234-5678",
            "price_range": "$$",
            "image_url": "https://images.unsplash.com/photo-1600891964599-f61ba0e24092"
        },
        {
            "name": "Burger Junction",
            "cuisine_type": "American",
            "description": "Gourmet burgers and craft fries in a casual, family-friendly atmosphere",
            "address": "654 Maple Ave, West End",
            "phone": "(555) 345-6789",
            "price_range": "$$",
            "image_url": "https://images.unsplash.com/photo-1502998070258-dc1338445ac2"
        },
        {
            "name": "Ocean's Bounty",
            "cuisine_type": "Seafood",
            "description": "Fresh seafood and coastal cuisine with spectacular harbor views",
            "address": "987 Harbor Dr, Waterfront",
            "phone": "(555) 567-8901",
            "price_range": "$$$$",
            "image_url": "https://images.unsplash.com/photo-1651440204227-a9a5b9d19712"
        }
    ]
    
    for restaurant_data in sample_restaurants:
        restaurant = Restaurant(**restaurant_data)
        restaurant_dict = prepare_for_mongo(restaurant.dict())
        await db.restaurants.insert_one(restaurant_dict)
    
    return {"message": "Sample data initialized successfully"}

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
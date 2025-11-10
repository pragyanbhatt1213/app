from fastapi import FastAPI, APIRouter, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.responses import JSONResponse
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Dict, Optional, Any
import uuid
from datetime import datetime, timezone
import json
import random
import asyncio

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

app = FastAPI()
api_router = APIRouter(prefix="/api")

# Connection manager for WebSocket
class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, WebSocket] = {}
        self.room_players: Dict[str, List[str]] = {}
    
    async def connect(self, websocket: WebSocket, player_id: str):
        await websocket.accept()
        self.active_connections[player_id] = websocket
    
    def disconnect(self, player_id: str):
        if player_id in self.active_connections:
            del self.active_connections[player_id]
    
    async def send_personal_message(self, message: dict, player_id: str):
        if player_id in self.active_connections:
            await self.active_connections[player_id].send_json(message)
    
    async def broadcast_to_room(self, message: dict, room_id: str):
        if room_id in self.room_players:
            for player_id in self.room_players[room_id]:
                if player_id in self.active_connections:
                    try:
                        await self.active_connections[player_id].send_json(message)
                    except:
                        pass

manager = ConnectionManager()

# Game State Storage
game_states: Dict[str, Dict] = {}

# Indian Cities Data (36 tiles)
CITIES_DATA = [
    # Maharashtra (Orange)
    {"id": 0, "name": "Mumbai", "state": "Maharashtra", "baseRent": 200, "cost": 1200, "color": "#FF9500"},
    {"id": 1, "name": "Pune", "state": "Maharashtra", "baseRent": 180, "cost": 1000, "color": "#FF9500"},
    {"id": 2, "name": "Nagpur", "state": "Maharashtra", "baseRent": 150, "cost": 900, "color": "#FF9500"},
    
    # Karnataka (Purple)
    {"id": 3, "name": "Bengaluru", "state": "Karnataka", "baseRent": 220, "cost": 1300, "color": "#9333EA"},
    {"id": 4, "name": "Mysuru", "state": "Karnataka", "baseRent": 160, "cost": 950, "color": "#9333EA"},
    {"id": 5, "name": "Mangaluru", "state": "Karnataka", "baseRent": 140, "cost": 850, "color": "#9333EA"},
    
    # Special: Chest Card
    {"id": 6, "name": "Tech Chest", "type": "chest", "state": "special", "color": "#00FFFF"},
    
    # Tamil Nadu (Green)
    {"id": 7, "name": "Chennai", "state": "Tamil Nadu", "baseRent": 210, "cost": 1250, "color": "#10B981"},
    {"id": 8, "name": "Coimbatore", "state": "Tamil Nadu", "baseRent": 170, "cost": 980, "color": "#10B981"},
    {"id": 9, "name": "Madurai", "state": "Tamil Nadu", "baseRent": 145, "cost": 880, "color": "#10B981"},
    
    # Delhi NCR (Red)
    {"id": 10, "name": "New Delhi", "state": "Delhi", "baseRent": 250, "cost": 1500, "color": "#EF4444"},
    {"id": 11, "name": "Gurugram", "state": "Delhi", "baseRent": 230, "cost": 1400, "color": "#EF4444"},
    {"id": 12, "name": "Noida", "state": "Delhi", "baseRent": 200, "cost": 1200, "color": "#EF4444"},
    
    # Special: Chest Card
    {"id": 13, "name": "Startup Chest", "type": "chest", "state": "special", "color": "#00FFFF"},
    
    # Gujarat (Yellow)
    {"id": 14, "name": "Ahmedabad", "state": "Gujarat", "baseRent": 190, "cost": 1100, "color": "#FBBF24"},
    {"id": 15, "name": "Surat", "state": "Gujarat", "baseRent": 165, "cost": 950, "color": "#FBBF24"},
    {"id": 16, "name": "Vadodara", "state": "Gujarat", "baseRent": 155, "cost": 920, "color": "#FBBF24"},
    
    # West Bengal (Cyan)
    {"id": 17, "name": "Kolkata", "state": "West Bengal", "baseRent": 215, "cost": 1280, "color": "#06B6D4"},
    {"id": 18, "name": "Siliguri", "state": "West Bengal", "baseRent": 130, "cost": 800, "color": "#06B6D4"},
    
    # Special: Bank Space
    {"id": 19, "name": "Reserve Bank", "type": "bank", "state": "special", "color": "#6B7280"},
    
    # Telangana (Blue)
    {"id": 20, "name": "Hyderabad", "state": "Telangana", "baseRent": 225, "cost": 1350, "color": "#3B82F6"},
    {"id": 21, "name": "Warangal", "state": "Telangana", "baseRent": 135, "cost": 820, "color": "#3B82F6"},
    
    # Rajasthan (Pink)
    {"id": 22, "name": "Jaipur", "state": "Rajasthan", "baseRent": 195, "cost": 1150, "color": "#EC4899"},
    {"id": 23, "name": "Udaipur", "state": "Rajasthan", "baseRent": 160, "cost": 940, "color": "#EC4899"},
    {"id": 24, "name": "Jodhpur", "state": "Rajasthan", "baseRent": 150, "cost": 900, "color": "#EC4899"},
    
    # Special: Chest Card
    {"id": 25, "name": "Fortune Chest", "type": "chest", "state": "special", "color": "#00FFFF"},
    
    # Kerala (Teal)
    {"id": 26, "name": "Kochi", "state": "Kerala", "baseRent": 175, "cost": 1020, "color": "#14B8A6"},
    {"id": 27, "name": "Trivandrum", "state": "Kerala", "baseRent": 165, "cost": 960, "color": "#14B8A6"},
    
    # Uttar Pradesh (Indigo)
    {"id": 28, "name": "Lucknow", "state": "Uttar Pradesh", "baseRent": 185, "cost": 1080, "color": "#6366F1"},
    {"id": 29, "name": "Kanpur", "state": "Uttar Pradesh", "baseRent": 155, "cost": 920, "color": "#6366F1"},
    {"id": 30, "name": "Varanasi", "state": "Uttar Pradesh", "baseRent": 145, "cost": 880, "color": "#6366F1"},
    
    # Special: Chest Card
    {"id": 31, "name": "Innovation Chest", "type": "chest", "state": "special", "color": "#00FFFF"},
    
    # Punjab (Amber)
    {"id": 32, "name": "Chandigarh", "state": "Punjab", "baseRent": 170, "cost": 1000, "color": "#F59E0B"},
    {"id": 33, "name": "Amritsar", "state": "Punjab", "baseRent": 160, "cost": 950, "color": "#F59E0B"},
    
    # Goa (Lime)
    {"id": 34, "name": "Panaji", "state": "Goa", "baseRent": 180, "cost": 1050, "color": "#84CC16"},
    
    # Special: Start Position
    {"id": 35, "name": "Start", "type": "start", "state": "special", "color": "#10B981", "bonus": 500}
]

# Chest Cards
CHEST_CARDS = [
    {"type": "bonus", "amount": 500, "message": "Tech Boom! Collect ₹500", "weight": 3},
    {"type": "bonus", "amount": 1000, "message": "Startup Exit! Collect ₹1000", "weight": 2},
    {"type": "penalty", "amount": 300, "message": "Server Crash! Pay ₹300", "weight": 2},
    {"type": "penalty", "amount": 500, "message": "Tax Audit! Pay ₹500", "weight": 2},
    {"type": "move", "steps": 3, "message": "Fast Track! Move 3 spaces ahead", "weight": 2},
    {"type": "steal", "amount": 200, "message": "Competitor Steal! Take ₹200 from another player", "weight": 1}
]

# Models
class PlayerCreate(BaseModel):
    username: str

class Player(BaseModel):
    id: str
    username: str
    wallet: int = 5000
    position: int = 35
    properties: List[int] = []
    loans: int = 0
    isActive: bool = True
    color: str = "#00FFFF"
    is_ai: bool = False

class RoomCreate(BaseModel):
    roomName: str
    maxPlayers: int = 6
    gameMode: str = "multiplayer"

class Room(BaseModel):
    id: str
    name: str
    maxPlayers: int
    players: List[Player]
    status: str = "waiting"
    currentTurn: int = 0
    createdAt: str

class GameState(BaseModel):
    roomId: str
    players: List[Player]
    currentTurn: int
    properties: Dict[int, Dict]
    status: str
    lastAction: Optional[Dict] = None

# API Routes
@api_router.get("/")
async def root():
    return {"message": "Rich-Up Game Server", "version": "1.0.0"}

@api_router.get("/cities")
async def get_cities():
    return {"cities": CITIES_DATA}

@api_router.post("/player/create")
async def create_player(player: PlayerCreate):
    player_id = str(uuid.uuid4())[:8]
    player_colors = ["#00FFFF", "#FF9500", "#10B981", "#EF4444", "#FBBF24", "#EC4899"]
    
    new_player = Player(
        id=player_id,
        username=player.username,
        color=random.choice(player_colors)
    )
    
    await db.players.insert_one(new_player.model_dump())
    return new_player

@api_router.post("/room/create")
async def create_room(room_data: RoomCreate):
    room_id = str(uuid.uuid4())[:8]
    
    new_room = Room(
        id=room_id,
        name=room_data.roomName,
        maxPlayers=room_data.maxPlayers,
        players=[],
        createdAt=datetime.now(timezone.utc).isoformat()
    )
    
    room_dict = new_room.model_dump()
    await db.rooms.insert_one(room_dict)
    
    # Initialize game state
    game_states[room_id] = {
        "roomId": room_id,
        "players": [],
        "currentTurn": 0,
        "properties": {i: {"id": i, "owner": None, "level": 0} for i in range(36) if CITIES_DATA[i].get("type") != "chest" and CITIES_DATA[i].get("type") != "bank" and CITIES_DATA[i].get("type") != "start"},
        "status": "waiting",
        "lastAction": None,
        "gameMode": room_data.gameMode
    }
    
    # Add AI players if mode is vs_ai
    if room_data.gameMode == "vs_ai":
        ai_colors = ["#EF4444", "#10B981", "#FBBF24"]
        for i in range(min(2, room_data.maxPlayers - 1)):
            ai_player = {
                "id": f"ai_{i}",
                "username": f"AI Bot {i+1}",
                "wallet": 5000,
                "position": 35,
                "properties": [],
                "loans": 0,
                "isActive": True,
                "color": ai_colors[i],
                "is_ai": True
            }
            game_states[room_id]["players"].append(ai_player)
            await db.rooms.update_one(
                {"id": room_id},
                {"$push": {"players": ai_player}}
            )
    
    return new_room

@api_router.get("/rooms")
async def get_rooms():
    rooms = await db.rooms.find({"status": "waiting"}, {"_id": 0}).to_list(100)
    return {"rooms": rooms}

@api_router.get("/room/{room_id}")
async def get_room(room_id: str):
    room = await db.rooms.find_one({"id": room_id}, {"_id": 0})
    if not room:
        raise HTTPException(status_code=404, detail="Room not found")
    return room

# AI Turn Handler
async def handle_ai_turn(room_id: str, game_state: Dict, manager: ConnectionManager):
    """Handle AI player's turn automatically"""
    try:
        current_player_idx = game_state["currentTurn"]
        current_player = game_state["players"][current_player_idx]
        
        if not current_player.get("is_ai"):
            return
        
        # AI rolls dice
        await asyncio.sleep(1.5)
        dice1 = random.randint(1, 6)
        dice2 = random.randint(1, 6)
        total = dice1 + dice2
        
        old_position = current_player["position"]
        new_position = (old_position + total) % 36
        current_player["position"] = new_position
        
        if new_position < old_position:
            current_player["wallet"] += 500
        
        tile = CITIES_DATA[new_position]
        
        result = {
            "dice1": dice1,
            "dice2": dice2,
            "total": total,
            "newPosition": new_position,
            "tile": tile,
            "playerId": current_player["id"]
        }
        
        # Handle tile type
        if tile.get("type") == "chest":
            weights = [card["weight"] for card in CHEST_CARDS]
            chest_card = random.choices(CHEST_CARDS, weights=weights)[0]
            result["chestCard"] = chest_card
            
            if chest_card["type"] == "bonus":
                current_player["wallet"] += chest_card["amount"]
            elif chest_card["type"] == "penalty":
                current_player["wallet"] -= chest_card["amount"]
        
        elif tile.get("cost"):
            property_id = tile["id"]
            property_data = game_state["properties"].get(property_id)
            
            if property_data and property_data["owner"]:
                if property_data["owner"] != current_player["id"]:
                    rent = tile["baseRent"] * (1 + property_data["level"])
                    current_player["wallet"] -= rent
                    
                    for p in game_state["players"]:
                        if p["id"] == property_data["owner"]:
                            p["wallet"] += rent
                            break
                    
                    result["action"] = "rent_paid"
                    result["rent"] = rent
            else:
                # AI decides to buy if it has enough money
                if current_player["wallet"] >= tile["cost"]:
                    await asyncio.sleep(1)
                    current_player["wallet"] -= tile["cost"]
                    current_player["properties"].append(property_id)
                    game_state["properties"][property_id]["owner"] = current_player["id"]
                    result["action"] = "ai_purchased"
        
        game_state["lastAction"] = result
        
        await manager.broadcast_to_room({
            "type": "dice_rolled",
            "data": {
                "result": result,
                "gameState": game_state
            }
        }, room_id)
        
        # AI ends turn after a delay
        await asyncio.sleep(2)
        game_state["currentTurn"] = (game_state["currentTurn"] + 1) % len(game_state["players"])
        
        await manager.broadcast_to_room({
            "type": "turn_changed",
            "data": {
                "currentTurn": game_state["currentTurn"],
                "gameState": game_state
            }
        }, room_id)
        
        # Check if next player is also AI
        next_player = game_state["players"][game_state["currentTurn"]]
        if next_player.get("is_ai"):
            await handle_ai_turn(room_id, game_state, manager)
            
    except Exception as e:
        logger.error(f"AI turn error: {str(e)}")

# WebSocket endpoint
@app.websocket("/ws/{room_id}/{player_id}")
async def websocket_endpoint(websocket: WebSocket, room_id: str, player_id: str):
    await manager.connect(websocket, player_id)
    
    # Add player to room
    if room_id not in manager.room_players:
        manager.room_players[room_id] = []
    if player_id not in manager.room_players[room_id]:
        manager.room_players[room_id].append(player_id)
    
    try:
        # Send current game state immediately after connection
        await asyncio.sleep(0.1)  # Small delay to ensure connection is ready
        if room_id in game_states:
            await manager.send_personal_message({
                "type": "game_state",
                "data": game_states[room_id]
            }, player_id)
        
        while True:
            data = await websocket.receive_json()
            action = data.get("action")
            
            if action == "join_room":
                player_data = data.get("player")
                if room_id in game_states:
                    # Check if player already exists
                    existing_player = any(p["id"] == player_data["id"] for p in game_states[room_id]["players"])
                    
                    if not existing_player:
                        # Add player to game state
                        game_states[room_id]["players"].append(player_data)
                        
                        # Update room in DB
                        await db.rooms.update_one(
                            {"id": room_id},
                            {"$push": {"players": player_data}}
                        )
                    
                    # Broadcast updated game state to all players
                    await manager.broadcast_to_room({
                        "type": "player_joined",
                        "data": {
                            "player": player_data,
                            "gameState": game_states[room_id]
                        }
                    }, room_id)
            
            elif action == "start_game":
                if room_id in game_states:
                    game_states[room_id]["status"] = "playing"
                    game_states[room_id]["currentTurn"] = 0
                    
                    await db.rooms.update_one(
                        {"id": room_id},
                        {"$set": {"status": "playing"}}
                    )
                    
                    await manager.broadcast_to_room({
                        "type": "game_started",
                        "data": game_states[room_id]
                    }, room_id)
                    
                    # Check if first player is AI
                    first_player = game_states[room_id]["players"][0]
                    if first_player.get("is_ai"):
                        await asyncio.sleep(2)
                        await handle_ai_turn(room_id, game_states[room_id], manager)
            
            elif action == "roll_dice":
                if room_id in game_states:
                    game_state = game_states[room_id]
                    current_player_idx = game_state["currentTurn"]
                    
                    # Roll dice
                    dice1 = random.randint(1, 6)
                    dice2 = random.randint(1, 6)
                    total = dice1 + dice2
                    
                    # Update player position
                    current_player = game_state["players"][current_player_idx]
                    old_position = current_player["position"]
                    new_position = (old_position + total) % 36
                    current_player["position"] = new_position
                    
                    # Check if passed start
                    if new_position < old_position:
                        current_player["wallet"] += 500
                    
                    # Get tile info
                    tile = CITIES_DATA[new_position]
                    
                    result = {
                        "dice1": dice1,
                        "dice2": dice2,
                        "total": total,
                        "newPosition": new_position,
                        "tile": tile,
                        "playerId": current_player["id"]
                    }
                    
                    # Handle tile type
                    if tile.get("type") == "chest":
                        # Draw chest card
                        weights = [card["weight"] for card in CHEST_CARDS]
                        chest_card = random.choices(CHEST_CARDS, weights=weights)[0]
                        result["chestCard"] = chest_card
                        
                        if chest_card["type"] == "bonus":
                            current_player["wallet"] += chest_card["amount"]
                        elif chest_card["type"] == "penalty":
                            current_player["wallet"] -= chest_card["amount"]
                    
                    elif tile.get("type") == "start":
                        current_player["wallet"] += tile.get("bonus", 500)
                    
                    elif tile.get("cost"):
                        # Property tile
                        property_id = tile["id"]
                        property_data = game_state["properties"].get(property_id)
                        
                        if property_data and property_data["owner"]:
                            # Pay rent to owner
                            if property_data["owner"] != current_player["id"]:
                                rent = tile["baseRent"] * (1 + property_data["level"])
                                current_player["wallet"] -= rent
                                
                                # Find owner and pay them
                                for p in game_state["players"]:
                                    if p["id"] == property_data["owner"]:
                                        p["wallet"] += rent
                                        break
                                
                                result["action"] = "rent_paid"
                                result["rent"] = rent
                        else:
                            # Available for purchase
                            result["action"] = "purchase_available"
                    
                    game_state["lastAction"] = result
                    
                    await manager.broadcast_to_room({
                        "type": "dice_rolled",
                        "data": {
                            "result": result,
                            "gameState": game_state
                        }
                    }, room_id)
            
            elif action == "purchase_property":
                if room_id in game_states:
                    game_state = game_states[room_id]
                    property_id = data.get("propertyId")
                    player_idx = game_state["currentTurn"]
                    current_player = game_state["players"][player_idx]
                    
                    tile = CITIES_DATA[property_id]
                    cost = tile.get("cost", 0)
                    
                    if current_player["wallet"] >= cost:
                        current_player["wallet"] -= cost
                        current_player["properties"].append(property_id)
                        game_state["properties"][property_id]["owner"] = current_player["id"]
                        
                        await manager.broadcast_to_room({
                            "type": "property_purchased",
                            "data": {
                                "propertyId": property_id,
                                "playerId": current_player["id"],
                                "gameState": game_state
                            }
                        }, room_id)
                    else:
                        await manager.send_personal_message({
                            "type": "error",
                            "message": "Insufficient funds"
                        }, player_id)
            
            elif action == "upgrade_property":
                if room_id in game_states:
                    game_state = game_states[room_id]
                    property_id = data.get("propertyId")
                    player_idx = game_state["currentTurn"]
                    current_player = game_state["players"][player_idx]
                    
                    if game_state["properties"][property_id]["owner"] == current_player["id"]:
                        upgrade_cost = 300
                        if current_player["wallet"] >= upgrade_cost:
                            current_player["wallet"] -= upgrade_cost
                            game_state["properties"][property_id]["level"] += 1
                            
                            await manager.broadcast_to_room({
                                "type": "property_upgraded",
                                "data": {
                                    "propertyId": property_id,
                                    "level": game_state["properties"][property_id]["level"],
                                    "gameState": game_state
                                }
                            }, room_id)
            
            elif action == "end_turn":
                if room_id in game_states:
                    game_state = game_states[room_id]
                    game_state["currentTurn"] = (game_state["currentTurn"] + 1) % len(game_state["players"])
                    
                    await manager.broadcast_to_room({
                        "type": "turn_changed",
                        "data": {
                            "currentTurn": game_state["currentTurn"],
                            "gameState": game_state
                        }
                    }, room_id)
                    
                    # Check if next player is AI and trigger AI turn
                    next_player = game_state["players"][game_state["currentTurn"]]
                    if next_player.get("is_ai"):
                        await asyncio.sleep(2)
                        await handle_ai_turn(room_id, game_state, manager)
            
            elif action == "take_loan":
                if room_id in game_states:
                    game_state = game_states[room_id]
                    player_idx = game_state["currentTurn"]
                    current_player = game_state["players"][player_idx]
                    
                    if current_player["loans"] < 3:
                        loan_amount = 1000
                        current_player["wallet"] += loan_amount
                        current_player["loans"] += 1
                        
                        await manager.broadcast_to_room({
                            "type": "loan_taken",
                            "data": {
                                "playerId": current_player["id"],
                                "amount": loan_amount,
                                "gameState": game_state
                            }
                        }, room_id)
    
    except WebSocketDisconnect:
        manager.disconnect(player_id)
        if room_id in manager.room_players:
            manager.room_players[room_id].remove(player_id)
        
        await manager.broadcast_to_room({
            "type": "player_disconnected",
            "data": {"playerId": player_id}
        }, room_id)

app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
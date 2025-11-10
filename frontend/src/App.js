import { useState, useEffect, useRef } from 'react';
import './App.css';
import axios from 'axios';
import { Toaster, toast } from 'sonner';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;
const WS_URL = BACKEND_URL.replace('https://', 'wss://').replace('http://', 'ws://');

function App() {
  const [screen, setScreen] = useState('landing');
  const [username, setUsername] = useState('');
  const [player, setPlayer] = useState(null);
  const [rooms, setRooms] = useState([]);
  const [currentRoom, setCurrentRoom] = useState(null);
  const [gameState, setGameState] = useState(null);
  const [cities, setCities] = useState([]);
  const [diceRolling, setDiceRolling] = useState(false);
  const [diceResult, setDiceResult] = useState({ dice1: 1, dice2: 1 });
  const [showChestCard, setShowChestCard] = useState(false);
  const [chestCard, setChestCard] = useState(null);
  const [showPropertyModal, setShowPropertyModal] = useState(false);
  const [propertyToBuy, setPropertyToBuy] = useState(null);
  const [selectedProperty, setSelectedProperty] = useState(null);
  const [roomName, setRoomName] = useState('');
  const [gameMode, setGameMode] = useState('multiplayer');
  const [isRolling, setIsRolling] = useState(false);
  
  const ws = useRef(null);

  useEffect(() => {
    fetchCities();
  }, []);

  const fetchCities = async () => {
    try {
      const response = await axios.get(`${API}/cities`);
      setCities(response.data.cities);
    } catch (error) {
      console.error('Error fetching cities:', error);
    }
  };

  const fetchRooms = async () => {
    try {
      const response = await axios.get(`${API}/rooms`);
      setRooms(response.data.rooms);
    } catch (error) {
      console.error('Error fetching rooms:', error);
    }
  };

  const createPlayer = async () => {
    if (!username.trim()) {
      toast.error('Please enter a username');
      return;
    }
    
    try {
      const response = await axios.post(`${API}/player/create`, { username });
      setPlayer(response.data);
      setScreen('lobby');
      fetchRooms();
      toast.success(`Welcome, ${username}!`);
    } catch (error) {
      toast.error('Error creating player');
    }
  };

  const createRoom = async () => {
    if (!roomName.trim()) {
      toast.error('Please enter a room name');
      return;
    }
    
    try {
      const response = await axios.post(`${API}/room/create`, { 
        roomName: roomName,
        maxPlayers: 6,
        gameMode: gameMode
      });
      joinRoom(response.data);
      toast.success('Room created!');
    } catch (error) {
      toast.error('Error creating room');
    }
  };

  const joinRoom = async (room) => {
    // Fetch fresh room data
    try {
      const freshRoom = await axios.get(`${API}/room/${room.id}`);
      setCurrentRoom(freshRoom.data);
    } catch (error) {
      console.error('Error fetching room:', error);
      setCurrentRoom(room);
    }
    
    setScreen('waiting');
    
    // Connect WebSocket
    ws.current = new WebSocket(`${WS_URL}/ws/${room.id}/${player.id}`);
    
    ws.current.onopen = () => {
      console.log('WebSocket connected');
      ws.current.send(JSON.stringify({
        action: 'join_room',
        player: player
      }));
    };
    
    ws.current.onmessage = (event) => {
      const message = JSON.parse(event.data);
      handleWebSocketMessage(message);
    };
    
    ws.current.onerror = (error) => {
      console.error('WebSocket error:', error);
      toast.error('Connection error');
    };
    
    ws.current.onclose = () => {
      console.log('WebSocket disconnected');
    };
  };

  const handleWebSocketMessage = (message) => {
    console.log('WS Message:', message.type, message.data);
    switch (message.type) {
      case 'game_state':
        setGameState(message.data);
        console.log('Game state updated:', message.data.players?.length, 'players');
        break;
      
      case 'player_joined':
        setGameState(message.data.gameState);
        toast.success(`${message.data.player.username} joined!`);
        break;
      
      case 'game_started':
        setGameState(message.data);
        setScreen('game');
        toast.success('Game started!');
        break;
      
      case 'dice_rolled':
        const { result, gameState: newState } = message.data;
        setGameState(newState);
        setDiceResult({ dice1: result.dice1, dice2: result.dice2 });
        setDiceRolling(false);
        
        // Check if this was an AI move
        const rollingPlayer = newState.players.find(p => p.id === result.playerId);
        if (rollingPlayer?.is_ai) {
          toast.info(`${rollingPlayer.username} rolled ${result.dice1} + ${result.dice2}`);
        }
        
        if (result.chestCard) {
          setChestCard(result.chestCard);
          setShowChestCard(true);
        }
        
        if (result.action === 'purchase_available') {
          setPropertyToBuy(result.tile);
          setShowPropertyModal(true);
        } else if (result.action === 'rent_paid') {
          const payerName = rollingPlayer?.username || 'Player';
          toast.info(`${payerName} paid ₹${result.rent} rent`);
        } else if (result.action === 'ai_purchased') {
          toast.success(`${rollingPlayer.username} purchased ${result.tile.name}!`);
        }
        break;
      
      case 'property_purchased':
        setGameState(message.data.gameState);
        setShowPropertyModal(false);
        toast.success('Property purchased!');
        break;
      
      case 'property_upgraded':
        setGameState(message.data.gameState);
        toast.success('Property upgraded!');
        break;
      
      case 'turn_changed':
        setGameState(message.data.gameState);
        break;
      
      case 'loan_taken':
        setGameState(message.data.gameState);
        toast.success(`Loan of ₹${message.data.amount} taken`);
        break;
      
      case 'error':
        toast.error(message.message);
        break;
      
      default:
        break;
    }
  };

  const startGame = () => {
    if (ws.current && ws.current.readyState === WebSocket.OPEN) {
      ws.current.send(JSON.stringify({ action: 'start_game' }));
    }
  };

  const rollDice = () => {
    if (ws.current && ws.current.readyState === WebSocket.OPEN) {
      setDiceRolling(true);
      setIsRolling(true);
      
      // Show rolling animation for 1.5 seconds
      let rollInterval = setInterval(() => {
        setDiceResult({
          dice1: Math.floor(Math.random() * 6) + 1,
          dice2: Math.floor(Math.random() * 6) + 1
        });
      }, 100);
      
      setTimeout(() => {
        clearInterval(rollInterval);
        setIsRolling(false);
      }, 1500);
      
      ws.current.send(JSON.stringify({ action: 'roll_dice' }));
    }
  };

  const purchaseProperty = () => {
    if (ws.current && ws.current.readyState === WebSocket.OPEN && propertyToBuy) {
      ws.current.send(JSON.stringify({ 
        action: 'purchase_property',
        propertyId: propertyToBuy.id
      }));
    }
  };

  const upgradeProperty = (propertyId) => {
    if (ws.current && ws.current.readyState === WebSocket.OPEN) {
      ws.current.send(JSON.stringify({ 
        action: 'upgrade_property',
        propertyId: propertyId
      }));
    }
  };

  const endTurn = () => {
    if (ws.current && ws.current.readyState === WebSocket.OPEN) {
      ws.current.send(JSON.stringify({ action: 'end_turn' }));
    }
  };

  const takeLoan = () => {
    if (ws.current && ws.current.readyState === WebSocket.OPEN) {
      ws.current.send(JSON.stringify({ action: 'take_loan' }));
    }
  };

  const isMyTurn = () => {
    if (!gameState || !player) return false;
    const currentPlayer = gameState.players[gameState.currentTurn];
    return currentPlayer && currentPlayer.id === player.id;
  };

  const getCurrentPlayer = () => {
    if (!gameState) return null;
    return gameState.players[gameState.currentTurn];
  };

  const getMyPlayer = () => {
    if (!gameState || !player) return null;
    return gameState.players.find(p => p.id === player.id);
  };

  // Landing Screen
  if (screen === 'landing') {
    return (
      <div className="app-container">
        <div className="landing-screen">
          <div className="logo-container">
            <h1 className="game-title" data-testid="game-title">RICH-UP</h1>
            <p className="game-subtitle">Conquer India, Build Your Empire</p>
          </div>
          
          <div className="input-container">
            <input
              type="text"
              placeholder="Enter your name"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              onKeyPress={(e) => e.key === 'Enter' && createPlayer()}
              className="username-input"
              data-testid="username-input"
            />
            <button 
              onClick={createPlayer} 
              className="start-button"
              data-testid="create-player-btn"
            >
              Start Playing
            </button>
          </div>
          
          <div className="features">
            <div className="feature-item">
              <div className="feature-icon">🎲</div>
              <p>Turn-based Strategy</p>
            </div>
            <div className="feature-item">
              <div className="feature-icon">🏙️</div>
              <p>36 Indian Cities</p>
            </div>
            <div className="feature-item">
              <div className="feature-icon">👥</div>
              <p>Multiplayer Action</p>
            </div>
          </div>
        </div>
        <Toaster position="top-right" theme="dark" richColors />
      </div>
    );
  }

  // Lobby Screen
  if (screen === 'lobby') {
    return (
      <div className="app-container">
        <div className="lobby-screen">
          <div className="lobby-header">
            <h2 className="lobby-title" data-testid="lobby-title">Game Lobby</h2>
            <p className="player-name">Welcome, {player.username}</p>
          </div>
          
          <div className="lobby-actions">
            <div className="create-room-section">
              <input
                type="text"
                placeholder="Room name"
                value={roomName}
                onChange={(e) => setRoomName(e.target.value)}
                className="room-input"
                data-testid="room-name-input"
              />
              <select 
                value={gameMode} 
                onChange={(e) => setGameMode(e.target.value)}
                className="mode-select"
                data-testid="game-mode-select"
              >
                <option value="multiplayer">Multiplayer</option>
                <option value="vs_ai">VS AI</option>
              </select>
              <button 
                onClick={createRoom} 
                className="create-room-btn"
                data-testid="create-room-btn"
              >
                Create Room
              </button>
            </div>
            
            <button 
              onClick={fetchRooms} 
              className="refresh-btn"
              data-testid="refresh-rooms-btn"
            >
              Refresh Rooms
            </button>
          </div>
          
          <div className="rooms-list">
            <h3>Available Rooms</h3>
            {rooms.length === 0 ? (
              <p className="no-rooms">No rooms available. Create one!</p>
            ) : (
              rooms.map(room => (
                <div key={room.id} className="room-card" data-testid={`room-${room.id}`}>
                  <div className="room-info">
                    <h4>{room.name}</h4>
                    <p>{room.players.length} / {room.maxPlayers} players</p>
                  </div>
                  <button 
                    onClick={() => joinRoom(room)} 
                    className="join-btn"
                    data-testid={`join-room-${room.id}-btn`}
                  >
                    Join
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
        <Toaster position="top-right" theme="dark" richColors />
      </div>
    );
  }

  // Waiting Room Screen
  if (screen === 'waiting') {
    return (
      <div className="app-container">
        <div className="waiting-screen">
          <h2 className="waiting-title" data-testid="waiting-title">Waiting Room: {currentRoom?.name}</h2>
          
          <div className="players-grid">
            {gameState?.players.map((p, idx) => (
              <div key={p.id} className="player-card" data-testid={`player-card-${p.id}`}>
                <div className="player-avatar" style={{ backgroundColor: p.color }}>
                  {p.username[0].toUpperCase()}
                </div>
                <p className="player-card-name">
                  {p.username}
                  {p.is_ai && <span className="ai-badge">🤖 AI</span>}
                </p>
              </div>
            ))}
          </div>
          
          <div className="waiting-info">
            <p>{gameState?.players.length || 0} / {currentRoom?.maxPlayers} players</p>
            {gameState?.gameMode !== 'vs_ai' && (
              <p className="waiting-hint">Waiting for more players...</p>
            )}
            {gameState?.gameMode === 'vs_ai' && (
              <p className="waiting-hint">Ready to play against AI!</p>
            )}
          </div>
          
          {gameState?.players.length >= 1 && (
            <button 
              onClick={startGame} 
              className="start-game-btn"
              data-testid="start-game-btn"
            >
              Start Game
            </button>
          )}
        </div>
        <Toaster position="top-right" theme="dark" richColors />
      </div>
    );
  }

  // Game Screen
  if (screen === 'game' && gameState) {
    const myPlayer = getMyPlayer();
    const currentTurnPlayer = getCurrentPlayer();
    
    return (
      <div className="app-container game-container">
        {/* Game Board */}
        <div className="game-board" data-testid="game-board">
          <svg viewBox="0 0 800 800" className="board-svg">
            {/* Board Background */}
            <rect x="50" y="50" width="700" height="700" fill="#0f0f10" stroke="#00FFFF" strokeWidth="2" rx="10" />
            
            {/* Draw tiles in a square path */}
            {cities.map((city, idx) => {
              const angle = (idx / 36) * 2 * Math.PI;
              const radius = 280;
              const x = 400 + radius * Math.cos(angle - Math.PI / 2);
              const y = 400 + radius * Math.sin(angle - Math.PI / 2);
              
              const propertyData = gameState.properties[city.id];
              const hasOwner = propertyData && propertyData.owner;
              const ownerColor = hasOwner 
                ? gameState.players.find(p => p.id === propertyData.owner)?.color 
                : 'transparent';
              
              return (
                <g key={city.id}>
                  <circle
                    cx={x}
                    cy={y}
                    r="18"
                    fill={hasOwner ? ownerColor : city.color}
                    stroke="#ffffff"
                    strokeWidth="2"
                    opacity={hasOwner ? "0.9" : "0.6"}
                    className="tile"
                    onClick={() => setSelectedProperty(city)}
                    style={{ cursor: 'pointer' }}
                    data-testid={`tile-${city.id}`}
                  />
                  <text
                    x={x}
                    y={y + 5}
                    textAnchor="middle"
                    fill="white"
                    fontSize="12"
                    fontWeight="bold"
                    pointerEvents="none"
                  >
                    {city.id}
                  </text>
                  
                  {/* Draw players on this tile */}
                  {gameState.players.map((p, pidx) => {
                    if (p.position === city.id) {
                      const offsetX = (pidx - gameState.players.length / 2) * 8;
                      return (
                        <circle
                          key={p.id}
                          cx={x + offsetX}
                          cy={y - 30}
                          r="6"
                          fill={p.color}
                          stroke="white"
                          strokeWidth="1.5"
                          data-testid={`player-position-${p.id}`}
                        />
                      );
                    }
                    return null;
                  })}
                </g>
              );
            })}
            
            {/* Center dice area */}
            <g>
              <rect x="320" y="320" width="160" height="160" fill="#1a1a1b" stroke="#00FFFF" strokeWidth="2" rx="8" />
              
              {/* Dice 1 */}
              <rect 
                x="340" 
                y="350" 
                width="50" 
                height="50" 
                fill="#ffffff" 
                rx="4"
                className={isRolling ? 'dice-rolling' : ''}
              />
              <text x="365" y="385" textAnchor="middle" fontSize="28" fontWeight="bold" fill="#000">
                {diceResult.dice1}
              </text>
              
              {/* Dice 2 */}
              <rect 
                x="410" 
                y="350" 
                width="50" 
                height="50" 
                fill="#ffffff" 
                rx="4"
                className={isRolling ? 'dice-rolling' : ''}
              />
              <text x="435" y="385" textAnchor="middle" fontSize="28" fontWeight="bold" fill="#000">
                {diceResult.dice2}
              </text>
              
              <text x="400" y="430" textAnchor="middle" fontSize="14" fill="#00FFFF">
                {isRolling ? 'Rolling...' : `Total: ${diceResult.dice1 + diceResult.dice2}`}
              </text>
            </g>
          </svg>
        </div>
        
        {/* Right Sidebar */}
        <div className="game-sidebar">
          {/* Current Turn */}
          <div className="turn-indicator" data-testid="turn-indicator">
            <h3>Current Turn</h3>
            <div className="current-player">
              <div className="player-avatar-small" style={{ backgroundColor: currentTurnPlayer?.color }}>
                {currentTurnPlayer?.username[0].toUpperCase()}
              </div>
              <span>{currentTurnPlayer?.username}</span>
            </div>
            {isMyTurn() && <p className="your-turn">Your Turn!</p>}
          </div>
          
          {/* Player Stats */}
          {myPlayer && (
            <div className="player-stats" data-testid="player-stats">
              <h3>Your Stats</h3>
              <div className="stat-item">
                <span>Wallet:</span>
                <span className="stat-value">₹{myPlayer.wallet}</span>
              </div>
              <div className="stat-item">
                <span>Properties:</span>
                <span className="stat-value">{myPlayer.properties.length}</span>
              </div>
              <div className="stat-item">
                <span>Loans:</span>
                <span className="stat-value">{myPlayer.loans}</span>
              </div>
            </div>
          )}
          
          {/* Actions */}
          <div className="game-actions">
            {isMyTurn() && (
              <>
                <button 
                  onClick={rollDice} 
                  disabled={diceRolling}
                  className="action-btn roll-btn"
                  data-testid="roll-dice-btn"
                >
                  {diceRolling ? 'Rolling...' : 'Roll Dice'}
                </button>
                <button 
                  onClick={endTurn} 
                  className="action-btn end-turn-btn"
                  data-testid="end-turn-btn"
                >
                  End Turn
                </button>
                <button 
                  onClick={takeLoan} 
                  className="action-btn loan-btn"
                  disabled={myPlayer?.loans >= 3}
                  data-testid="take-loan-btn"
                >
                  Take Loan (₹1000)
                </button>
              </>
            )}
          </div>
          
          {/* All Players */}
          <div className="all-players">
            <h3>Players</h3>
            {gameState.players.map(p => (
              <div key={p.id} className="player-item" data-testid={`player-item-${p.id}`}>
                <div className="player-avatar-tiny" style={{ backgroundColor: p.color }}>
                  {p.username[0].toUpperCase()}
                </div>
                <div className="player-details">
                  <span className="player-name-small">
                    {p.username} {p.is_ai && '🤖'}
                  </span>
                  <span className="player-wallet-small">₹{p.wallet}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
        
        {/* Property Modal */}
        {showPropertyModal && propertyToBuy && (
          <div className="modal-overlay" data-testid="property-modal">
            <div className="modal">
              <h3>Purchase Property</h3>
              <div className="property-details">
                <h4 style={{ color: propertyToBuy.color }}>{propertyToBuy.name}</h4>
                <p>State: {propertyToBuy.state}</p>
                <p className="property-cost">Cost: ₹{propertyToBuy.cost}</p>
                <p>Base Rent: ₹{propertyToBuy.baseRent}</p>
              </div>
              <div className="modal-actions">
                <button 
                  onClick={purchaseProperty} 
                  className="modal-btn buy-btn"
                  data-testid="buy-property-btn"
                >
                  Buy
                </button>
                <button 
                  onClick={() => setShowPropertyModal(false)} 
                  className="modal-btn cancel-btn"
                  data-testid="decline-property-btn"
                >
                  Decline
                </button>
              </div>
            </div>
          </div>
        )}
        
        {/* Chest Card Modal */}
        {showChestCard && chestCard && (
          <div className="modal-overlay" data-testid="chest-modal">
            <div className="modal chest-modal">
              <h3>🎁 Chest Card</h3>
              <p className="chest-message">{chestCard.message}</p>
              {chestCard.amount && (
                <p className="chest-amount" style={{ color: chestCard.type === 'bonus' ? '#10B981' : '#EF4444' }}>
                  {chestCard.type === 'bonus' ? '+' : '-'}₹{chestCard.amount}
                </p>
              )}
              <button 
                onClick={() => setShowChestCard(false)} 
                className="modal-btn close-btn"
                data-testid="close-chest-btn"
              >
                Close
              </button>
            </div>
          </div>
        )}
        
        {/* Property Info Modal */}
        {selectedProperty && (
          <div className="modal-overlay" onClick={() => setSelectedProperty(null)}>
            <div className="modal" onClick={(e) => e.stopPropagation()} data-testid="property-info-modal">
              <h3 style={{ color: selectedProperty.color }}>{selectedProperty.name}</h3>
              {selectedProperty.type ? (
                <p>Special Tile: {selectedProperty.type}</p>
              ) : (
                <>
                  <p>State: {selectedProperty.state}</p>
                  <p>Cost: ₹{selectedProperty.cost}</p>
                  <p>Base Rent: ₹{selectedProperty.baseRent}</p>
                  
                  {gameState.properties[selectedProperty.id]?.owner && (
                    <div className="property-owner-info">
                      <p>Owner: {gameState.players.find(p => p.id === gameState.properties[selectedProperty.id].owner)?.username}</p>
                      <p>Level: {gameState.properties[selectedProperty.id].level}</p>
                      
                      {gameState.properties[selectedProperty.id].owner === myPlayer?.id && isMyTurn() && (
                        <button 
                          onClick={() => {
                            upgradeProperty(selectedProperty.id);
                            setSelectedProperty(null);
                          }} 
                          className="modal-btn upgrade-btn"
                          data-testid="upgrade-property-btn"
                        >
                          Upgrade (₹300)
                        </button>
                      )}
                    </div>
                  )}
                </>
              )}
              <button 
                onClick={() => setSelectedProperty(null)} 
                className="modal-btn close-btn"
                data-testid="close-property-info-btn"
              >
                Close
              </button>
            </div>
          </div>
        )}
        
        <Toaster position="top-right" theme="dark" richColors />
      </div>
    );
  }

  return <div>Loading...</div>;
}

export default App;
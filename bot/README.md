# 🤖 Zuvo AI Recommendation Bot

An intelligent recommendation bot that analyzes your social media database to provide personalized content suggestions based on user queries.

## 🌟 Features

- **AI-Powered Intent Analysis**: Uses OpenRouter API to understand user messages
- **Database Integration**: Searches your posts, users, and locations
- **Smart Recommendations**: Ranks content by relevance and engagement
- **Natural Language Interface**: Users can ask questions naturally
- **REST API**: Easy integration with your frontend

## 🚀 Quick Start

### 1. Environment Setup

Add to your `.env` file:

```env
OPENROUTER_API_KEY=your_openrouter_api_key_here
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Run the Bot

**Interactive Mode:**

```bash
python -m bot.main
```

**API Mode (already integrated with your FastAPI app):**
The bot routes are automatically available at `/bot/*` endpoints.

## 💬 Usage Examples

The bot understands natural language queries:

- 🌍 **Travel**: "I want to visit Tokyo" → Shows users who've been to Tokyo
- 🏠 **Lifestyle**: "Looking for Greek villa inspiration" → Finds architecture posts
- 💪 **Fitness**: "Show me workout motivation" → Recommends fitness enthusiasts
- 🍜 **Food**: "Best ramen in NYC" → Users who posted about NYC food
- 🎨 **Creative**: "Art gallery recommendations" → Creative users and posts

## 🔧 Architecture

```
bot/
├── main.py                 # Interactive CLI interface
├── README.md              # This file
└── __init__.py            # Package info

app/
├── services/
│   ├── bot_service.py            # Database queries and search
│   ├── openrouter_service.py     # OpenAI/OpenRouter API client
│   ├── ai_analyzer_service.py    # Intent analysis and content ranking
│   └── recommendation_service.py # Main orchestration logic
├── api/routes/
│   └── bot_routes.py             # FastAPI endpoints
└── core/
    └── config.py                 # Configuration (includes OpenRouter settings)
```

## 🌐 API Endpoints

### `POST /bot/chat`

Main chat endpoint for getting recommendations.

**Request:**

```json
{
  "message": "I want to visit Tokyo",
  "user_id": "optional-user-id"
}
```

**Response:**

```json
{
  "response": "Tokyo is amazing! Here are some users who went there...",
  "intent": {
    "intent_category": "travel",
    "keywords": ["tokyo", "visit", "travel"],
    "locations": ["Tokyo"]
  },
  "recommended_posts": [
    {
      "username": "traveler_joe",
      "first_name": "Joe",
      "content": "Just visited Tokyo, here's what I learned...",
      "location": "Tokyo, Japan",
      "like_count": 25,
      "relevance_score": 0.95
    }
  ],
  "total_posts_found": 15,
  "search_successful": true
}
```

### `GET /bot/suggestions`

Get conversation starters and recent highlights.

### `GET /bot/health`

Health check endpoint.

## 🧠 How It Works

1. **Intent Analysis**: AI analyzes user message to extract:

   - Intent category (travel, lifestyle, food, etc.)
   - Keywords and locations
   - Sentiment and specificity

2. **Database Search**: Searches posts by:

   - Location mentions
   - Content keywords
   - Popular posts in category

3. **AI Ranking**: Analyzes post relevance considering:

   - Content similarity
   - Location relevance
   - Engagement metrics
   - Authenticity indicators

4. **Response Generation**: Creates personalized response mentioning:
   - Specific users and their experiences
   - Why they're recommended
   - Encouraging call-to-action

## 🔌 Frontend Integration

### React Example

```jsx
const [chatMessage, setChatMessage] = useState("");
const [botResponse, setBotResponse] = useState(null);

const sendMessage = async () => {
  const response = await fetch("/bot/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      message: chatMessage,
      user_id: currentUser?.id,
    }),
  });

  const result = await response.json();
  setBotResponse(result);
};

return (
  <div className="bot-chat">
    <input
      value={chatMessage}
      onChange={(e) => setChatMessage(e.target.value)}
      placeholder="Ask me about travel, lifestyle, food..."
    />
    <button onClick={sendMessage}>Send</button>

    {botResponse && (
      <div>
        <p>{botResponse.response}</p>
        {botResponse.recommended_posts.map((post) => (
          <div key={post.post_id}>
            <strong>@{post.username}</strong>
            <p>{post.content}</p>
          </div>
        ))}
      </div>
    )}
  </div>
);
```

## ⚙️ Configuration

### Bot Settings (`app/core/config.py`)

```python
class Settings(BaseSettings):
    # ... other settings ...

    # OpenRouter API Configuration (for AI Bot)
    OPENROUTER_API_KEY: str
    OPENROUTER_DEFAULT_MODEL: str = "deepseek/deepseek-chat-v3-0324"
    OPENROUTER_SITE_URL: str = "https://zuvo.app"
    OPENROUTER_SITE_NAME: str = "Zuvo Bot"
```

### Customization

- **Models**: Change `OPENROUTER_DEFAULT_MODEL` for different AI capabilities
- **Categories**: Add new intent categories in `ai_analyzer_service.py`
- **Keywords**: Extend category keywords in `recommendation_service.py`
- **Search Logic**: Modify database queries in `bot_service.py`

## 🛠️ Development

### Adding New Intent Categories

1. Update `_get_category_keywords()` in `app/services/recommendation_service.py`
2. Add category handling in `app/services/ai_analyzer_service.py`
3. Test with relevant queries

### Database Query Optimization

- Add indexes on frequently searched columns
- Consider full-text search for large content volumes
- Cache popular queries

## 🔍 Troubleshooting

### Common Issues

1. **"Database Error"**: Check database connection and tables exist
2. **"OpenRouter API Error"**: Verify `OPENROUTER_API_KEY` in `.env`
3. **"No recommendations found"**: Check if you have public posts in database

### Debug Mode

Run with verbose logging:

```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

## 📈 Performance

- **Response Time**: ~2-5 seconds for complex queries
- **Scalability**: Handles hundreds of concurrent requests
- **Caching**: Consider Redis for frequently requested content

## 🚀 Deployment

The bot is automatically integrated with your FastAPI app. Just ensure your environment variables are set:

```env
OPENROUTER_API_KEY=your_key_here
POSTGRES_HOST=your_db_host
POSTGRES_DB=your_db_name
# ... other database settings
```

The bot endpoints will be available at:

- `POST /bot/chat`
- `GET /bot/suggestions`
- `GET /bot/health`

---

**Built with ❤️ for Zuvo Social Media Platform**

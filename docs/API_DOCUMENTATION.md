# Fluid Orbit API Documentation

> **Version:** 1.0.0  
> **Base URL:** `http://localhost:8000`  
> **Last Updated:** January 2026

---

## Table of Contents

1. [Overview](#overview)
2. [Authentication](#authentication)
3. [API Endpoints](#api-endpoints)
   - [Auth Routes](#auth-routes)
   - [Query Routes](#query-routes)
   - [History Routes](#history-routes)
   - [Saved Products Routes](#saved-products-routes)
   - [Inventory Routes](#inventory-routes)
4. [Data Models](#data-models)
5. [Error Handling](#error-handling)

---

## Overview

Fluid Orbit is an AI-powered product research and recommendation engine that uses **vector similarity search** for product discovery. The API provides endpoints for:

- **User Authentication** (Email/Password + Google OAuth)
- **Natural Language Product Queries** (with streaming support)
- **Query History Management**
- **Product Wishlist/Saved Products**
- **Inventory Scraping Management**

### Tech Stack
- **Backend:** FastAPI (Python 3.11+)
- **Database:** SQLite/PostgreSQL (SQLAlchemy ORM)
- **Vector DB:** Qdrant (for semantic similarity search)
- **LLM:** Gemini (primary) / OpenAI / Ollama (fallback) - for response generation only
- **Embeddings:** SentenceTransformers (`all-MiniLM-L6-v2`)
- **Cache/Rate Limiting:** Redis

### Search Pipeline (Simplified)
1. **User Query** → Parse intent (category, budget, features)
2. **Embed Query** → Generate 384-dim vector using local model
3. **Vector Search** → Find similar products in Qdrant with filters
4. **Score & Rank** → Apply scoring algorithm (price, rating, relevance)
5. **LLM Summary** → Generate brief response (optional)

---

## Authentication

All protected endpoints require a Bearer token in the `Authorization` header:

```
Authorization: Bearer <access_token>
```

### Token Flow

1. Obtain tokens via `/auth/signup`, `/auth/login`, or `/auth/google/callback`
2. Access token expires in 30 minutes (configurable)
3. Refresh token is stored as HTTP-only cookie (7 days)
4. Use `/auth/refresh` to get a new access token

---

## API Endpoints

### Auth Routes

**Prefix:** `/auth`

---

#### POST `/auth/signup`

Register a new user with email and password.

**Request Body:**
```json
{
  "email": "user@example.com",
  "password": "securepassword123"
}
```

**Response (201 Created):**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "expires_in": 1800
}
```

**Errors:**
- `400`: Email already registered

---

#### POST `/auth/login`

Login with email and password.

**Request Body:**
```json
{
  "email": "user@example.com",
  "password": "securepassword123"
}
```

**Response (200 OK):**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "expires_in": 1800
}
```

**Errors:**
- `401`: Invalid credentials

---

#### GET `/auth/google/login`

Initiate Google OAuth flow. Redirects to Google's consent screen.

**Response:** Redirect to Google OAuth

---

#### GET `/auth/google/callback`

Handle Google OAuth callback. Automatically creates user if not exists.

**Query Parameters:**
- `code`: Authorization code from Google

**Response:** Redirects to frontend with tokens

---

#### POST `/auth/refresh`

Refresh the access token using the refresh token cookie.

**Response (200 OK):**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "expires_in": 1800
}
```

---

#### GET `/auth/me`

Get current user profile. **Requires authentication.**

**Response (200 OK):**
```json
{
  "id": "uuid",
  "email": "user@example.com",
  "name": "John Doe",
  "avatar_url": "https://...",
  "created_at": "2026-01-15T10:30:00Z"
}
```

---

#### PUT `/auth/me`

Update current user profile. **Requires authentication.**

**Request Body:**
```json
{
  "name": "Updated Name",
  "email": "newemail@example.com"
}
```

---

#### POST `/auth/logout`

Logout and clear refresh token cookie.

---

### Query Routes

**Prefix:** `/query`

---

#### POST `/query`

Process a natural language product query (non-streaming).

**Requires authentication.**

**Request Body:**
```json
{
  "query": "best wireless earbuds under $100",
  "max_results": 5,
  "offset": 0,
  "history": [
    {"role": "user", "content": "previous message"},
    {"role": "assistant", "content": "previous response"}
  ]
}
```

**Response (200 OK):**
```json
{
  "query": "best wireless earbuds under $100",
  "parsed_intent": {
    "category": "earbuds",
    "budget_min": null,
    "budget_max": 100.0,
    "features": ["wireless"],
    "brand_preferences": [],
    "use_case": null,
    "query_type": "best_product"
  },
  "recommendations": [
    {
      "product": {
        "id": "product-id",
        "title": "Sony WF-1000XM5",
        "description": "Premium wireless earbuds...",
        "price": 279.99,
        "rating": 4.7,
        "review_count": 2500,
        "image_url": "https://...",
        "affiliate_url": "https://...",
        "source": "Amazon"
      },
      "rank": 1,
      "pros": ["Excellent noise cancellation", "Premium sound quality"],
      "cons": ["High price point"],
      "pick_type": "best"
    }
  ],
  "summary": "Based on your requirements, I recommend...",
  "data_source": "indexed",
  "confidence_level": "high",
  "disclaimer": null,
  "response_time_ms": 1250
}
```

---

#### POST `/query/stream`

Stream product recommendations with Server-Sent Events (SSE).

**Supports guest access.**

**Request Body:** Same as `/query`

**Response:** `text/event-stream`

**SSE Event Types:**

1. **status** - Progress updates
   ```
   event: status
   data: Searching options...
   ```

2. **clarification** - When more info is needed (fashion queries)
   ```
   event: clarification
   data: {"message": "I need more details...", "widgets": [...]}
   ```

3. **products** - Product results
   ```
   event: products
   data: [{"id": "...", "title": "...", ...}]
   ```

4. **scraped_count** - Total products found
   ```
   event: scraped_count
   data: 45
   ```

5. **token** - Streaming LLM response chunks
   ```
   event: token
   data: {"text": "Based on your search..."}
   ```

6. **done** - Stream complete
   ```
   event: done
   data: [DONE]
   ```

---

#### GET `/query/health`

Health check for query service.

**Response (200 OK):**
```json
{
  "status": "healthy",
  "service": "query"
}
```

---

### History Routes

**Prefix:** `/history`

---

#### GET `/history`

Get the current user's query history. **Requires authentication.**

**Query Parameters:**
- `page` (default: 1): Page number
- `per_page` (default: 20, max: 100): Items per page

**Response (200 OK):**
```json
{
  "queries": [
    {
      "id": "uuid",
      "query_text": "best wireless earbuds",
      "response_summary": "Found 5 products...",
      "source_type": "indexed",
      "created_at": "2026-01-15T10:30:00Z"
    }
  ],
  "total": 50,
  "page": 1,
  "per_page": 20
}
```

---

#### DELETE `/history/{query_id}`

Delete a query from history. **Requires authentication.**

**Response (200 OK):**
```json
{
  "message": "Query deleted successfully"
}
```

---

#### GET `/history/chat-sessions`

Get stored chat sessions. **Requires authentication.**

---

#### POST `/history/chat-sessions`

Save a chat session. **Requires authentication.**

**Request Body:**
```json
{
  "session": {
    "id": "session-uuid",
    "timestamp": "2026-01-15T10:30:00Z",
    "messages": [
      {"role": "user", "content": "...", "timestamp": "..."},
      {"role": "ai", "content": "...", "products": [...]}
    ],
    "preview": "First message preview..."
  }
}
```

---

#### DELETE `/history/chat-sessions/{session_id}`

Delete a chat session. **Requires authentication.**

---

### Saved Products Routes

**Prefix:** `/saved-products`

---

#### GET `/saved-products`

Get all saved products (wishlist). **Requires authentication.**

**Response (200 OK):**
```json
{
  "products": [
    {
      "id": "uuid",
      "product_id": "original-product-id",
      "title": "Product Title",
      "description": "Product description...",
      "price": 99.99,
      "currency": "USD",
      "rating": 4.5,
      "review_count": 1200,
      "image_url": "https://...",
      "affiliate_url": "https://...",
      "source": "Amazon",
      "category": "earbuds",
      "brand": "Sony",
      "notes": "User notes...",
      "saved_at": "2026-01-15T10:30:00Z"
    }
  ],
  "total": 10
}
```

---

#### POST `/saved-products`

Save a product to wishlist. **Requires authentication.**

**Request Body:**
```json
{
  "product_id": "original-product-id",
  "title": "Product Title",
  "description": "Product description...",
  "price": 99.99,
  "currency": "USD",
  "rating": 4.5,
  "review_count": 1200,
  "image_url": "https://...",
  "affiliate_url": "https://...",
  "source": "Amazon",
  "category": "earbuds",
  "brand": "Sony",
  "notes": "My notes"
}
```

**Response (201 Created):** Returns saved product object.

**Errors:**
- `409`: Product already saved

---

#### GET `/saved-products/{product_id}`

Get a specific saved product. **Requires authentication.**

---

#### PUT `/saved-products/{product_id}`

Update a saved product (e.g., notes). **Requires authentication.**

---

#### DELETE `/saved-products/{product_id}`

Remove a product from wishlist. **Requires authentication.**

---

### Inventory Routes

**Prefix:** `/inventory`

---

#### POST `/inventory/scrape`

Trigger a full inventory scrape of all 35+ fashion retailers.

**Request Body:**
```json
{
  "queries": ["trending fashion", "popular clothing"],
  "async_mode": true
}
```

**Response (200 OK):**
```json
{
  "message": "Inventory scrape started in background",
  "status": "started",
  "job_id": "inventory_scrape_1234567890"
}
```

**Errors:**
- `409`: A scrape is already in progress

---

#### GET `/inventory/status`

Get current inventory scraping status.

**Response (200 OK):**
```json
{
  "is_scraping": false,
  "current_scrape": null,
  "last_scrape": {
    "started_at": "2026-01-15T10:00:00Z",
    "completed_at": "2026-01-15T10:15:00Z",
    "duration_seconds": 900,
    "total_retailers": 35,
    "successful_retailers": 32,
    "failed_retailers": 3,
    "total_products_scraped": 1500,
    "total_products_indexed": 1450,
    "success_rate": "91.4%"
  }
}
```

---

#### GET `/inventory/stats`

Get inventory database statistics.

**Response (200 OK):**
```json
{
  "sqlite_count": 5000,
  "qdrant_count": 4800,
  "sources": {
    "H&M": 250,
    "ASOS": 300,
    "Nordstrom": 180
  }
}
```

---

## Data Models

### ParsedIntent

Intent extracted from natural language query.

| Field | Type | Description |
|-------|------|-------------|
| category | string? | Product category (earbuds, laptops, etc.) |
| budget_min | float? | Minimum budget constraint |
| budget_max | float? | Maximum budget constraint |
| features | string[] | Desired features (wireless, noise cancelling) |
| brand_preferences | string[] | Preferred brands |
| use_case | string? | Use case (gaming, travel, work) |
| query_type | string? | Query classification (best_product, deep_dive, etc.) |

### Query Types

| Type | Description |
|------|-------------|
| `best_product` | User wants the top recommendation |
| `deep_dive` | User wants detailed info about specific product |
| `multiple_listing` | User wants to see multiple options |
| `spec_lookup` | User wants specific specifications |
| `review_based` | User wants review/opinion information |
| `general` | Unclassified query |

### Product Scores

Products are scored transparently:

| Score | Weight | Description |
|-------|--------|-------------|
| price | 30% | Normalized vs budget & category median |
| rating | 25% | 0-5 rating normalized to 0-100 |
| review_volume | 15% | Log-scaled review count |
| spec_match | 30% | Keyword/requirement matching |

---

## Error Handling

### Standard Error Response

```json
{
  "detail": "Error message describing what went wrong"
}
```

### HTTP Status Codes

| Code | Description |
|------|-------------|
| 200 | Success |
| 201 | Created |
| 400 | Bad Request (validation errors) |
| 401 | Unauthorized (invalid/missing token) |
| 403 | Forbidden |
| 404 | Not Found |
| 409 | Conflict (duplicate resource) |
| 429 | Too Many Requests (rate limited) |
| 500 | Internal Server Error |

### Rate Limiting

- **Per minute:** 20 requests (configurable)
- **Per day:** 200 requests (configurable)

Rate limit headers:
```
X-RateLimit-Limit: 20
X-RateLimit-Remaining: 15
X-RateLimit-Reset: 1706789400
```

---

## WebSocket / SSE Notes

The `/query/stream` endpoint uses Server-Sent Events (SSE) for real-time streaming:

1. Connect via POST request with `Accept: text/event-stream`
2. Receive events in format: `event: <type>\ndata: <json>\n\n`
3. Connection closes after `event: done`

**Example JavaScript Client:**

```javascript
const response = await fetch('/query/stream', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
    'Authorization': `Bearer ${token}`
  },
  body: JSON.stringify({ query: 'best laptops under $1000' })
});

const reader = response.body.getReader();
const decoder = new TextDecoder();

while (true) {
  const { value, done } = await reader.read();
  if (done) break;
  
  const chunk = decoder.decode(value);
  // Parse SSE events from chunk
  console.log(chunk);
}
```

---

## Environment Variables

Key configuration options (set in `.env`):

| Variable | Description | Default |
|----------|-------------|---------|
| DATABASE_URL | SQLite/PostgreSQL connection | sqlite:///./shopgpt.db |
| REDIS_URL | Redis for caching | redis://localhost:6379 |
| QDRANT_PATH | Local Qdrant storage | ./qdrant_data |
| GEMINI_API_KEY | Google Gemini API key | - |
| OPENAI_API_KEY | OpenAI API key (fallback) | - |
| GOOGLE_CLIENT_ID | Google OAuth client ID | - |
| GOOGLE_CLIENT_SECRET | Google OAuth secret | - |
| SERPAPI_KEY | SerpAPI key for Google Shopping | - |
| JWT_SECRET | Secret for JWT tokens | dev-secret-* |
| RATE_LIMIT_PER_MINUTE | Requests per minute | 20 |
| RATE_LIMIT_PER_DAY | Requests per day | 200 |

---

## Interactive API Documentation

FastAPI provides auto-generated documentation:

- **Swagger UI:** `http://localhost:8000/docs`
- **ReDoc:** `http://localhost:8000/redoc`
- **OpenAPI Schema:** `http://localhost:8000/openapi.json`

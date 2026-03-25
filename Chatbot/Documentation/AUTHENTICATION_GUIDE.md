# AirAware Authentication System - Token Flow & Implementation Guide

## Overview

The AirAware API uses **JWT (JSON Web Tokens)** for authentication with a dual-token system:
- **Access Token**: Short-lived (60 minutes default) for authenticating API requests
- **Refresh Token**: Long-lived (7 days default) for obtaining new access tokens without re-login

## Token Flow Diagram

```
┌─────────────┐
│   Client    │
└──────┬──────┘
       │
       │ 1. POST /auth/register or /auth/login
       │    {email, password}
       ▼
┌─────────────┐
│   API       │ ← Validates credentials, hashes password (bcrypt)
└──────┬──────┘
       │
       │ 2. Returns tokens + user info
       │    {access_token, refresh_token, expires_in, user}
       ▼
┌─────────────┐
│   Client    │ ← Stores tokens (localStorage/secure cookie)
└──────┬──────┘
       │
       │ 3. Authenticated Request
       │    GET /users/{user_id}
       │    Header: Authorization: Bearer <access_token>
       ▼
┌─────────────┐
│   API       │ ← Validates JWT signature & expiration
│             │ ← Extracts user_id from token (sub claim)
│             │ ← Verifies path user_id matches token user_id
└──────┬──────┘
       │
       │ 4. Returns protected resource
       ▼
┌─────────────┐
│   Client    │
└─────────────┘

When access token expires:

┌─────────────┐
│   Client    │
└──────┬──────┘
       │
       │ 5. POST /auth/refresh
       │    {refresh_token}
       ▼
┌─────────────┐
│   API       │ ← Validates refresh token
│             │ ← Issues new access_token + refresh_token
└──────┬──────┘
       │
       │ 6. Returns new tokens
       ▼
┌─────────────┐
│   Client    │ ← Updates stored tokens
└─────────────┘
```

---

## Authentication Endpoints

### 1. **POST /auth/register**
Create a new user account.

**Request:**
```json
{
  "email": "user@example.com",
  "password": "SecurePassword123!",
  "name": "John Doe"
}
```

**Response (201 Created):**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "expires_in": 3600,
  "user": {
    "user_id": "user_abc12345",
    "email": "user@example.com",
    "name": "John Doe",
    "created_at": "2026-03-11T10:30:00Z",
    "updated_at": "2026-03-11T10:30:00Z"
  }
}
```

**Backend Flow:**
1. Checks if email already exists in Cosmos DB
2. Generates unique `user_id` (format: `user_{8-char-hex}`)
3. Hashes password using bcrypt
4. Creates user document in `users` container
5. Generates access + refresh tokens
6. Returns tokens and user info

---

### 2. **POST /auth/login**
Authenticate existing user.

**Request:**
```json
{
  "email": "user@example.com",
  "password": "SecurePassword123!"
}
```

**Response (200 OK):**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "expires_in": 3600,
  "user": {
    "user_id": "user_abc12345",
    "email": "user@example.com",
    "name": "John Doe",
    "created_at": "2026-03-11T10:30:00Z",
    "updated_at": "2026-03-11T10:30:00Z"
  }
}
```

**Backend Flow:**
1. Queries Cosmos DB for user by email
2. Verifies password hash using bcrypt
3. Generates new access + refresh tokens
4. Returns tokens and user info

---

### 3. **POST /auth/refresh**
Refresh expired access token.

**Request:**
```json
{
  "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
}
```

**Response (200 OK):**
Same as login response (new tokens + user info)

**Backend Flow:**
1. Decodes and validates refresh token
2. Verifies token type is "refresh"
3. Extracts `user_id` from token
4. Generates new access + refresh tokens
5. Returns new tokens and user info

---

### 4. **GET /auth/me**
Get current authenticated user info.

**Request:**
```http
GET /auth/me
Authorization: Bearer <access_token>
```

**Response (200 OK):**
```json
{
  "user_id": "user_abc12345",
  "email": "user@example.com",
  "name": "John Doe"
}
```

**Backend Flow:**
1. Validates access token from Authorization header
2. Extracts `user_id` from token
3. Fetches user from Cosmos DB
4. Returns user info

---

## JWT Token Structure

### Access Token Claims
```json
{
  "sub": "user_abc12345",      // Subject: user_id
  "email": "user@example.com", // User's email
  "exp": 1731070800,           // Expiration timestamp (60 min from now)
  "iat": 1731067200            // Issued at timestamp
}
```

### Refresh Token Claims
```json
{
  "sub": "user_abc12345",      // Subject: user_id
  "email": "user@example.com", // User's email
  "type": "refresh",           // Token type marker
  "exp": 1731672000,           // Expiration timestamp (7 days from now)
  "iat": 1731067200            // Issued at timestamp
}
```

**Security Notes:**
- Tokens are signed with `JWT_SECRET` (HS256 algorithm)
- Access tokens cannot be used as refresh tokens (type validation)
- Refresh tokens cannot be used for API authentication (type validation)
- All timestamps are UTC

---

## Protected Endpoints

All endpoints under `/users/{user_id}/...` require authentication and user verification.

### Authorization Header
```http
Authorization: Bearer <access_token>
```

### Path-User Matching
The API automatically verifies that the `user_id` in the URL path matches the authenticated user's ID from the token.

**Example:**
```http
GET /users/user_abc12345/sessions
Authorization: Bearer <token with sub="user_abc12345">
```
✅ **Allowed** - Token user_id matches path user_id

```http
GET /users/user_xyz99999/sessions
Authorization: Bearer <token with sub="user_abc12345">
```
❌ **403 Forbidden** - Token user_id does NOT match path user_id

### Protected Endpoints List
- `GET /users/{user_id}` - Get user profile
- `GET /users/{user_id}/conditions` - Get health conditions
- `POST /users/{user_id}/conditions` - Add health condition
- `POST /users/{user_id}/conditions/allergies` - Add allergy
- `GET /users/{user_id}/sessions` - List chat sessions
- `GET /users/{user_id}/sessions/{session_id}` - Get session
- `POST /users/{user_id}/sessions` - Create session
- `PATCH /users/{user_id}/sessions/{session_id}` - Update session
- `POST /users/{user_id}/sessions/{session_id}/messages` - Append message
- `DELETE /users/{user_id}/sessions/{session_id}` - Delete session
- `POST /users/{user_id}/images` - Upload image
- `GET /users/{user_id}/context` - Get unified context

---

## Client Implementation Guide

### 1. Initial Login/Registration

```javascript
// Register new user
async function register(email, password, name) {
  const response = await fetch('http://localhost:8001/auth/register', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password, name })
  });
  
  if (response.ok) {
    const data = await response.json();
    // Store tokens securely
    localStorage.setItem('access_token', data.access_token);
    localStorage.setItem('refresh_token', data.refresh_token);
    localStorage.setItem('user', JSON.stringify(data.user));
    return data.user;
  }
  throw new Error('Registration failed');
}

// Login existing user
async function login(email, password) {
  const response = await fetch('http://localhost:8001/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password })
  });
  
  if (response.ok) {
    const data = await response.json();
    localStorage.setItem('access_token', data.access_token);
    localStorage.setItem('refresh_token', data.refresh_token);
    localStorage.setItem('user', JSON.stringify(data.user));
    return data.user;
  }
  throw new Error('Login failed');
}
```

### 2. Making Authenticated Requests

```javascript
async function makeAuthRequest(url, options = {}) {
  const accessToken = localStorage.getItem('access_token');
  
  const response = await fetch(url, {
    ...options,
    headers: {
      ...options.headers,
      'Authorization': `Bearer ${accessToken}`
    }
  });
  
  // Handle expired token
  if (response.status === 401) {
    // Try to refresh token
    const newToken = await refreshAccessToken();
    if (newToken) {
      // Retry request with new token
      return fetch(url, {
        ...options,
        headers: {
          ...options.headers,
          'Authorization': `Bearer ${newToken}`
        }
      });
    } else {
      // Refresh failed, redirect to login
      window.location.href = '/login';
    }
  }
  
  return response;
}

// Example usage
async function getUserSessions(userId) {
  const response = await makeAuthRequest(
    `http://localhost:8001/users/${userId}/sessions`
  );
  return response.json();
}
```

### 3. Token Refresh

```javascript
async function refreshAccessToken() {
  const refreshToken = localStorage.getItem('refresh_token');
  
  try {
    const response = await fetch('http://localhost:8001/auth/refresh', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refreshToken })
    });
    
    if (response.ok) {
      const data = await response.json();
      localStorage.setItem('access_token', data.access_token);
      localStorage.setItem('refresh_token', data.refresh_token);
      return data.access_token;
    }
  } catch (error) {
    console.error('Token refresh failed:', error);
  }
  
  // Refresh failed, clear tokens
  localStorage.removeItem('access_token');
  localStorage.removeItem('refresh_token');
  localStorage.removeItem('user');
  return null;
}
```

### 4. Logout

```javascript
function logout() {
  localStorage.removeItem('access_token');
  localStorage.removeItem('refresh_token');
  localStorage.removeItem('user');
  window.location.href = '/login';
}
```

---

## Security Features

### Password Security
- Passwords hashed using **bcrypt** (industry standard)
- Minimum 8 characters enforced
- Plain passwords never stored in database

### Token Security
- **Short-lived access tokens** (60 min) limit exposure window
- **Refresh tokens** allow seamless re-authentication
- Tokens signed with secret key (HS256 algorithm)
- Token type validation prevents misuse

### Request Security
- **Path-user matching** prevents unauthorized access to other users' data
- **CORS enabled** with credential support
- All tokens validated on every protected request

### Database Security
- Passwords stored as bcrypt hashes
- User documents partitioned by `user_id`
- Cross-partition queries only when necessary

---

## Configuration

Environment variables (`.env`):

```env
# JWT Configuration
JWT_SECRET=airaware-dev-secret-change-in-production
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
REFRESH_TOKEN_EXPIRE_DAYS=7

# Cosmos DB
COSMOS_URI=https://airaware-team1-cosmos.documents.azure.com:443/
COSMOS_KEY=your-cosmos-key
COSMOS_DB_NAME=airaware-db
```

**Production Security:**
- Change `JWT_SECRET` to a strong random value
- Use HTTPS only
- Consider shorter access token lifetimes
- Implement rate limiting on auth endpoints
- Consider adding refresh token rotation

---

## Testing Authentication

### Test Flow in Swagger UI

1. **Register a user:**
   - Open `http://localhost:8001/docs`
   - POST `/auth/register`
   - Try it out with email, password, name
   - Copy the `access_token` from response

2. **Authorize Swagger:**
   - Click "Authorize" button (top right)
   - Enter: `Bearer <your_access_token>`
   - Click "Authorize"

3. **Test protected endpoint:**
   - GET `/users/{user_id}` (use your user_id from register)
   - Should return your user profile

4. **Test token refresh:**
   - Wait for token to expire OR manually test refresh
   - POST `/auth/refresh` with your `refresh_token`
   - Get new tokens

### Test with cURL

```bash
# Register
curl -X POST http://localhost:8001/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"password123","name":"Test User"}'

# Login
curl -X POST http://localhost:8001/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"password123"}'

# Get user (protected)
curl -X GET http://localhost:8001/users/user_abc12345 \
  -H "Authorization: Bearer <access_token>"

# Refresh token
curl -X POST http://localhost:8001/auth/refresh \
  -H "Content-Type: application/json" \
  -d '{"refresh_token":"<refresh_token>"}'
```

---

## Error Handling

### Common Error Responses

**400 Bad Request - Email already exists:**
```json
{
  "detail": "Email already registered"
}
```

**401 Unauthorized - Invalid credentials:**
```json
{
  "detail": "Invalid email or password"
}
```

**401 Unauthorized - Invalid/expired token:**
```json
{
  "detail": "Invalid token"
}
```

**403 Forbidden - User mismatch:**
```json
{
  "detail": "Access denied: user_id does not match authenticated user"
}
```

**404 Not Found - User not found:**
```json
{
  "detail": "User not found"
}
```

---

## Summary

The authentication system provides:
- ✅ Secure user registration and login
- ✅ JWT-based stateless authentication
- ✅ Dual-token system (access + refresh)
- ✅ Automatic user verification on protected routes
- ✅ Bcrypt password hashing
- ✅ Token refresh mechanism
- ✅ Complete API protection with path-user matching

All protected endpoints now require valid authentication and automatically verify the user has access to the requested resources.

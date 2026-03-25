# Frontend Authorization Guide

## Overview

This guide explains how frontend applications should authenticate and authorize API requests to the AirAware backend. The system uses **JWT (JSON Web Tokens)** with a dual-token approach for secure, stateless authentication.

## Token Types

| Token Type | Lifetime | Purpose |
|------------|----------|---------|
| **Access Token** | 60 minutes | Used for authenticating API requests |
| **Refresh Token** | 7 days | Used to obtain new access tokens without re-login |

---

## Authorization Flow

```
┌─────────────────────────────────────────────────────────────┐
│                    FRONTEND AUTHORIZATION FLOW               │
└─────────────────────────────────────────────────────────────┘

1. User Login/Register
   ↓
2. Receive Tokens (access_token + refresh_token)
   ↓
3. Store Tokens (localStorage/sessionStorage)
   ↓
4. Make API Request with Authorization Header
   │   Authorization: Bearer <access_token>
   ↓
5. API Validates Token & Returns Data
   ↓
6. When Token Expires (401 response)
   ↓
7. Use Refresh Token to Get New Access Token
   ↓
8. Retry Original Request with New Token
```

---

## Step 1: Initial Authentication

### Login Existing User

**Endpoint:** `POST /auth/login`

```javascript
async function login(email, password) {
  const response = await fetch('http://localhost:8001/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password })
  });
  
  if (!response.ok) {
    throw new Error('Login failed');
  }
  
  const data = await response.json();
  return data;
}
```

### Register New User

**Endpoint:** `POST /auth/register`

```javascript
async function register(email, password, name) {
  const response = await fetch('http://localhost:8001/auth/register', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password, name })
  });
  
  if (!response.ok) {
    throw new Error('Registration failed');
  }
  
  const data = await response.json();
  return data;
}
```

### Response Format

Both endpoints return the same structure:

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

---

## Step 2: Token Storage

Store tokens securely after successful authentication:

```javascript
function storeTokens(authResponse) {
  localStorage.setItem('access_token', authResponse.access_token);
  localStorage.setItem('refresh_token', authResponse.refresh_token);
  localStorage.setItem('user', JSON.stringify(authResponse.user));
}

// Usage
const data = await login(email, password);
storeTokens(data);
```

### Storage Options

| Method | Pros | Cons |
|--------|------|------|
| **localStorage** | Persists across sessions | Vulnerable to XSS |
| **sessionStorage** | Cleared on tab close | Doesn't persist |
| **httpOnly Cookie** | Most secure | Requires backend setup |

For this implementation, `localStorage` is recommended for simplicity.

---

## Step 3: Making Authenticated Requests

### Basic Pattern

Include the `Authorization` header with the Bearer token in every API request:

```javascript
async function getUserSessions(userId) {
  const accessToken = localStorage.getItem('access_token');
  
  const response = await fetch(`http://localhost:8001/users/${userId}/sessions`, {
    method: 'GET',
    headers: {
      'Authorization': `Bearer ${accessToken}`,
      'Content-Type': 'application/json'
    }
  });
  
  if (!response.ok) {
    throw new Error('Failed to fetch sessions');
  }
  
  return response.json();
}
```

### Authorization Header Format

```
Authorization: Bearer <access_token>
```

**Important:** 
- Must include the word "Bearer" followed by a space
- Then the actual token value
- No quotes around the token

---

## Step 4: Token Refresh (Automatic)

Access tokens expire after 60 minutes. Implement automatic token refresh:

```javascript
async function refreshAccessToken() {
  const refreshToken = localStorage.getItem('refresh_token');
  
  if (!refreshToken) {
    return null;
  }
  
  try {
    const response = await fetch('http://localhost:8001/auth/refresh', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refreshToken })
    });
    
    if (response.ok) {
      const data = await response.json();
      // Store new tokens
      localStorage.setItem('access_token', data.access_token);
      localStorage.setItem('refresh_token', data.refresh_token);
      return data.access_token;
    }
  } catch (error) {
    console.error('Token refresh failed:', error);
  }
  
  // Refresh failed, clear tokens
  clearTokens();
  return null;
}

function clearTokens() {
  localStorage.removeItem('access_token');
  localStorage.removeItem('refresh_token');
  localStorage.removeItem('user');
}
```

---

## Step 5: Complete API Wrapper with Auto-Refresh

Combine everything into a reusable API wrapper:

```javascript
async function makeAuthRequest(url, options = {}) {
  const accessToken = localStorage.getItem('access_token');
  
  // First attempt with current token
  let response = await fetch(url, {
    ...options,
    headers: {
      ...options.headers,
      'Authorization': `Bearer ${accessToken}`,
      'Content-Type': 'application/json'
    }
  });
  
  // If unauthorized, try to refresh token
  if (response.status === 401) {
    const newToken = await refreshAccessToken();
    
    if (newToken) {
      // Retry with new token
      response = await fetch(url, {
        ...options,
        headers: {
          ...options.headers,
          'Authorization': `Bearer ${newToken}`,
          'Content-Type': 'application/json'
        }
      });
    } else {
      // Refresh failed, redirect to login
      window.location.href = '/login';
      throw new Error('Authentication failed');
    }
  }
  
  return response;
}
```

### Usage Examples

```javascript
// GET request
async function getSessions(userId) {
  const response = await makeAuthRequest(
    `http://localhost:8001/users/${userId}/sessions`
  );
  return response.json();
}

// POST request
async function createSession(userId, sessionData) {
  const response = await makeAuthRequest(
    `http://localhost:8001/users/${userId}/sessions`,
    {
      method: 'POST',
      body: JSON.stringify(sessionData)
    }
  );
  return response.json();
}

// DELETE request
async function deleteSession(userId, sessionId) {
  const response = await makeAuthRequest(
    `http://localhost:8001/users/${userId}/sessions/${sessionId}`,
    {
      method: 'DELETE'
    }
  );
  return response.ok;
}
```

---

## Step 6: Logout

Clear all stored tokens and redirect:

```javascript
function logout() {
  localStorage.removeItem('access_token');
  localStorage.removeItem('refresh_token');
  localStorage.removeItem('user');
  window.location.href = '/login';
}
```

---

## Protected Endpoints

All of these endpoints require the `Authorization: Bearer <token>` header:

### User Endpoints
- `GET /users/{user_id}` - Get user profile
- `GET /users/{user_id}/context` - Get unified context

### Health Conditions
- `GET /users/{user_id}/conditions` - List conditions
- `POST /users/{user_id}/conditions` - Add condition
- `POST /users/{user_id}/conditions/allergies` - Add allergy

### Chat Sessions
- `GET /users/{user_id}/sessions` - List all sessions
- `GET /users/{user_id}/sessions/{session_id}` - Get specific session
- `POST /users/{user_id}/sessions` - Create new session
- `PATCH /users/{user_id}/sessions/{session_id}` - Update session
- `POST /users/{user_id}/sessions/{session_id}/messages` - Add message
- `DELETE /users/{user_id}/sessions/{session_id}` - Delete session

### Images
- `POST /users/{user_id}/images` - Upload image

---

## Security Features

### User Verification
The backend automatically verifies that the `user_id` in the URL matches the authenticated user from the token:

✅ **Allowed:**
```javascript
// Token has user_id: "user_abc12345"
GET /users/user_abc12345/sessions
```

❌ **Forbidden (403):**
```javascript
// Token has user_id: "user_abc12345"
GET /users/user_xyz99999/sessions  // Trying to access another user's data
```

### Token Claims
Each access token contains:
- `sub`: User ID
- `email`: User's email
- `exp`: Expiration timestamp
- `iat`: Issued at timestamp

---

## Error Handling

### Common HTTP Status Codes

| Status | Meaning | Action |
|--------|---------|--------|
| **401 Unauthorized** | Token expired or invalid | Refresh token or redirect to login |
| **403 Forbidden** | User ID mismatch | Clear tokens and redirect to login |
| **404 Not Found** | Resource doesn't exist | Show error message |
| **400 Bad Request** | Invalid request data | Show validation error |

### Error Response Format

```json
{
  "detail": "Error message here"
}
```

### Common Error Messages

**Invalid Credentials:**
```json
{
  "detail": "Invalid email or password"
}
```

**Token Expired:**
```json
{
  "detail": "Invalid token"
}
```

**User Mismatch:**
```json
{
  "detail": "Access denied: user_id does not match authenticated user"
}
```

**Email Already Exists:**
```json
{
  "detail": "Email already registered"
}
```

---

## Complete Example: React Component

```javascript
import { useState, useEffect } from 'react';

// Auth Context/Hook
export function useAuth() {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    // Check if user is logged in
    const storedUser = localStorage.getItem('user');
    if (storedUser) {
      setUser(JSON.parse(storedUser));
    }
    setLoading(false);
  }, []);

  const login = async (email, password) => {
    const response = await fetch('http://localhost:8001/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password })
    });

    if (!response.ok) {
      throw new Error('Login failed');
    }

    const data = await response.json();
    localStorage.setItem('access_token', data.access_token);
    localStorage.setItem('refresh_token', data.refresh_token);
    localStorage.setItem('user', JSON.stringify(data.user));
    setUser(data.user);
    return data.user;
  };

  const logout = () => {
    localStorage.removeItem('access_token');
    localStorage.removeItem('refresh_token');
    localStorage.removeItem('user');
    setUser(null);
  };

  return { user, login, logout, loading };
}

// Example Component
function SessionsList() {
  const { user } = useAuth();
  const [sessions, setSessions] = useState([]);

  useEffect(() => {
    if (user) {
      fetchSessions();
    }
  }, [user]);

  const fetchSessions = async () => {
    const response = await makeAuthRequest(
      `http://localhost:8001/users/${user.user_id}/sessions`
    );
    const data = await response.json();
    setSessions(data);
  };

  return (
    <div>
      <h2>Your Sessions</h2>
      {sessions.map(session => (
        <div key={session.session_id}>
          <h3>{session.title}</h3>
          <p>{session.summary}</p>
        </div>
      ))}
    </div>
  );
}
```

---

## Testing Authorization

### Using Browser Console

```javascript
// 1. Login
const loginData = await fetch('http://localhost:8001/auth/login', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ 
    email: 'test@example.com', 
    password: 'password123' 
  })
}).then(r => r.json());

// 2. Store tokens
localStorage.setItem('access_token', loginData.access_token);
localStorage.setItem('refresh_token', loginData.refresh_token);

// 3. Make authenticated request
const sessions = await fetch(
  `http://localhost:8001/users/${loginData.user.user_id}/sessions`,
  {
    headers: { 
      'Authorization': `Bearer ${loginData.access_token}` 
    }
  }
).then(r => r.json());

console.log(sessions);
```

### Using cURL

```bash
# Login
curl -X POST http://localhost:8001/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"password123"}'

# Use token from response
curl -X GET http://localhost:8001/users/user_abc12345/sessions \
  -H "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
```

---

## Best Practices

### ✅ Do's

- Always include `Authorization: Bearer <token>` header for protected endpoints
- Implement automatic token refresh before displaying errors to users
- Clear tokens on logout
- Store user info alongside tokens for easy access
- Handle 401/403 errors gracefully
- Use the wrapper function to avoid duplicating auth logic

### ❌ Don'ts

- Don't store tokens in plain text on the server
- Don't expose tokens in URLs or query parameters
- Don't forget to clear tokens on logout
- Don't share tokens between users
- Don't use refresh tokens as access tokens (they have different purposes)
- Don't hardcode the `user_id` - always get it from the stored user object

---

## Troubleshooting

### "Invalid token" Error
- Check if token has expired (60 min for access, 7 days for refresh)
- Verify token is being sent in correct format: `Bearer <token>`
- Ensure there are no extra spaces or quotes around the token

### "403 Forbidden" Error
- Verify the `user_id` in the URL matches the authenticated user
- Check if you're trying to access another user's resources

### "401 Unauthorized" on All Requests
- Token may be expired - try refreshing
- Check if token is stored correctly in localStorage
- Verify the token is being included in the Authorization header

### Token Refresh Not Working
- Check if refresh token has expired (7 days)
- Verify refresh token is valid and not corrupted
- If refresh fails, user needs to login again

---

## Additional Resources

- Full Authentication Guide: See `docs/AUTHENTICATION_GUIDE.md`
- API Documentation: Visit `http://localhost:8001/docs` (Swagger UI)
- Backend Source: `cosmosDB/auth_utils.py` and `cosmosDB/routers/`

---

## Summary

To authorize frontend API requests:

1. **Login/Register** → Get access_token and refresh_token
2. **Store tokens** → Save in localStorage
3. **Include header** → `Authorization: Bearer <access_token>` on all requests
4. **Auto-refresh** → When 401 received, use refresh_token to get new access_token
5. **Logout** → Clear all stored tokens

The dual-token system provides both security (short-lived access tokens) and convenience (automatic refresh without re-login).

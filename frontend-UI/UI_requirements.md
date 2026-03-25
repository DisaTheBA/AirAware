UI Requirements (Streamlit Frontend)

Since I am responsible for developing the Streamlit UI, I will need the following data and API endpoints from the backend services.

The frontend will use these endpoints to display air quality information, generate charts, and support the Ask AirAware AI assistant.

1. Current air quality data

The UI needs an endpoint that returns latest measurements per city.
Required fields:

-city
-pollutant parameter (PM2.5, PM10, NO2)
-value
-unit
-timestamp

Used for:
-current air quality dashboard
-status indicators (Good / Moderate / High)

Example endpoint:
GET /api/latest?city=Zagreb

2. Historical data for charts

The UI needs time-series data (last 7 days) for each pollutant.

Fields needed:
-city
-parameter
-date
-value

Used for:
-Trend charts (last 7 days)
-Average calculations
-Comparison between cities

Example endpoint:

GET /api/trend?city=Zagreb&parameter=PM25&days=7




3. Ask AirAware (AI Chat Panel)

Endpoint for the chat-like panel.
Endpoint for history messages
       -Displaying previous conversations
       -Loading chat history in the UI

Example:
POST /api/ai/chat

Input:
-user question

Output:

-answer based on curated metrics.




4. Store user data / preferences

The system should store user-specific data such as:

-plant allergy feedback
-plant image

5. User Registration and Profile Storage

The UI includes a basic user profile section, therefore the backend should support storing user information when a user registers.

Required endpoint
POST /api/users/register
Input
-username
-email
-password

Output
-user_id
-username

Used for
-storing registered users
-linking chat history to a specific user
-storing user preferences in the future
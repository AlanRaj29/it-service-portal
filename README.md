# IT Service Portal (FastAPI + MySQL + AI Assistant)

A full-stack IT Service Management (ITSM) web application with **Login**, **My Incidents**, **My Problems**, **My Change (with File Upload)**, and an **AI Assistant** returning structured JSON responses.

## Tech Stack
- **Backend:** Python, FastAPI, Uvicorn, JWT Authentication
- **Database:** MySQL (with SQLite fallback for instant local testing)
- **Frontend:** HTML, CSS, JavaScript
- **AI:** Google Gemini API (Free tier)

## How to Run
1. Activate virtual environment:
   ```powershell
   .\venv\Scripts\activate
   ```
2. Start the server:
   ```powershell
   uvicorn backend.main:app --reload
   ```
3. Open in browser:
   - App: http://127.0.0.1:8000
   - Default Login: `admin` / `admin123`
   - Swagger API Docs: http://127.0.0.1:8000/docs

## Switch to MySQL
Edit `.env` and update:
```env
DB_TYPE=mysql
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=your_actual_password
MYSQL_DATABASE=it_service_portal
```

## Enable Live Free AI (Google Gemini)
1. Get a free API key at https://aistudio.google.com/
2. Paste it into `.env`:
   ```env
   GEMINI_API_KEY=your_api_key_here
   ```

## Testing in Postman
1. **Login (`POST http://127.0.0.1:8000/api/auth/login`)**
   - Body (raw JSON): `{"username": "admin", "password": "admin123"}`
   - Copy the `access_token` from the response.
2. **Authorization Header** for all other requests:
   - Key: `Authorization`
   - Value: `Bearer <paste_access_token>`
3. **Create Incident (`POST http://127.0.0.1:8000/api/incidents`)**
   - Body (raw JSON):
     ```json
     {
       "title": "Server slow",
       "category": "Network",
       "priority": "High",
       "assigned_to": "Nagarajan",
       "description": "High latency on app server"
     }
     ```
4. **Ask AI (`POST http://127.0.0.1:8000/api/ai/ask`)**
   - Body (raw JSON):
     ```json
     {
       "prompt": "How to troubleshoot MySQL connection timeout?"
     }
     ```

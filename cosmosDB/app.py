from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routers import users, conditions, sessions, images, plant_knowledge, context, auth, game_scores

app = FastAPI(title="AirAware API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(conditions.router)
app.include_router(sessions.router)
app.include_router(images.router)
app.include_router(plant_knowledge.router)
app.include_router(context.router)
app.include_router(game_scores.router)


@app.get("/")
async def root():
    return {"message": "AirAware API is running"}

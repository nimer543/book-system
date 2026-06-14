from fastapi import FastAPI
from sqlalchemy import text
from app.database import engine
from app.routers.auth import router as auth_router
from app.routers.books import router as books_router


app = FastAPI(title="Book Management API")

app.include_router(auth_router)
app.include_router(books_router)

@app.get("/health")
async def health_check():
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return {"status": "healthy"}
    except Exception as e:
        return {"status": "unhealthy", "details": str(e)}
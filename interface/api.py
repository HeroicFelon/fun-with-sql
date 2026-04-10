from contextlib import asynccontextmanager

from fastapi import FastAPI

from infrastructure.database import init_db
from interface.routes import stories


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(
    title="Story Generator API",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(stories.router, prefix="/stories", tags=["stories"])

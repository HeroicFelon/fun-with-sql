from contextlib import asynccontextmanager

from fastapi import FastAPI

from infrastructure.database import init_db
from interface.routes import stories
from interface.routes import osint


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(
    title="Story Generator + OSINT Intelligence Lab",
    version="2.0.0",
    lifespan=lifespan,
)

app.include_router(stories.router, prefix="/stories", tags=["stories"])
app.include_router(osint.router, prefix="/osint", tags=["osint"])

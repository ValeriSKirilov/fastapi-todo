from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.ai.client import client as ai_client
from app.ai.tools import close_http_client
from app.config import settings
from app.routers import ai, auth, internal, item, project, user
from app.services.embeddings import close_embed_client


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await close_http_client()
    await ai_client.close()
    close_embed_client()


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=settings.FRONTEND_URL,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    print(f"CRITICAL SYSTEM FAILURE: {exc}")

    return JSONResponse(status_code=500, content={"message": "Internal Server Error"})


app.include_router(item.router)
app.include_router(auth.router)
app.include_router(user.router)
app.include_router(internal.router)
app.include_router(project.router)
app.include_router(ai.router)


@app.get("/")
def root():
    return {"message": "Server is running"}

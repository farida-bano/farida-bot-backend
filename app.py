from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.responses import JSONResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from website.backend.rag_system import generate_rag_response, get_llm_streaming_response
from website.backend.data_preprocessing import vector_store
from website.backend.data_preprocessing import initialize_vector_store
import uvicorn
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional
import jwt
from passlib.context import CryptContext
import os
from dotenv import load_dotenv

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY", "your-secret-key-change-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security = HTTPBearer()


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=15)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    try:
        token = credentials.credentials
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise HTTPException(status_code=401, detail="Could not validate credentials")
        return username
    except jwt.JWTError:
        raise HTTPException(status_code=401, detail="Could not validate credentials")


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("FastAPI app starting up: Initializing vector store...")
    initialize_vector_store()
    print("Vector store initialized for FastAPI app.")
    yield
    print("Shutting down...")


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "*",
        "https://frontend-jm7up14z6-farida-banos-projects.vercel.app",
        "https://frontend-hwarewhqf-farida-banos-projects.vercel.app",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR / "website" / "frontend"

if (FRONTEND_DIR / "static").exists():
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR / "static"), name="static")


@app.post("/auth/token")
async def login(username: str, password: str):
    if not username or not password:
        raise HTTPException(status_code=400, detail="Username and password required")

    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": username}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer"}


@app.get("/auth/me")
async def read_users_me(current_user: str = Depends(get_current_user)):
    return {"username": current_user}


def translate_text(text: str, target_language: str = "en") -> str:
    if target_language == "en":
        return text
    else:
        return text


@app.get("/health")
async def health_check():
    return JSONResponse(status_code=200, content={"status": "OK", "service": "backend"})


@app.get("/", response_class=HTMLResponse)
async def read_root():
    index_path = FRONTEND_DIR / "index.html"
    if index_path.exists():
        with open(index_path) as f:
            return HTMLResponse(content=f.read())
    return HTMLResponse(content="<h1>Farida Bot Backend</h1><p>API is running</p>")


@app.post("/chat-public")
async def chat_public_endpoint(request: Request):
    data = await request.json()
    user_query = data.get("query")
    target_language = data.get("language", "en")

    if not user_query:
        return JSONResponse(status_code=400, content={"message": "Query parameter is required."})

    if target_language != "en":
        processed_query = translate_text(user_query, "en")
    else:
        processed_query = user_query

    rag_response = generate_rag_response(processed_query)

    if target_language != "en":
        rag_response = translate_text(rag_response, target_language)

    return JSONResponse(status_code=200, content={"response": rag_response})


@app.post("/chat")
async def chat_endpoint(request: Request, current_user: str = Depends(get_current_user)):
    data = await request.json()
    user_query = data.get("query")
    target_language = data.get("language", "en")

    if not user_query:
        return JSONResponse(status_code=400, content={"message": "Query parameter is required."})

    if target_language != "en":
        processed_query = translate_text(user_query, "en")
    else:
        processed_query = user_query

    rag_response = generate_rag_response(processed_query)

    if target_language != "en":
        rag_response = translate_text(rag_response, target_language)

    return JSONResponse(status_code=200, content={"response": rag_response, "user": current_user})


@app.post("/chat-stream")
async def chat_stream_endpoint(request: Request, current_user: str = Depends(get_current_user)):
    data = await request.json()
    user_query = data.get("query")
    target_language = data.get("language", "en")

    if not user_query:
        return JSONResponse(status_code=400, content={"message": "Query parameter is required."})

    if target_language != "en":
        processed_query = translate_text(user_query, "en")
    else:
        processed_query = user_query

    retrieved_documents = vector_store.similarity_search(processed_query, k=3)

    if not retrieved_documents:
        response = "I could not find any relevant information in the documents."
        if target_language != "en":
            response = translate_text(response, target_language)
        return JSONResponse(status_code=200, content={"response": response})

    context = "\n\n".join([doc.page_content for doc in retrieved_documents])

    llm_prompt = (
        "Based on the following context, answer the question:\n\n"
        "Context:\n{}\n\n"
        "Question: {}\n"
        "Answer:"
    ).format(context, processed_query)

    import json
    from fastapi.responses import StreamingResponse

    def generate():
        response_parts = []
        for chunk in get_llm_streaming_response(llm_prompt):
            response_parts.append(chunk)
            if target_language != "en":
                chunk = translate_text(chunk, target_language)
            yield json.dumps({"token": chunk}) + "\n"

        full_response = "".join(response_parts)
        if target_language != "en":
            full_response = translate_text(full_response, target_language)
        yield json.dumps({"done": True, "full_response": full_response}) + "\n"

    return StreamingResponse(generate(), media_type="application/x-ndjson")


if __name__ == "__main__":
    print("Running FastAPI application with Uvicorn.")
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 7860)))

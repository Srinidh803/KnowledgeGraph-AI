"""Fixed synthetic public demonstration only: no uploads, provider, local-project or write routes."""
from collections import deque
from contextlib import asynccontextmanager
from threading import Lock
from time import monotonic
from pathlib import Path
from typing import Literal
import json

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ConfigDict, ValidationError
from public_engine import PROJECT_ID, seed, graph, query

ROOT=Path(__file__).resolve().parent
WINDOW=60.0
MAX_QUERIES=30
MAX_BODY=2048

class Query(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    question:str=Field(min_length=2,max_length=300)
    method:Literal["hybrid","lexical"]="hybrid"
    k:int=Field(default=5,ge=1,le=5)

@asynccontextmanager
async def lifespan(app):
    db=seed()
    app.state.db=db
    app.state.lock=Lock()
    app.state.requests=deque()
    app.state.graph=graph(db,PROJECT_ID)
    try:yield
    finally:db.close()

app=FastAPI(title="KnowledgeGraph AI public synthetic demo",docs_url=None,redoc_url=None,openapi_url=None,lifespan=lifespan)

@app.middleware("http")
async def headers(request,call_next):
    response=await call_next(request)
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["Cache-Control"]="no-store"
    response.headers["Referrer-Policy"]="no-referrer"
    response.headers["Content-Security-Policy"]="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
    return response

@app.get("/")
def index():return FileResponse(ROOT/"static"/"index.html")

@app.get("/healthz")
def health():return {"status":"ok","scope":"synthetic-read-only"}

@app.get("/api/graph")
def graph_api(request:Request):
    return request.app.state.graph

def consume_query_slot(state):
    with state.lock:
        now=monotonic()
        while state.requests and now-state.requests[0]>=WINDOW:state.requests.popleft()
        if len(state.requests)>=MAX_QUERIES:
            raise HTTPException(429,"Public demo query limit reached. Try again shortly.",headers={"Retry-After":"60"})
        state.requests.append(now)

@app.post("/api/query")
async def query_api(request:Request):
    state=request.app.state
    consume_query_slot(state)
    if request.headers.get("content-type","").split(";")[0].strip().lower()!="application/json":
        raise HTTPException(415,"Use application/json")
    length=request.headers.get("content-length")
    if length is not None and (not length.isdecimal() or len(length)>8 or int(length)>MAX_BODY):
        raise HTTPException(413,"Query body too large")
    raw=bytearray()
    async for part in request.stream():
        if len(raw)+len(part)>MAX_BODY:raise HTTPException(413,"Query body too large")
        raw.extend(part)
    try:
        def unique(pairs):
            result={}
            for key,value in pairs:
                if key in result:raise ValueError("duplicate field")
                result[key]=value
            return result
        request_body=Query.model_validate(json.loads(raw,object_pairs_hook=unique))
    except (ValidationError,ValueError,UnicodeError,RecursionError):
        raise HTTPException(422,"Enter a 2–300 character question with lexical or hybrid retrieval.") from None
    with state.lock:
        return query(state.db,PROJECT_ID,request_body.question,request_body.method,request_body.k)

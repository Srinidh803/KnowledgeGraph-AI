"""Local-first evidence graph. No external model or service."""
import io
import math
import os
import re
import sqlite3
from collections import Counter, defaultdict, deque
from contextlib import closing
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StrictBool
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent
DB = Path(os.environ.get("KG_DB_PATH", str(ROOT / "knowledge.db")))
if not DB.is_absolute():
    raise ValueError("KG_DB_PATH must be an absolute operator-configured database path")
MAX_BYTES = 2_000_000
STOP = set("a an the is are of to from and or who what which where when how why does do did in on for with by can me tell about through via its it them their these those this that".split())
QUESTION_WORDS = set("what which who where when how why does do did is are can could would should".split())
QUERY_VOCAB = set("depend depends dependency dependencies use uses used using manages manage managed management connected connect connection connects behind linked link indirectly direct directly related relation relationship relationships team teams database service system systems involved relevant explain show find identify list between across path chain source downstream upstream".split())
UNCERTAIN = re.compile(r"\b(?:not|never|may|might|could|maybe|perhaps|allegedly|reportedly|unconfirmed|suspected|whether|possible|potentially|rumored|supposed)\b",re.I)
RELATIONS = ("depends on", "managed by", "owned by", "reports to", "uses", "supports", "stores", "connects to", "provides", "operated by", "located in", "requires", "maintained by")
ENTITY = r"[A-Z][A-Za-z0-9_-]*(?:[ \t]+[A-Z][A-Za-z0-9_-]*){0,5}"
PATTERN = re.compile(rf"(?P<a>{ENTITY})\s+(?P<r>{'|'.join(map(re.escape, RELATIONS))})\s+(?P<b>{ENTITY})(?=\s*(?:[.,;!?]|$))")
PROJECT = re.compile(r"[a-zA-Z0-9_-]{1,48}\Z")
app = FastAPI(title="KnowledgeGraph AI", version="0.1.0")

def connect(db= None):
    c = sqlite3.connect(db or DB)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.executescript("""
      CREATE TABLE IF NOT EXISTS documents(project TEXT, name TEXT, PRIMARY KEY(project,name));
      CREATE TABLE IF NOT EXISTS chunks(id INTEGER PRIMARY KEY, project TEXT, name TEXT, ordinal INTEGER, location TEXT, text TEXT,
        FOREIGN KEY(project,name) REFERENCES documents(project,name) ON DELETE CASCADE);
      CREATE TABLE IF NOT EXISTS edges(project TEXT, chunk INTEGER REFERENCES chunks(id) ON DELETE CASCADE, subject TEXT, relation TEXT, object TEXT,
        UNIQUE(project,chunk,subject,relation,object));
      CREATE INDEX IF NOT EXISTS chunk_project ON chunks(project);
      CREATE INDEX IF NOT EXISTS edge_project ON edges(project);
    """)
    return c

def validate_project(project):
    if not PROJECT.fullmatch(project): raise ValueError("Invalid project identifier")

def tokens(text):
    return [w for w in re.findall(r"[a-z0-9_-]+",text.lower()) if w not in STOP and len(w)>1]

def extract(filename, raw):
    if len(raw)>MAX_BYTES: raise ValueError("File exceeds 2 MB")
    suffix=Path(filename).suffix.lower()
    if suffix in (".txt",".md"):
        return [("text",raw.decode("utf-8"))]
    if suffix==".pdf":
        reader=PdfReader(io.BytesIO(raw))
        if reader.is_encrypted or len(reader.pages)>50: raise ValueError("Encrypted or >50-page PDF unsupported")
        return [(f"page {i+1}",p.extract_text() or "") for i,p in enumerate(reader.pages)]
    raise ValueError("Upload TXT, MD or PDF")

def chunk_text(pages):
    for loc,text in pages:
        # Sentence/line aligned bounded windows; no silent cross-page merges.
        if len(text)>500_000: raise ValueError("Extracted text too large")
        text=re.sub(r"\s+"," ",text).strip()
        buf=""
        for sentence in re.split(r"(?<=[.!?])\s+",text):
            for i in range(0,len(sentence),700):
                part=sentence[i:i+700]
                if buf and len(buf)+1+len(part)>800:
                    yield loc,buf; buf=""
                buf=(buf+" "+part).strip()
        if buf: yield loc,buf

def ingest(c, project, filename, raw):
    validate_project(project)
    if not filename or len(filename)>160 or filename in (".","..") or "/" in filename or "\\" in filename or any(ord(x)<32 for x in filename):
        raise ValueError("Invalid filename")
    parts=list(chunk_text(extract(filename,raw)))
    if not parts or len(parts)>1000: raise ValueError("No readable text or too many chunks")
    with c:
        c.execute("DELETE FROM documents WHERE project=? AND name=?",(project,filename))
        c.execute("INSERT INTO documents VALUES (?,?)",(project,filename))
        count=0
        for ix,(loc,text) in enumerate(parts,1):
            cid=c.execute("INSERT INTO chunks(project,name,ordinal,location,text) VALUES (?,?,?,?,?)",(project,filename,ix,loc,text)).lastrowid
            for clause in re.split(r"(?<=[.!?])\s+",text):
                clause=clause.strip()
                if clause.endswith("?") or UNCERTAIN.search(clause):
                    continue
                m=PATTERN.fullmatch(clause.rstrip(".!"))
                if m is None: continue
                a,r,b=m.group("a","r","b")
                if a!=b:
                    count+=c.execute("INSERT OR IGNORE INTO edges VALUES (?,?,?,?,?)",(project,cid,a,r,b)).rowcount
    return {"document":filename,"chunks":len(parts),"relationships":count}

def graph(c, project):
    validate_project(project)
    edges=[dict(r) for r in c.execute("SELECT chunk,subject,relation,object FROM edges WHERE project=? ORDER BY chunk,subject,relation,object",(project,))]
    return {"nodes":sorted({x for e in edges for x in (e["subject"],e["object"])}),"edges":edges}

def query(c, project, question, method="hybrid", k=5, *, embedder=None):
    validate_project(project)
    chunks=[dict(r) for r in c.execute("SELECT id,name,ordinal,location,text FROM chunks WHERE project=? ORDER BY id",(project,))]
    q=Counter(tokens(question)); terms=[Counter(tokens(r["text"])) for r in chunks]
    df=Counter(t for bag in terms for t in bag); n=len(chunks)
    def weight(t,v): return (1+math.log(v))*(1+math.log((n+1)/(1+df[t])))
    def cosine(bag):
        shared=set(q)&set(bag)
        return sum(weight(t,q[t])*weight(t,bag[t]) for t in shared)/(math.sqrt(sum(weight(t,v)**2 for t,v in q.items()))*math.sqrt(sum(weight(t,v)**2 for t,v in bag.items()))) if shared else 0
    scores={r["id"]:cosine(bag) for r,bag in zip(chunks,terms)}
    g=graph(c,project); lower=question.lower()
    seeds=[name for name in g["nodes"] if re.search(r"(?<![\w-])"+re.escape(name.lower())+r"(?![\w-])",lower)]
    adj=defaultdict(list)
    for e in g["edges"]:
        adj[e["subject"]].append((e["object"],e))
        adj[e["object"]].append((e["subject"],e))
    visits={s:0 for s in seeds}; queue=deque(seeds); paths=[]; boosts=defaultdict(float)
    while queue:
        curr=queue.popleft(); depth=visits[curr]
        if depth>=2: continue
        for nxt,e in adj[curr]:
            boosts[e["chunk"]]=max(boosts[e["chunk"]],.9/(depth+1))
            if nxt not in visits:
                visits[nxt]=depth+1; queue.append(nxt)
                paths.append({"from":curr,"to":nxt,"depth":depth+1,**e})
    if method in ("neural","neural_hybrid"):
        from integrations import neural_scores
        scores=neural_scores(question,chunks,embedder=embedder)
    elif method not in ("lexical","hybrid"):
        raise ValueError("Unknown retrieval method")
    if method in ("hybrid","neural_hybrid"):
        for cid,boost in boosts.items(): scores[cid]+=boost
    ranked=sorted(chunks,key=lambda r:(-scores[r["id"]],r["id"]))
    # Unknown named entities or zero meaningful overlap abstain rather than generate.
    matches=[r for r in ranked if scores[r["id"]]>=.16][:k]
    known_terms=set(df)
    words=re.findall(r"[a-z0-9_-]+",question.lower())
    interrogative=bool(words and words[0] in QUESTION_WORDS) or question.rstrip().endswith("?")
    unrecognized=set(q)-known_terms-QUERY_VOCAB
    named_phrases = re.findall(ENTITY, question)
    unknown_name = any(len(name.split()) >= 2 and name.lower() not in {x.lower() for x in g["nodes"]}
                       for name in named_phrases)
    if (not matches or (interrogative and g["nodes"] and not seeds)
            or (interrogative and unrecognized)
            or (not seeds and (unknown_name or not (set(q)&known_terms)))):
        return {"status":"abstained","answer":"No sufficient evidence in this project.","sources":[],"paths":[]}
    sources=[{**r,"score":round(scores[r["id"]],4),"citation":f"S{i}"} for i,r in enumerate(matches,1)]
    ids={r["id"]:r["citation"] for r in sources}
    cited=[{**p,"citation":ids[p["chunk"]]} for p in paths if method in ("hybrid","neural_hybrid") and p["chunk"] in ids]
    answer="\n".join(f'[{r["citation"]}] {r["text"]}' for r in sources)
    return {"status":"evidence","answer":answer,"sources":sources,"paths":cited,"method":method,"seed_entities":seeds,"answer_kind":"RELATED_EXCERPTS_NOT_FACTUAL_SYNTHESIS"}

class Question(BaseModel):
    project:str=Field(min_length=1,max_length=48)
    question:str=Field(min_length=2,max_length=500)
    method:str="hybrid"
    k:int=Field(default=5,ge=1,le=10)
    generate:StrictBool=False

@app.get("/")
def index(): return FileResponse(ROOT/"static"/"index.html")
@app.post("/api/ingest")
async def upload(project:str=Form(...),file:UploadFile=File(...)):
    raw=await file.read(MAX_BYTES+1)
    try:
        with closing(connect()) as c: return ingest(c,project,file.filename or "",raw)
    except (ValueError,UnicodeError) as e: raise HTTPException(400,str(e))
    except Exception: raise HTTPException(400,"Unable to read document")
@app.get("/api/graph/{project}")
def graph_api(project:str):
    try:
        with closing(connect()) as c: return graph(c,project)
    except ValueError as e: raise HTTPException(400,str(e))
@app.post("/api/query")
def query_api(body:Question):
    try:
        with closing(connect()) as c:
            result=query(c,body.project,body.question,body.method,body.k)
        if body.generate:
            from integrations import generated_answer
            return generated_answer(body.question,result)
        return result
    except ValueError as e: raise HTTPException(400,str(e))
@app.post("/api/demo/{project}")
def demo(project:str):
    try:
        with closing(connect()) as c:
            return [ingest(c,project,p.name,p.read_bytes()) for p in sorted((ROOT/"data").glob("*.txt"))]
    except ValueError as e: raise HTTPException(400,str(e))

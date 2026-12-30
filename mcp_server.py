"""Read-only local MCP stdio service; explicit project-scoped search, no model calls."""
from contextlib import closing
from mcp.server.fastmcp import FastMCP
from typing import Any
import sqlite3
import app
from app import query, Question

mcp=FastMCP("KnowledgeGraph AI")

@mcp.tool(structured_output=True)
def search_knowledge(project: str, question: str, method: str="hybrid", k: int=5) -> dict[str,Any]:
    """Retrieve exact cited local knowledge evidence. No external provider or file changes."""
    request=Question(project=project,question=question,method=method,k=k)
    if method not in ("hybrid","lexical"):
        raise ValueError("MCP exposes local lexical/hybrid retrieval only.")
    try:
        db=sqlite3.connect(app.DB.resolve().as_uri()+"?mode=ro",uri=True)
    except sqlite3.OperationalError:
        return {"status":"abstained","answer":"No local index exists.","sources":[],"paths":[]}
    with closing(db):
        db.row_factory=sqlite3.Row
        return query(db,request.project,request.question,request.method,request.k)

if __name__=="__main__":
    mcp.run(transport="stdio")

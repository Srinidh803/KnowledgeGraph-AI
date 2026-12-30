"""Optional explicit graph mirror and project-scoped reads, using the actual Neo4j driver.

No driver import, credentials or connection until requested. Local SQLite remains
authoritative. Each mirror creates an immutable named snapshot and updates only
the selected KGProject pointer; no deletion of previously existing graphs.
"""
import argparse
from contextlib import closing
from hashlib import sha256
import json
import os
from app import connect, graph, validate_project

NODES="""UNWIND $nodes AS name
MERGE (n:KGEntity {project:$project, snapshot:$snapshot, name:name})"""
EDGES="""UNWIND $edges AS e
MATCH (a:KGEntity {project:$project,snapshot:$snapshot,name:e.subject})
MATCH (b:KGEntity {project:$project,snapshot:$snapshot,name:e.object})
MERGE (a)-[:KG_RELATION {kind:e.relation, chunk:e.chunk}]->(b)"""
POINTER="""MERGE (p:KGProject {id:$project}) SET p.snapshot=$snapshot"""
READ_NODES="""MATCH (p:KGProject {id:$project})
MATCH (n:KGEntity {project:$project,snapshot:p.snapshot}) RETURN n.name AS name ORDER BY name"""
READ_EDGES="""MATCH (p:KGProject {id:$project})
MATCH (a:KGEntity {project:$project,snapshot:p.snapshot})-[r:KG_RELATION]->(b:KGEntity {project:$project,snapshot:p.snapshot})
RETURN a.name AS subject,r.kind AS relation,b.name AS object,r.chunk AS chunk ORDER BY chunk,subject,relation,object"""


def _check_graph(data):
    if type(data) is not dict or set(data)!={"nodes","edges"}:
        raise ValueError("Invalid graph")
    nodes,edges=data["nodes"],data["edges"]
    if (type(nodes) is not list or len(nodes)>10000 or any(type(n) is not str or not 1<=len(n)<=200 for n in nodes)
            or len(set(nodes))!=len(nodes) or type(edges) is not list or len(edges)>30000):
        raise ValueError("Invalid graph bounds")
    names=set(nodes)
    for e in edges:
        if (type(e) is not dict or set(e)!={"subject","object","relation","chunk"}
                or type(e["subject"]) is not str or e["subject"] not in names
                or type(e["object"]) is not str or e["object"] not in names
                or type(e["relation"]) is not str or not 1<=len(e["relation"])<=100
                or type(e["chunk"]) is not int or e["chunk"]<=0):
            raise ValueError("Invalid graph edge")


def mirror(driver,project,data,*,database=None):
    validate_project(project);_check_graph(data)
    snap=sha256(json.dumps(data,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    with driver.session(database=database) as s:
        def write(tx):
            tx.run(NODES,project=project,snapshot=snap,nodes=data["nodes"]).consume()
            tx.run(EDGES,project=project,snapshot=snap,edges=data["edges"]).consume()
            tx.run(POINTER,project=project,snapshot=snap).consume()
        s.execute_write(write)
    return {"project":project,"snapshot":snap,"nodes":len(data["nodes"]),"edges":len(data["edges"])}


def read_graph(driver,project,*,database=None):
    validate_project(project)
    with driver.session(database=database) as s:
        def read(tx):
            nodes=[record["name"] for record in tx.run(READ_NODES,project=project)]
            edges=[dict(record) for record in tx.run(READ_EDGES,project=project)]
            return {"nodes":nodes,"edges":edges}
        result=s.execute_read(read)
    _check_graph(result)
    return result


def open_driver():
    uri,user,password=(os.getenv(k) for k in ("KG_NEO4J_URI","KG_NEO4J_USER","KG_NEO4J_PASSWORD"))
    if os.getenv("KG_ENABLE_NEO4J")!="1" or not all((uri,user,password)):
        raise ValueError("Configure explicit KG_ENABLE_NEO4J=1 and Neo4j credentials.")
    from neo4j import GraphDatabase
    return GraphDatabase.driver(uri,auth=(user,password),connection_timeout=10)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description="Explicit opt-in Neo4j project mirror")
    parser.add_argument("operation", choices=["mirror","read"])
    parser.add_argument("project")
    args=parser.parse_args()
    try:
        validate_project(args.project)
        with open_driver() as driver:
            database=os.getenv("KG_NEO4J_DATABASE") or None
            if args.operation=="mirror":
                with closing(connect()) as db: data=graph(db,args.project)
                result=mirror(driver,args.project,data,database=database)
            else:result=read_graph(driver,args.project,database=database)
        print(json.dumps(result,indent=2))
    except Exception:
        parser.exit(1,"Neo4j operation unavailable or failed; check opt-in, optional driver, project and service.\n")

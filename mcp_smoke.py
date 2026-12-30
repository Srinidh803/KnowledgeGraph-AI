"""Actual local stdio protocol smoke. Creates/replaces only the mcp-smoke synthetic project."""
import asyncio
import json
import sys
from pathlib import Path
from contextlib import closing
from app import connect, ingest, DB
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    with closing(connect()) as db:
        ingest(db,"mcp-smoke","service.txt",b"Atlas Portal depends on Billing Gateway.")
        ingest(db,"mcp-smoke","database.txt",b"Billing Gateway uses Ledger Database.")
    params=StdioServerParameters(command=sys.executable,args=[str(Path(__file__).with_name("mcp_server.py"))],
                                 env={"KG_DB_PATH":str(DB)})
    async with stdio_client(params) as (read,write):
        async with ClientSession(read,write) as session:
            await session.initialize()
            tools=await session.list_tools();assert [t.name for t in tools.tools]==["search_knowledge"]
            result=await session.call_tool("search_knowledge",{"project":"mcp-smoke","question":"What does Atlas Portal depend on?", "method":"hybrid","k":5})
            assert not result.isError
            data=result.structuredContent or json.loads(result.content[0].text)
            if "result" in data: data=data["result"]
            assert data["status"]=="evidence" and len(data["sources"])==2 and any(x["depth"]==2 for x in data["paths"])
            other=await session.call_tool("search_knowledge",{"project":"mcp-isolated","question":"Atlas Portal"})
            assert not other.isError
            data=other.structuredContent or json.loads(other.content[0].text)
            if "result" in data:data=data["result"]
            assert data["status"]=="abstained"
            print("MCP stdio: one read-only tool; cited two-hop result and project separation verified.")
if __name__=="__main__": asyncio.run(main())

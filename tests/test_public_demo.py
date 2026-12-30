import sqlite3
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
import public_demo as p
from public_engine import seed

class PublicDemoTests(unittest.TestCase):
    def test_fixed_routes_and_evidence(self):
        with TestClient(p.app) as c:
            self.assertIn("Read-only synthetic public demo",c.get("/").text)
            self.assertEqual(c.get("/healthz").json()["scope"],"synthetic-read-only")
            graph=c.get("/api/graph").json();self.assertEqual(len(graph["edges"]),11)
            response=c.post("/api/query",json={"question":"Which team manages the database behind Billing Gateway?","method":"hybrid","k":5})
            self.assertEqual(response.status_code,200,response.text)
            out=response.json();self.assertEqual(out["status"],"evidence")
            self.assertTrue(any(x["depth"]==2 for x in out["paths"]))
            self.assertTrue(all(x["citation"] in {s["citation"] for s in out["sources"]} for x in out["paths"]))
            self.assertEqual(c.post("/api/query",json={"question":"what does unknown portal use?"}).json()["status"],"abstained")

    def test_no_private_api_or_scope_or_external_provider(self):
        with TestClient(p.app) as c:
            for path in ("/api/ingest","/api/demo/foo","/api/graph/foo","/api/export","/docs","/openapi.json"):
                self.assertEqual(c.post(path,json={}).status_code,404,path)
                self.assertEqual(c.get(path).status_code,404,path)
            for extra in ({"project":"x"},{"generate":True},{"method":"neural"},{"k":6},{"k":"2"}):
                self.assertEqual(c.post("/api/query",json={"question":"Atlas Portal",**extra}).status_code,422)
            self.assertEqual(c.post("/api/query",content=b"x"*2049,headers={"content-type":"application/json"}).status_code,413)
            self.assertEqual(c.post("/api/query",content=b'{"question":"Atlas Portal","question":"Other"}',headers={"content-type":"application/json"}).status_code,422)
            self.assertEqual(c.post("/api/query",data={"question":"Atlas Portal"}).status_code,415)

    def test_rate_limit_global_and_db_query_only(self):
        with patch.object(p,"MAX_QUERIES",2),TestClient(p.app) as c:
            for _ in range(2):self.assertEqual(c.post("/api/query",json={"question":"Atlas Portal"}).status_code,200)
            self.assertEqual(c.post("/api/query",json={"question":"Atlas Portal"}).status_code,429)
        db=seed();self.addCleanup(db.close)
        with self.assertRaises(sqlite3.OperationalError):db.execute("DELETE FROM documents")

if __name__=="__main__":unittest.main()

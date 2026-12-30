import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from unittest.mock import patch
import tempfile
import app
class Tests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.p=patch.object(app,"DB",Path(self.tmp.name)/"test.db");self.p.start();self.addCleanup(self.p.stop)
  self.client=TestClient(app.app)
 def test_end_to_end(self):
  r=self.client.post("/api/demo/p1");self.assertEqual(r.status_code,200,r.text)
  g=self.client.get("/api/graph/p1").json();self.assertIn("Ledger Database",g["nodes"])
  r=self.client.post("/api/query",json={"project":"p1","question":"Which team manages the database behind Billing Gateway?","k":5}).json()
  self.assertEqual(r["status"],"evidence");self.assertTrue(any(x["depth"]==2 for x in r["paths"]))
  self.assertTrue(all(p["citation"] in {s["citation"] for s in r["sources"]} for p in r["paths"]))
  self.assertEqual(self.client.post("/api/query",json={"project":"p2","question":"Billing Gateway"}).json()["status"],"abstained")
  self.assertEqual(self.client.post("/api/query",json={"project":"p1","question":"Zyzzyva quasar nebula"}).json()["status"],"abstained")
  self.assertEqual(self.client.post("/api/query",json={"project":"p1","question":"What does Unknown Portal use?"}).json()["status"],"abstained")
 def test_upload_and_replace(self):
  for data in (b"Alpha Service uses Beta Store.",b"Alpha Service depends on Gamma Store."):
   r=self.client.post("/api/ingest",data={"project":"p"},files={"file":("sample.md",data,"text/plain")});self.assertEqual(r.status_code,200,r.text)
  g=self.client.get("/api/graph/p").json();self.assertNotIn("Beta Store",g["nodes"]);self.assertIn("Gamma Store",g["nodes"])
  r=self.client.post("/api/ingest",data={"project":"p"},files={"file":("../a.txt",b"test","text/plain")});self.assertEqual(r.status_code,400)
  r=self.client.post("/api/ingest",data={"project":"p"},files={"file":("a.exe",b"test","text/plain")});self.assertEqual(r.status_code,400)
 def test_pdf(self):
  raw=Path(__file__).with_name("sample.pdf").read_bytes()
  r=self.client.post("/api/ingest",data={"project":"p"},files={"file":("sample.pdf",raw,"application/pdf")});self.assertEqual(r.status_code,200,r.text)
  result=self.client.post("/api/query",json={"project":"p","question":"PDF Service"}).json();self.assertEqual(result["sources"][0]["location"],"page 1")
 def test_generation_requires_literal_boolean(self):
  self.client.post("/api/demo/p")
  payload={"project":"p","question":"What does Atlas Portal depend on?"}
  with patch("integrations.generated_answer",side_effect=lambda q,r:{**r,"generation_status":"MOCK"}) as generator:
   for value in ("yes","1",1,0,"false",None,[]):
    r=self.client.post("/api/query",json={**payload,"generate":value});self.assertEqual(r.status_code,422)
   for body in (payload,{**payload,"generate":False}):
    self.assertEqual(self.client.post("/api/query",json=body).status_code,200)
   generator.assert_not_called()
   r=self.client.post("/api/query",json={**payload,"generate":True});self.assertEqual(r.status_code,200);generator.assert_called_once()
 def test_operator_database_location(self):
  import subprocess,sys,os
  target=Path(self.tmp.name)/"operator.db"
  command=[sys.executable,"-c","import app; from contextlib import closing; assert str(app.DB)==__import__('os').environ['KG_DB_PATH']; c=app.connect(); c.close()"]
  subprocess.run(command,env={**os.environ,"KG_DB_PATH":str(target.resolve())},check=True,capture_output=True)
  self.assertTrue(target.is_file())
  rejected=subprocess.run(command,env={**os.environ,"KG_DB_PATH":"relative.db"},capture_output=True)
  self.assertNotEqual(rejected.returncode,0)
 def test_ui(self):self.assertIn("Relationship map",self.client.get("/").text)
if __name__=="__main__":unittest.main()

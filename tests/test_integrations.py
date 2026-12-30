import json
import os
import unittest
from unittest.mock import Mock, MagicMock, patch
from contextlib import contextmanager
from app import connect, ingest, query
from integrations import generated_answer, neural_scores, groq_request, IntegrationUnavailable
from neo4j_adapter import mirror, read_graph, NODES, EDGES, POINTER, READ_NODES, READ_EDGES


class OptionalIntegrationTests(unittest.TestCase):
 def setUp(self):
  self.result={"status":"evidence","answer":"Original evidence","sources":[{"citation":"S1","text":"Alpha Service uses Beta Store."}],"paths":[]}

 def test_provider_exact_quote_only(self):
  result=generated_answer("What uses Beta Store?",self.result,provider=lambda *_:'{"quotes":[{"source_id":"S1","quote":"Alpha Service uses Beta Store."}]}')
  self.assertEqual(result["generation_status"],"MODEL_SELECTED_VERBATIM_EVIDENCE")
  self.assertEqual(result["answer"],"[S1] Alpha Service uses Beta Store.")
  for bad in ('{"quotes":[{"source_id":"S9","quote":"Alpha Service uses Beta Store."}]}',
              '{"quotes":[{"source_id":"S1","quote":"Alpha Service deletes Beta Store."}]}',
              '{"quotes":[]}', '{"quotes":[],"quotes":[{"source_id":"S1","quote":"Alpha Service uses Beta Store."}]}'):
   result=generated_answer("question",self.result,provider=lambda *_:bad)
   self.assertEqual(result["generation_status"],"INVALID_MODEL_RESPONSE_EXTRACTIVE_FALLBACK")
   self.assertEqual(result["answer"],"Original evidence")

 def test_provider_default_off_and_no_evidence_no_call(self):
  with patch.dict(os.environ,{"KG_ENABLE_GROQ":"0"}):
   result=generated_answer("question",self.result)
   self.assertEqual(result["generation_status"],"UNAVAILABLE_EXTRACTIVE_FALLBACK")
  provider=Mock()
  result=generated_answer("unknown",{"status":"abstained","sources":[]},provider=provider)
  provider.assert_not_called();self.assertEqual(result["generation_status"],"ABSTAINED_NO_EVIDENCE")

 def test_groq_fixed_http_contract_without_network(self):
  import httpx
  real_client=httpx.Client
  def handler(req):
   self.assertEqual(str(req.url),"https://api.groq.com/openai/v1/chat/completions")
   self.assertEqual(req.headers["Authorization"],"Bearer synthetic-test-key")
   body=json.loads(req.content);self.assertEqual(body["model"],"test-model")
   self.assertEqual(json.loads(body["messages"][1]["content"])["evidence"],[{"source_id":"S1","text":"Alpha Service uses Beta Store."}])
   content='{"quotes":[{"source_id":"S1","quote":"Alpha Service uses Beta Store."}]}'
   return httpx.Response(200,json={"choices":[{"message":{"content":content}}]})
  with patch.dict(os.environ,{"KG_ENABLE_GROQ":"1","KG_GROQ_API_KEY":"synthetic-test-key","KG_GROQ_MODEL":"test-model"}),patch("httpx.Client",side_effect=lambda **kw:real_client(transport=httpx.MockTransport(handler),**kw)) as client:
   result=generated_answer("question",self.result)
   self.assertEqual(result["generation_status"],"MODEL_SELECTED_VERBATIM_EVIDENCE")
   self.assertFalse(client.call_args.kwargs["follow_redirects"])
   self.assertFalse(client.call_args.kwargs["trust_env"])

 def test_neural_cosine_injected_model_not_lexical(self):
  try: import numpy
  except ImportError: self.skipTest("optional numpy unavailable")
  model=Mock();model.encode.return_value=[[1.,0.],[0.,1.],[1.,0.]]
  chunks=[{"id":1,"text":"same exact terms"},{"id":2,"text":"unrelated paraphrase"}]
  self.assertEqual(neural_scores("same exact terms",chunks,embedder=model),{1:0.,2:1.})
  model.encode.assert_called_once()
  model.encode.return_value=[[0.,0.],[1.,0.],[0.,1.]]
  with self.assertRaises(IntegrationUnavailable):neural_scores("x",chunks,embedder=model)

 def test_neo4j_project_scoped_parameterization(self):
  tx=Mock();session=Mock();driver=MagicMock()
  driver.session.return_value.__enter__.return_value=session
  session.execute_write.side_effect=lambda fn:fn(tx)
  data={"nodes":["Alpha ' literal","Beta"],"edges":[{"subject":"Alpha ' literal","object":"Beta","relation":"uses","chunk":1}]}
  outcome=mirror(driver,"project-a",data,database="neo4j")
  self.assertEqual(outcome["edges"],1)
  self.assertEqual([call.args[0] for call in tx.run.call_args_list],[NODES,EDGES,POINTER])
  self.assertTrue(all(call.kwargs["project"]=="project-a" and call.kwargs["snapshot"]==outcome["snapshot"] for call in tx.run.call_args_list))
  self.assertNotIn("Alpha ' literal",NODES)
  tx.reset_mock()
  tx.run.side_effect=[[{"name":n} for n in data["nodes"]],data["edges"]]
  session.execute_read.side_effect=lambda fn:fn(tx)
  self.assertEqual(read_graph(driver,"project-a"),data)
  self.assertEqual([call.args[0] for call in tx.run.call_args_list],[READ_NODES,READ_EDGES])
  self.assertTrue(all(call.kwargs=={"project":"project-a"} for call in tx.run.call_args_list))

 def test_lowercase_and_mixed_unknown_and_uncertain_edges(self):
  c=connect(":memory:");self.addCleanup(c.close)
  ingest(c,"p","one.txt",b"Alpha Service uses Beta Store. Alpha Service uses Gamma Store? Alpha Service has never confirmed that Beta Store uses Gamma System. Maybe Beta Store uses Gamma System.")
  from app import graph
  self.assertEqual([(e["subject"],e["object"]) for e in graph(c,"p")["edges"]],[("Alpha Service","Beta Store")])
  for q in ("what does unknown store use?", "How does Alpha Service connect to unknown store?", "What does Unknown Store use?"):
   self.assertEqual(query(c,"p",q)["status"],"abstained")
  self.assertEqual(query(c,"p","What does Alpha Service use?")["status"],"evidence")

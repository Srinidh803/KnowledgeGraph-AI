"""Transparent small synthetic retrieval benchmark; no generated claims."""
import json
from pathlib import Path
from app import connect, ingest, query
QUESTIONS=[
 ("What does Atlas Portal depend on and which database is involved?",{"services.txt"}),
 ("Which team manages the database behind Billing Gateway?",{"services.txt","operations.txt"}),
 ("What security team is linked to Atlas Portal via its database?",{"services.txt","security.txt"}),
 ("What broker does Mobile Console indirectly use?",{"other.txt"}),
 ("How does Ledger Database connect to Incident Response?",{"operations.txt"}),
]
def run():
 c=connect(":memory:")
 for p in sorted(Path("data").glob("*.txt")): ingest(c,"benchmark",p.name,p.read_bytes())
 out={}
 for method in ("lexical","hybrid"):
  rows=[]
  for q,gold in QUESTIONS:
   r=query(c,"benchmark",q,method,2); got={s["name"] for s in r["sources"]}
   rows.append({"question":q,"expected":sorted(gold),"retrieved":sorted(got),"recall_at_2":len(gold&got)/len(gold)})
  out[method]={"mean_recall_at_2":sum(r["recall_at_2"] for r in rows)/len(rows),"questions":rows}
 return out
if __name__=="__main__": print(json.dumps(run(),indent=2))

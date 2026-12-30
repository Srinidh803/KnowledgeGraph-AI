"""Export a selected local project as CSV for later Neo4j import."""
import argparse
import csv
from contextlib import closing
from app import connect,graph
if __name__=="__main__":
 parser=argparse.ArgumentParser()
 parser.add_argument("project")
 args=parser.parse_args()
 with closing(connect()) as c:
  g=graph(c,args.project)
 with open("graph-edges.csv","w",newline="",encoding="utf-8") as f:
  writer=csv.DictWriter(f,fieldnames=["subject","relation","object","chunk"])
  writer.writeheader();writer.writerows(g["edges"])
 print(f"Exported {len(g['edges'])} relationships to graph-edges.csv")

"""Actual offline CPU qualification on generated portfolio data only."""
import argparse
from contextlib import closing
import json
from pathlib import Path
from time import perf_counter
import numpy as np
from app import connect, ingest,query
from benchmark import QUESTIONS
from onnx_embedder import MiniLMOnnx, MODEL_ID, MODEL_REVISION, MODEL_SHA256, TOKENIZER_SHA256, MODEL_BYTES

def run(directory):
    import onnxruntime,tokenizers
    start=perf_counter()
    model=MiniLMOnnx(directory)
    loaded=perf_counter()-start
    texts=["The customer requested a refund for the purchase.",
           "A shopper wants their money back.",
           "The satellite orbits a distant planet."]
    sample=model.encode(texts)
    similar=float(sample[0]@sample[1]); unrelated=float(sample[0]@sample[2])
    assert sample.shape==(3,384) and np.isfinite(sample).all() and np.allclose(np.linalg.norm(sample,axis=1),1,atol=1e-5)
    assert similar>unrelated
    results={}
    with closing(connect(":memory:")) as c:
        for p in sorted(Path(__file__).with_name("data").glob("*.txt")):
            ingest(c,"benchmark",p.name,p.read_bytes())
        for method in ("lexical","hybrid","neural","neural_hybrid"):
            rows=[]; start=perf_counter()
            for q,gold in QUESTIONS:
                r=query(c,"benchmark",q,method,2,embedder=model)
                got={s["name"] for s in r["sources"]}
                rows.append(dict(question=q,expected=sorted(gold),retrieved=sorted(got),
                                 recall_at_2=len(gold&got)/len(gold)))
            results[method]=dict(mean_recall_at_2=sum(r["recall_at_2"] for r in rows)/len(rows),
                                 seconds=round(perf_counter()-start,4),questions=rows)
    return dict(model=MODEL_ID,revision=MODEL_REVISION,license="Apache-2.0",
                model_sha256=MODEL_SHA256,tokenizer_sha256=TOKENIZER_SHA256,model_bytes=MODEL_BYTES,
                runtime=dict(onnxruntime=onnxruntime.__version__,tokenizers=tokenizers.__version__,numpy=np.__version__,
                             providers=model.session.get_providers()),load_seconds=round(loaded,4),
                shape=list(sample.shape),finite=bool(np.isfinite(sample).all()),
                max_norm_error=float(np.max(np.abs(np.linalg.norm(sample,axis=1)-1))),
                semantic_similarity=similar,unrelated_similarity=unrelated,
                benchmark=results,scope="Five hand-authored synthetic questions, CPU only; not general evaluation.")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("model_dir")
    print(json.dumps(run(p.parse_args().model_dir),indent=2))

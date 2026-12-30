"""Exact pinned public MiniLM-L6-v2 CPU ONNX sentence embeddings, offline.

No remote model code, no Torch, no downloads in this module. External operator
chooses the local directory; this adapter checks exact known file digests.
"""
from hashlib import sha256
from pathlib import Path

MODEL_REVISION="e9a7bebe3474e74e8193da1a05abb5b5291dcb6a"
MODEL_ID="sentence-transformers/all-MiniLM-L6-v2"
MODEL_SHA256="6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452"
TOKENIZER_SHA256="be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037"
MODEL_BYTES=90405214

def _verify(path, digest, max_bytes, *, exact=None):
    if not path.is_file() or path.stat().st_size>max_bytes or (exact is not None and path.stat().st_size!=exact):
        raise ValueError("Missing or unexpected pinned model file")
    h=sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk)
    if h.hexdigest()!=digest:raise ValueError("Model file hash mismatch")

class MiniLMOnnx:
    """Pinned model produces exactly 384 dimensions by masked mean and L2 norm."""
    def __init__(self, directory):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        p=Path(directory)
        _verify(p/"model.onnx",MODEL_SHA256,MODEL_BYTES,exact=MODEL_BYTES)
        _verify(p/"tokenizer.json",TOKENIZER_SHA256,2_000_000)
        options=ort.SessionOptions()
        options.intra_op_num_threads=2;options.inter_op_num_threads=1
        self.session=ort.InferenceSession(str(p/"model.onnx"),sess_options=options,
                                          providers=["CPUExecutionProvider"])
        if self.session.get_providers()!=["CPUExecutionProvider"]:
            raise ValueError("CPU-only execution required")
        if [(x.name,x.type) for x in self.session.get_inputs()]!=[
            ("input_ids","tensor(int64)"),("attention_mask","tensor(int64)"),("token_type_ids","tensor(int64)")]:
            raise ValueError("Unexpected model input schema")
        outputs=self.session.get_outputs()
        if len(outputs)!=1 or outputs[0].name!="last_hidden_state" or outputs[0].shape[-1]!=384:
            raise ValueError("Unexpected model output schema")
        self.tokenizer=Tokenizer.from_file(str(p/"tokenizer.json"))
        if self.tokenizer.token_to_id("[PAD]")!=0:raise ValueError("Unexpected pad token")
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding(pad_id=0,pad_token="[PAD]",length=None)

    def encode(self, texts, *, normalize_embeddings=True,convert_to_numpy=True,show_progress_bar=False):
        import numpy as np
        if (type(texts) is not list or not 1<=len(texts)<=2001
                or any(type(t) is not str or not 1<=len(t)<=800 for t in texts)
                or normalize_embeddings is not True or convert_to_numpy is not True):
            raise ValueError("Invalid embedding inputs")
        vectors=[]
        for offset in range(0,len(texts),16):
            enc=self.tokenizer.encode_batch(texts[offset:offset+16])
            ids=np.asarray([x.ids for x in enc],dtype=np.int64)
            mask=np.asarray([x.attention_mask for x in enc],dtype=np.int64)
            types=np.asarray([x.type_ids for x in enc],dtype=np.int64)
            if ids.shape!=mask.shape or ids.shape!=types.shape or ids.ndim!=2 or not 1<=ids.shape[1]<=256 or not np.isin(mask,[0,1]).all():
                raise ValueError("Unexpected tokenization")
            hidden=self.session.run(["last_hidden_state"],{"input_ids":ids,"attention_mask":mask,"token_type_ids":types})[0]
            if hidden.shape!=(*ids.shape,384) or not np.isfinite(hidden).all():
                raise ValueError("Invalid hidden state")
            weights=mask[:,:,None].astype(np.float32)
            counts=weights.sum(axis=1)
            if (counts<=0).any():raise ValueError("Empty token mask")
            pooled=(hidden*weights).sum(axis=1)/counts
            norms=np.linalg.norm(pooled,axis=1,keepdims=True)
            if (norms<=0).any() or not np.isfinite(norms).all():raise ValueError("Invalid sentence vector")
            vectors.append(pooled/norms)
        result=np.concatenate(vectors,axis=0)
        if result.shape!=(len(texts),384) or not np.isfinite(result).all() or not np.allclose(np.linalg.norm(result,axis=1),1,atol=1e-5):
            raise ValueError("Invalid normalized embeddings")
        return result

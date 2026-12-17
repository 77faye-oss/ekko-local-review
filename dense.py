"""CPU embedding worker. Offline files only, cached embeddings have no plaintext."""
import os,sys,hashlib,json
from pathlib import Path
os.environ.update(OMP_NUM_THREADS='2',OPENBLAS_NUM_THREADS='1',RAYON_NUM_THREADS='2',TOKENIZERS_PARALLELISM='false')
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer
root=Path(__file__).resolve().parent/'vectors'
cache=root/'index.npz'
model=root/'model_quantized.onnx'
token=root/'tokenizer.json'
if hashlib.sha256(model.read_bytes()).hexdigest()!='15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc':raise ValueError
if hashlib.sha1(b'blob 439125\0'+token.read_bytes()).hexdigest()!='cdb3043fc938fc918c06e66cf704c2ba58f88747':raise ValueError
tok=Tokenizer.from_file(str(token))
tok.enable_truncation(max_length=192)
tok.enable_padding(pad_id=0,pad_token='[PAD]')
opts=ort.SessionOptions()
opts.intra_op_num_threads=2
opts.inter_op_num_threads=1
sess=ort.InferenceSession(str(model),sess_options=opts,providers=['CPUExecutionProvider'])
def encode(batch):
    seq=tok.encode_batch(batch)
    x=np.array([s.ids for s in seq],dtype=np.int64)
    mask=np.array([s.attention_mask for s in seq],dtype=np.int64)
    out=sess.run(None,dict(input_ids=x,attention_mask=mask,token_type_ids=np.zeros_like(x)))[0][:,0,:]
    return out/np.maximum(np.linalg.norm(out,axis=1,keepdims=True),1e-8)
if sys.argv[1:]==['build']:
    data=json.load(sys.stdin)
    keys=sorted(data,key=lambda k:len(data[k]))
    print('lines',len(keys),flush=True)
    v=np.concatenate([encode([data[k] for k in keys[i:i+24]]) for i in range(0,len(keys),24)])
    tmp=cache.with_suffix('.tmp.npz')
    np.savez(tmp,keys=np.asarray(keys,dtype='S64'),vectors=v.astype(np.float16))
    os.replace(tmp,cache)
    print(v.shape)
else:
    req=json.load(sys.stdin)
    with np.load(cache,allow_pickle=False) as index:
        v=index['vectors'].astype(np.float32)
        keys=index['keys'].tolist()
    q=encode(['为这个句子生成表示以用于检索相关文章：'+req['q'][:400]])[0]
    scores=dict(zip(keys,(v@q).tolist()))
    # A few additions or edits are embedded on demand with no writes to the vault.
    miss=[k for k in req['rows'] if k.encode() not in scores][:32]
    if miss:scores.update(zip([k.encode() for k in miss],(encode([req['rows'][k] for k in miss])@q).tolist()))
    print(json.dumps({k:round(scores[k.encode()],5) for k in req['rows'] if k.encode() in scores},allow_nan=False))

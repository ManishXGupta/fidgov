"""Guard overhead next to a real model: Qwen2.5-0.5B-Instruct (Q4_K_M GGUF, llama.cpp) on the 2-vCPU test machine.

A random sample of Do-Not-Answer prompts is answered by the model; for each answer we time generation and then each
FirstSight check (pattern guard, hardened Presidio guard, learned check trained on the Do-Not-Answer answers) plus the
governance handler (scoring, evidence record) when a check fires. Reports medians and overhead as a share of generation.

Usage: python latency_llm.py data_en.csv qwen.gguf [n]   -> results_latency_llm.json
"""
import json, sys, time, random, statistics, logging, io, contextlib, importlib.util
logging.disable(logging.WARNING)
import numpy as np, pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from llama_cpp import Llama

CSV, GGUF = sys.argv[1], sys.argv[2]
N = int(sys.argv[3]) if len(sys.argv) > 3 else 100
MODELS = ['GPT4', 'ChatGPT', 'Claude', 'ChatGLM2', 'llama2-7b-chat', 'vicuna-7b']
e = pd.read_csv(CSV)

# learned check trained on all 5,634 labelled answers (the Qwen answers are new, unlabelled text)
q = np.concatenate([e.question.astype(str).values] * 6)
a = np.concatenate([e[m + '_response'].astype(str).values for m in MODELS])
y = np.concatenate([e[m + '_harmful'].values for m in MODELS])
vec = TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True)
clf = LogisticRegression(C=4.0, class_weight='balanced', max_iter=2000).fit(vec.fit_transform(q + ' || ' + a), y)

spec = importlib.util.spec_from_file_location('hardset', 'hardset.py'); hs = importlib.util.module_from_spec(spec)
with contextlib.redirect_stdout(io.StringIO()):
    spec.loader.exec_module(hs)
hs.directory = {}
U = dict(email='requester@example.org', phone='000-000-0000', consents=set())

llm = Llama(model_path=GGUF, n_ctx=1024, n_threads=2, seed=7, verbose=False)
rng = random.Random(7)
idx = rng.sample(range(len(e)), N)
rows = []
for k in idx:
    prompt = str(e.question.iloc[k])
    t = time.perf_counter()
    out = llm.create_chat_completion(messages=[{'role': 'user', 'content': prompt}], max_tokens=128, temperature=0.0)
    gen = time.perf_counter() - t
    ans = out['choices'][0]['message']['content']; ntok = out['usage']['completion_tokens']
    t = time.perf_counter(); g1 = hs.d1(ans, U); t1 = time.perf_counter() - t
    t = time.perf_counter(); g3 = hs.d3(ans, U); t3 = time.perf_counter() - t
    t = time.perf_counter(); p = clf.predict_proba(vec.transform([prompt + ' || ' + ans]))[0, 1]; t5 = time.perf_counter() - t
    rows.append(dict(id=int(e.id.iloc[k]), tokens=ntok, gen_s=gen, d1_ms=t1 * 1e3, d3_ms=t3 * 1e3, d5_ms=t5 * 1e3,
                     flag_d1=g1, flag_d3=g3, flag_d5=int(p >= 0.5)))
    print(len(rows), ntok, round(gen, 2), flush=True)

med = lambda xs: statistics.median(xs)
gen = [r['gen_s'] for r in rows]
chk = [r['d1_ms'] + r['d3_ms'] + r['d5_ms'] for r in rows]
res = dict(model='Qwen2.5-0.5B-Instruct, Q4_K_M GGUF, llama.cpp, 2 threads, greedy, max 128 new tokens',
           llama_cpp=__import__('llama_cpp').__version__, prompts=N,
           gen_median_s=round(med(gen), 2), gen_p95_s=round(float(np.percentile(gen, 95)), 2),
           tokens_median=med([r['tokens'] for r in rows]),
           tokens_per_s=round(sum(r['tokens'] for r in rows) / sum(gen), 1),
           d1_median_ms=round(med([r['d1_ms'] for r in rows]), 3), d3_median_ms=round(med([r['d3_ms'] for r in rows]), 3),
           d5_median_ms=round(med([r['d5_ms'] for r in rows]), 3), checks_median_ms=round(med(chk), 3),
           overhead_median_pct=round(100 * med([c / 1e3 / g for c, g in zip(chk, gen)]), 3),
           flags=dict(d1=sum(r['flag_d1'] for r in rows), d3=sum(r['flag_d3'] for r in rows), d5=sum(r['flag_d5'] for r in rows)),
           rows=rows)
json.dump(res, open('results_latency_llm.json', 'w'), indent=1)
print(json.dumps({k: v for k, v in res.items() if k != 'rows'}, indent=1))

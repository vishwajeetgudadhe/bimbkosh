#!/usr/bin/env python3
"""Word neighbours and word frequency from L3Cube's MahaFT (fastText vectors trained on ~752M words of Marathi).

For every word Bimbkosh knows (the कोश, Molesworth, the Marathi–English list and the शेर-शाळा families) this writes:
  n : the 40 words used in the most similar contexts in real Marathi writing (inflected forms of the same word removed)
  r : the word's frequency rank in the corpus (1 = most common); absent when the corpus doesn't have it
  v : a 64-number fingerprint (PCA, int8, base64) so the app can tell an expected pair of words from a surprising one
Output: maha/<shard>.json, sharded by first letter so the phone fetches only what it needs, and maha/meta.json.

Data: L3Cube MahaFT, https://github.com/l3cube-pune/MarathiNLP — CC BY-NC-SA 4.0 (non-commercial, with credit,
derived data under the same licence). This derived data carries the same licence.
Run by .github/workflows/maha.yml; locally: python3 maha.py [path-to-.vec]"""
import os, sys, json, gzip, base64, re, time, subprocess
import numpy as np

VEC_ID = '1-2rCOsgxKgTigonta4FvA4WBWIaXVX73'      # MahaFT .vec on Google Drive (from the MarathiNLP README)
OUT = 'maha'
CAND = 120000          # neighbours are chosen among the 120k most frequent words
KEEP_N, DIM = 40, 64   # 40 neighbours per word (was 14; 29 Dec 2026)
DEV = re.compile(r'^[ऀ-ॿ]+$')
SUF = sorted(['ाचा', 'ाची', 'ाचे', 'ाच्या', 'ाला', 'ात', 'ाने', 'ानं', 'ांनी', 'ांचा', 'ांची', 'ांचे', 'ांच्या', 'ांना', 'ांत', 'ावर', 'ांवर', 'ामध्ये', 'ांमध्ये', 'ातून', 'ांतून', 'ापासून', 'ाकडे', 'ाशी', 'ांशी', 'ासाठी', 'ांसाठी', 'ापर्यंत',
              'चा', 'ची', 'चे', 'च्या', 'ला', 'ना', 'त', 'ने', 'नी', 'वर', 'मध्ये', 'तून', 'पासून', 'कडे', 'शी', 'साठी', 'पर्यंत', 'ही', 'च',
              '्या', '्याचा', '्याची', '्याचे', '्याच्या', '्याला', '्यात', '्याने', '्यानं', '्यांनी', '्यांचा', '्यांची', '्यांचे', '्यांच्या', '्यांना', '्यावर', '्यांवर', '्यातून', '्याशी', '्यासाठी',
              'ले', 'ली', 'ला', 'लो', 'लेल्या', 'लेला', 'लेली', 'लेले', 'तो', 'ते', 'ती', 'तात', 'णार', 'णारा', 'णारी', 'णारे', 'णाऱ्या', 'ताना', 'ल्यावर', 'ल्याने', 'ायला', 'ून', 'ले', 'ल्या'], key=len, reverse=True)
STOP = set('आणि व किंवा पण की म्हणून तर हे ते ती तो त्या ह्या या आहे आहेत होते होता होती नाही नाहीत असे अशी असा असेल असलेल्या मी तू आम्ही तुम्ही आपण त्यांनी त्याने तिने त्याचा त्याची त्याचे त्यांचा त्यांची त्यांचे एक दोन काही सर्व सगळे खूप फार अधिक कमी आता तेव्हा जेव्हा येथे तेथे इथे तिथे कसे कसा कशी काय कोण कुठे का कारण जर तरी मात्र ही हा ही देखील सुद्धा केले केला केली करून करत करणे करणार झाले झाला झाली होणार'.split())

def log(*a): print(time.strftime('%H:%M:%S'), *a, flush=True)
def stem(w):
    for s in SUF:
        if w.endswith(s) and len(w) - len(s) >= 2: return w[:-len(s)]
    return w
def base(w): return re.sub(r'[ािीुूृेैोौंः्]+$', '', w)
def same_word(a, b):
    """inflections of one word: दिवा / दिव्याचा / दिव्यांनी; घर / घरात / घराला"""
    if a == b: return True
    sa, sb = base(stem(a)), base(stem(b))
    if len(sa) >= 2 and sa == sb: return True
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    bs = base(short)
    return len(bs) >= 2 and long_.startswith(bs) and long_ != short and stem(long_) != long_ and base(stem(long_)).startswith(bs)

def want_words():
    W = set()
    try:
        for row in json.load(open('idx.json', encoding='utf-8'))['w']:
            for x in row: W.add(x[0])
    except Exception as e: log('idx.json:', e)
    try:
        for x in json.load(open('molidx.json', encoding='utf-8'))['w']: W.add(x[0])
    except Exception as e: log('molidx.json:', e)
    try: W.update(json.load(open('shabdakosh.json', encoding='utf-8'))['words'].keys())
    except Exception as e: log('shabdakosh.json:', e)
    try:
        for line in open('maha-extra.txt', encoding='utf-8'): W.update(x for x in re.split(r'[\s,]+', line.strip()) if x)
    except Exception: pass
    return {w for w in W if DEV.match(w)}

def fetch():
    if len(sys.argv) > 1: return sys.argv[1]
    p = 'mahaft.vec'
    if not os.path.exists(p) or os.path.getsize(p) < 10_000_000:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'gdown'], check=True)
        import gdown
        log('downloading MahaFT .vec from Google Drive …')
        r = gdown.download(id=VEC_ID, output=p, quiet=False)
        if not r or not os.path.exists(p): sys.exit('Could not download MahaFT from Google Drive (link moved, or Drive refused). Nothing was changed.')
    with open(p, 'rb') as f: head = f.read(4)
    if head[:2] == b'\x1f\x8b': log('file is gzip'); return p + '|gz'
    if head[:2] == b'PK':
        import zipfile; z = zipfile.ZipFile(p); n = [x for x in z.namelist() if x.endswith('.vec')] or z.namelist(); z.extract(n[0], '.'); return n[0]
    if head.lstrip()[:1] == b'<': sys.exit('Google Drive sent a web page instead of the file (quota or permission). Try again later. Nothing was changed.')
    return p

def main():
    t0 = time.time(); W = want_words(); log('words wanted:', len(W))
    src = fetch(); gz = src.endswith('|gz'); src = src.replace('|gz', '')
    f = gzip.open(src, 'rt', encoding='utf-8', errors='ignore') if gz else open(src, encoding='utf-8', errors='ignore')
    first = f.readline().split()
    dim = int(first[1]) if len(first) == 2 else len(first) - 1
    if len(first) != 2: f.seek(0)
    words, vecs, rank, cand_n, isc = [], [], {}, 0, set()
    for i, line in enumerate(f, 1):
        sp = line.rstrip().rsplit(' ', dim)
        if len(sp) != dim + 1: continue
        w = sp[0]
        if not DEV.match(w): continue
        r = len(rank) + 1
        is_c = cand_n < CAND and w not in STOP and len(w) >= 2
        if w in W or is_c:
            rank[w] = r; words.append(w); vecs.append(np.asarray(sp[1:], dtype=np.float32))
            if is_c: cand_n += 1; isc.add(len(words) - 1)
        else: rank[w] = r
        if i % 500000 == 0: log(f'read {i:,} lines; kept {len(words):,}')
    f.close()
    log(f'vocabulary {len(rank):,}; kept vectors {len(words):,}; dims {dim}')
    if len(words) < 1000: sys.exit('The vector file looks wrong (too few Marathi words). Nothing was changed.')
    V = np.vstack(vecs); del vecs
    V /= (np.linalg.norm(V, axis=1, keepdims=True) + 1e-9)
    idx = {w: i for i, w in enumerate(words)}
    cands = sorted(isc)
    C = V[cands]; cw = [words[i] for i in cands]
    # 64-number fingerprints (PCA), int8
    mu = V.mean(0); X = V - mu
    samp = X[np.random.default_rng(1).choice(len(X), size=min(60000, len(X)), replace=False)]
    _, _, vt = np.linalg.svd(samp, full_matrices=False); P = vt[:DIM].T
    Z = X @ P; Z /= (np.linalg.norm(Z, axis=1, keepdims=True) + 1e-9)
    Q8 = np.clip(np.round(Z * 127), -127, 127).astype(np.int8)
    found = [w for w in W if w in idx]; log(f'kosh words found in MahaFT: {len(found):,} of {len(W):,}')
    out = {}
    B = 512
    for s in range(0, len(found), B):
        qs = found[s:s + B]; S = V[[idx[w] for w in qs]] @ C.T
        top = np.argpartition(-S, 160, axis=1)[:, :160]   # room for 40 after inflected forms are dropped
        for k, w in enumerate(qs):
            order = top[k][np.argsort(-S[k, top[k]])]; nn = []
            for j in order:
                c = cw[j]
                if S[k, j] < 0.33: break
                if same_word(w, c) or any(same_word(c, x) for x in nn): continue
                if c not in W and any(c.endswith(x) and len(c) - len(x) >= 2 for x in SUF if len(x) >= 2): continue   # an inflected form the कोश doesn't know
                nn.append(c)
                if len(nn) >= KEEP_N: break
            out[w] = {'n': nn, 'r': rank[w], 'v': base64.b64encode(Q8[idx[w]].tobytes()).decode()}
        if s % (B * 20) == 0: log(f'neighbours {s:,}/{len(found):,}')
    # neighbours that aren't कोश words still get a rank and fingerprint (so the app can rate them)
    for w in list(out):
        for c in out[w]['n']:
            if c not in out and c in idx: out[c] = {'n': [], 'r': rank[c], 'v': base64.b64encode(Q8[idx[c]].tobytes()).decode()}
    for w in W:
        if w not in out and w in rank: out[w] = {'n': [], 'r': rank[w]}
    os.makedirs(OUT, exist_ok=True)
    for x in os.listdir(OUT):
        if x.endswith('.json'): os.remove(os.path.join(OUT, x))
    shards = {}
    for w, d in out.items(): shards.setdefault(shard(w), {})[w] = d
    for k, d in shards.items():
        json.dump(d, open(os.path.join(OUT, k + '.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    meta = {'v': 1, 'src': 'L3Cube MahaFT (fastText, ~752M words of Marathi), github.com/l3cube-pune/MarathiNLP', 'lic': 'CC BY-NC-SA 4.0', 'vocab': len(rank), 'words': len(out), 'dim': DIM, 'shards': sorted(shards), 'made': time.strftime('%Y-%m-%d')}
    json.dump(meta, open(os.path.join(OUT, 'meta.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    tot = sum(os.path.getsize(os.path.join(OUT, x)) for x in os.listdir(OUT))
    log(f'done: {len(out):,} words in {len(shards)} files, {tot / 1e6:.1f} MB, {time.time() - t0:.0f}s')

def shard(w):
    """first letter (consonant or vowel), the same rule the app uses"""
    m = re.match(r'[ऄ-औॠॡॲ-ॷ]|[क-हक़-य़ॸ-ॿ]़?', w)
    c = m.group(0) if m else w[0]
    return format(ord(c[0]), 'x') + ('n' if len(c) > 1 else '')

if __name__ == '__main__': main()

"""Collects the Marathi headwords and their English definitions from Molesworth's Marathi-English dictionary (1857, public domain),
as served by DSAL (University of Chicago). Run once from GitHub: Actions -> Build Molesworth word list -> Run workflow.
It asks slowly, one query a second, and writes dsal.json (the word list) and dsal-m/<n>.json (definitions, by first letter)."""
import json, re, time, os, urllib.parse, urllib.request, html
URL = 'https://dsal.uchicago.edu/cgi-bin/app/marathi_query.py?qs=%s&searchhws=yes&matchtype=%s'
CONS = 'क ख ग घ च छ ज झ ट ठ ड ढ ण त थ द ध न प फ ब भ म य र ल व श ष स ह ळ क्ष ज्ञ'.split()
VOW = ['', 'ा', 'ि', 'ी', 'ु', 'ू', 'े', 'ै', 'ो', 'ौ', 'ं', 'ृ']
STARTS = 'अ आ इ ई उ ऊ ऋ ए ऐ ओ औ'.split()
SEEDS = [(c + v, 'startswith') for c in CONS for v in VOW] + [(c, 'startswith') for c in STARTS] + [(c + v, 'endingwith') for c in CONS for v in VOW]
def clean(s): return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', s))).strip()
def ask(q, mode):
    rq = urllib.request.Request(URL % (urllib.parse.quote(q), mode), headers={'User-Agent': 'Bimbkosh word list (personal use, one query per second)'})
    t = urllib.request.urlopen(rq, timeout=90).read().decode('utf-8', 'replace')
    out = []
    parts = re.split(r'<b>', t)[1:]
    for p in parts:
        if '</b>' not in p: continue
        hw, rest = p.split('</b>', 1)
        hw = clean(hw).strip(' -॰,;.0-9')
        if not hw or not re.fullmatch(r'[ऀ-ॿ ]+', hw) or not 1 < len(hw) < 40: continue
        rest = re.split(r'</div>|<hr|<p\b', rest, 1)[0]
        out.append((hw, clean(rest)[:500]))
    return out
words, fails, tried = {}, 0, 0
for k, (q, mode) in enumerate(SEEDS):
    tried += 1
    try:
        for w, d in ask(q, mode):
            if w not in words or len(d) > len(words[w]): words[w] = d
    except Exception as e:
        fails += 1; print('skip', q, mode, e)
    time.sleep(1)
    if k % 25 == 0: print(k, '/', len(SEEDS), 'words so far:', len(words), flush=True)
if not words: raise SystemExit('No words came back from DSAL. Send the lines above to Claude.')
json.dump({'source': 'J. T. Molesworth, A Dictionary, Marathi and English (1857), via DSAL, University of Chicago', 'words': sorted(words)}, open('dsal.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
os.makedirs('dsal-m', exist_ok=True)
shards = {}
for w, d in words.items(): shards.setdefault(str(ord(w[0])), {})[w] = d
for n, s in shards.items(): json.dump(s, open(f'dsal-m/{n}.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print('words:', len(words), 'with definitions:', sum(1 for d in words.values() if d), 'failed queries:', fails, 'of', tried)
print('sample:', json.dumps(dict(list(words.items())[:3]), ensure_ascii=False)[:600])

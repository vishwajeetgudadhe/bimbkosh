"""Collects Marathi headwords from the DSAL Molesworth dictionary (1857, public domain) into dsal.json.
Run once from GitHub: Actions -> Build Molesworth word list -> Run workflow. It asks slowly, one query a second."""
import json, re, time, urllib.parse, urllib.request, html
URL = 'https://dsal.uchicago.edu/cgi-bin/app/marathi_query.py?qs=%s&searchhws=yes&matchtype=%s'
CONS = 'क ख ग घ च छ ज झ ट ठ ड ढ ण त थ द ध न प फ ब भ म य र ल व श ष स ह ळ क्ष ज्ञ'.split()
VOW = ['', 'ा', 'ि', 'ी', 'ु', 'ू', 'े', 'ै', 'ो', 'ौ', 'ं']
SEEDS = [(c + v, 'endingwith') for c in CONS for v in VOW] + [(c, 'default') for c in 'अ आ इ ई उ ऊ ए ऐ ओ औ'.split() + CONS]
def ask(q, mode):
    rq = urllib.request.Request(URL % (urllib.parse.quote(q), mode), headers={'User-Agent': 'Bimbkosh word list (personal, one query per second)'})
    t = urllib.request.urlopen(rq, timeout=60).read().decode('utf-8', 'replace')
    return [html.unescape(re.sub(r'<[^>]+>', '', b)).strip() for b in re.findall(r'<b>(.*?)</b>', t, re.S)]
words, fails = set(), 0
for k, (q, mode) in enumerate(SEEDS):
    try:
        for w in ask(q, mode):
            w = w.strip(' -॰,;.')
            if w and re.fullmatch(r'[ऀ-ॿ]+', w) and 1 < len(w) < 30: words.add(w)
    except Exception as e:
        fails += 1; print('skip', q, e)
    time.sleep(1)
    if k % 50 == 0: print(k, len(SEEDS), len(words))
json.dump({'source': 'J. T. Molesworth, A Dictionary, Marathi and English (1857), via DSAL, University of Chicago', 'words': sorted(words)}, open('dsal.json', 'w', encoding='utf-8'), ensure_ascii=False)
print('words:', len(words), 'failed queries:', fails)

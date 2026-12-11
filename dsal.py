"""Builds Bimbkosh's big dictionary from DSAL (University of Chicago).
Run from GitHub: Actions -> Build Molesworth word list -> Run workflow.

This version collects J. T. Molesworth, A Dictionary, Marathi and English (1857, public domain),
whole entries with their meanings and usages, page by page. It keeps the word list you already
built (dsal.json "words" and dsal-m/<n>.json) and adds:
  dsal.json  "mol": every Molesworth headword
  dsal-m/mol-<a>-<b>.json: the entries, split by the first two letters of the word
It asks slowly, about one page a second. The log shows what it sees, so problems can be fixed.
Entries that run over a page break are joined; entries with the same spelling (homographs) are kept
together, separated by " ‖ "; the page footer is left out."""
import json, re, time, os, sys, urllib.parse, urllib.request, html

BASE = 'https://dsal.uchicago.edu/cgi-bin/app/molesworth_query.py'
PAGE_URLS = [BASE + '?page=%d', BASE + '?page=%d&searchhws=yes']
SEARCH_URL = BASE + '?qs=%s&searchhws=yes&matchtype=%s'
UA = {'User-Agent': 'Bimbkosh dictionary (personal use, about one request a second)'}
DEV = 'ऀ-ॿ'
FOOT = re.compile(r'\s*Page \d+ \(see page image\)[\s\S]*$')
STOPTXT = re.compile(r'(Previous Page|Next Page|Digital Dictionaries|Copyright|University of Chicago|Search options|Look up a word)', re.I)


def get(url):
    for k in range(3):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90).read().decode('utf-8', 'replace')
        except Exception as e:
            err = e; time.sleep(3 + 5 * k)
    raise err


def clean(s):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', s))).strip()


HEAD = [re.compile(p, re.S | re.I) for p in (
    r'<hw\b[^>]*>(.*?)</hw>',
    r'<(?:span|div|a)\b[^>]*class="[^"]*\bhw\b[^"]*"[^>]*>(.*?)</(?:span|div|a)>',
    r'<b\b[^>]*>(.*?)</b>',
    r'<strong\b[^>]*>(.*?)</strong>',
    r'<d\b[^>]*>(.*?)</d>')]
SPLIT = re.compile(r'<div\b[^>]*>|</div>|<p\b[^>]*>|</p>|<hr\b[^>]*>|<li\b[^>]*>|<tr\b[^>]*>|<br\s*/?>\s*(?:<br\s*/?>\s*)+', re.I)


def headword(raw):
    m = re.search(r'[%s]+(?:[ ‌‍-]?[%s]+)*' % (DEV, DEV), raw)
    if not m: return ''
    w = m.group(0).strip(' -॰०१२३४५६७८९')
    return w if 1 < len(w) < 40 else ''


def entries(page, lead=None):
    """-> list of [headword, text]; if lead is a list, text before the first headword (the end of
    the previous page's last entry) is appended to it."""
    page = re.sub(r'(?is)<(script|style|head|nav|form)\b.*?</\1>', ' ', page)
    out = []
    for blk in SPLIT.split(page):
        if not blk.strip(): continue
        txt = clean(blk)
        if not txt: continue
        hw = None
        for pat in HEAD:
            m = pat.search(blk)
            if m and not re.search(r'[A-Za-z%s]' % DEV, clean(blk[:m.start()]).strip(' 0-9.()[]')):
                hw = headword(clean(m.group(1)))
                if hw: rest = clean(blk[m.end():]); break
        if hw:
            out.append([hw, rest])
        elif out and not STOPTXT.search(txt) and len(out[-1][1]) < 6000:
            out[-1][1] = (out[-1][1] + ' ' + txt).strip()
        elif not out and lead is not None and not STOPTXT.search(txt) and re.search(r'[a-z]{3}', txt):
            lead.append(txt)
    return [[w, FOOT.sub('', re.sub(r'^[\s,:;-]+', '', d)).strip()[:3000]] for w, d in out]


def show(label, page, ents):
    body = re.sub(r'(?is)<(script|style|head)\b.*?</\1>', ' ', page)
    body = re.sub(r'\s+', ' ', body)
    i = body.find('<body'); body = body[i:] if i >= 0 else body
    print('---', label, '| entries read:', len(ents))
    print('raw page (start):', body[:2500])
    for w, d in ents[:5]: print('  ', w, '=>', d[:200])
    sys.stdout.flush()


MOL = {}
def keep(ents):
    """same spelling twice = two entries (homographs): keep both"""
    n = 0
    for w, d in ents:
        if w not in MOL: MOL[w] = d; n += 1
        elif d and d not in MOL[w] and MOL[w] not in d: MOL[w] = (MOL[w] + ' ‖ ' + d)[:6000]
        elif len(d) > len(MOL[w]): MOL[w] = d
    return n

# 1) page by page, if DSAL serves page views
mode = None
for url in PAGE_URLS:
    try:
        t = get(url % 50); e = entries(t); show('probe ' + (url % 50), t, e)
        if len(e) >= 5 and sum(1 for _, d in e if re.search(r'[A-Za-z]{3}', d)) >= 3:
            mode = url; break
    except Exception as ex:
        print('probe failed', url % 50, ex)
    time.sleep(1)

if mode:
    print('Using page view:', mode)
    empty, p, last = 0, 1, None
    while p <= 3000 and empty < 12:
        try:
            lead = []
            e = entries(get(mode % p), lead)
            if lead and last and last in MOL:
                tail = FOOT.sub('', ' '.join(lead)).strip()
                if tail and tail not in MOL[last]: MOL[last] = (MOL[last] + ' ' + tail)[:6000]
            new = keep(e)
            if e: last = e[-1][0]
            empty = empty + 1 if not e else 0
        except Exception as ex:
            print('skip page', p, ex); empty += 1
        if p % 25 == 0: print('page', p, 'entries so far:', len(MOL), flush=True)
        p += 1; time.sleep(1)

# 2) otherwise (or as well, to catch gaps) by search
if not mode or len(MOL) < 20000:
    CONS = 'क ख ग घ च छ ज झ ट ठ ड ढ ण त थ द ध न प फ ब भ म य र ल व श ष स ह ळ क्ष ज्ञ'.split()
    VOW = ['', 'ा', 'ि', 'ी', 'ु', 'ू', 'े', 'ै', 'ो', 'ौ', 'ं', 'ृ', '्']
    SEEDS = [c + v for c in CONS for v in VOW] + 'अ आ इ ई उ ऊ ऋ ए ऐ ओ औ'.split()
    print('Searching by first letters,', len(SEEDS), 'searches')
    first = True
    for k, q in enumerate(SEEDS):
        try:
            t = get(SEARCH_URL % (urllib.parse.quote(q), 'startswith')); e = entries(t)
            if first: show('search ' + q, t, e); first = False
            keep(e)
        except Exception as ex:
            print('skip', q, ex)
        if k % 25 == 0: print(k, '/', len(SEEDS), 'entries so far:', len(MOL), flush=True)
        time.sleep(1)

if len(MOL) < 1000:
    raise SystemExit('Only %d Molesworth entries came back. Copy the lines above (from the first "---") and send them to Claude.' % len(MOL))

old = {}
if os.path.exists('dsal.json'):
    try: old = json.load(open('dsal.json', encoding='utf-8'))
    except Exception: old = {}
old['mol'] = sorted(MOL)
old['mol_source'] = 'J. T. Molesworth, A Dictionary, Marathi and English (1857), via DSAL, University of Chicago'
json.dump(old, open('dsal.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
os.makedirs('dsal-m', exist_ok=True)
for f in os.listdir('dsal-m'):
    if f.startswith('mol-'): os.remove(os.path.join('dsal-m', f))
shards = {}
for w, d in MOL.items():
    key = '%d-%d' % (ord(w[0]), ord(w[1]) if len(w) > 1 else 0)
    shards.setdefault(key, {})[w] = d
for key, s in shards.items():
    json.dump(s, open('dsal-m/mol-%s.json' % key, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print('Molesworth entries:', len(MOL), 'with meanings:', sum(1 for d in MOL.values() if len(d) > 3), 'files:', len(shards))
for w in ['पायरव', 'तिरीप', 'घर', 'उंबरा']:
    print(' ', w, '=>', (MOL.get(w) or '(not found)')[:300])

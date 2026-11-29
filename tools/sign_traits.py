"""
띠·별자리 상세 페이지에 들어가는 '날마다 바뀌지 않는' 소개 글

    python3 tools/sign_traits.py        # tools/signs/*.json 형식 검사만

읽는 것: tools/signs/zodiac.json (12띠 성격·일과 돈·연애·궁합·투자 성향과 어울리는 호흡)
         tools/signs/star.json   (12별자리 성격·일과 돈·연애·궁합)
         tools/y2027/data_*.json (띠별 2027년 한 줄 요약)
쓰는 곳: tools/build_daily.py 가 zodiac/ · star/ · invest/ 상세 페이지에 넣음

궁합의 짝(삼합·육합·충·원진, 별자리의 원소·각도)은 아래 표에서 계산하고,
글은 json 에 띠마다 따로 써 둔다. 글을 고치면 이 파일을 한 번 돌려 형식을 확인할 것.
페이지 안에서 이 구간은 <!--fixed:start--> ~ <!--fixed:end--> 로 감싸는데,
tools/site_index.py 가 이 구간이 바뀐 날에만 검색엔진에 알린다.
"""
import json
import re

from site_common import ROOT, STAR, STAR_ORDER, ZODIAC, ZODIAC_ORDER, e

SIGNS = ROOT / 'tools' / 'signs'
BANNED = ['반드시', '틀림없이', '무조건', '100%', '운명적으로 정해', '진단', '처방', '복용', '꼭 사세요',
          '여자는', '남자는', '여자라면', '남자라면', '추천 종목', '매수하세요', '매도하세요']

# ── 띠: 지지 읽기, 오행, 시간, 방위, 음력 달 ──────────────
ZODIAC_FACTS = {
    'rat': ('자', '물(水)', '자시 · 밤 11시~새벽 1시', '정북', '음력 11월'),
    'ox': ('축', '흙(土)', '축시 · 새벽 1시~3시', '북북동', '음력 12월'),
    'tiger': ('인', '나무(木)', '인시 · 새벽 3시~5시', '동북동', '음력 1월'),
    'rabbit': ('묘', '나무(木)', '묘시 · 새벽 5시~아침 7시', '정동', '음력 2월'),
    'dragon': ('진', '흙(土)', '진시 · 아침 7시~9시', '동남동', '음력 3월'),
    'snake': ('사', '불(火)', '사시 · 오전 9시~11시', '남남동', '음력 4월'),
    'horse': ('오', '불(火)', '오시 · 오전 11시~오후 1시', '정남', '음력 5월'),
    'sheep': ('미', '흙(土)', '미시 · 오후 1시~3시', '남남서', '음력 6월'),
    'monkey': ('신', '쇠(金)', '신시 · 오후 3시~5시', '서남서', '음력 7월'),
    'rooster': ('유', '쇠(金)', '유시 · 오후 5시~7시', '정서', '음력 8월'),
    'dog': ('술', '흙(土)', '술시 · 저녁 7시~9시', '서북서', '음력 9월'),
    'pig': ('해', '물(水)', '해시 · 밤 9시~11시', '북북서', '음력 10월'),
}
ORDINALS = ['첫', '두', '세', '네', '다섯', '여섯', '일곱', '여덟', '아홉', '열', '열한', '열두']
# 원진: 자미 · 축오 · 인유 · 묘신 · 진해 · 사술
WONJIN = [(0, 7), (1, 6), (2, 9), (3, 8), (4, 11), (5, 10)]

# ── 별자리: 상징, 성질 ─────────────────────────────
STAR_SYMBOL = {
    'aries': '숫양', 'taurus': '황소', 'gemini': '쌍둥이', 'cancer': '게', 'leo': '사자', 'virgo': '이삭을 든 처녀',
    'libra': '저울', 'scorpio': '전갈', 'sagittarius': '활을 든 사수', 'capricorn': '바다염소',
    'aquarius': '물병을 든 사람', 'pisces': '두 마리 물고기',
}
MODALITY = ['계절을 여는 별자리 (활동궁)', '계절 한가운데의 별자리 (고정궁)', '계절을 넘기는 별자리 (변통궁)']


def zodiac_relations(key):
    """전통 명리의 띠 관계. 삼합(4칸·8칸), 육합(자축·인해·묘술·진유·사신·오미), 충(맞은편), 원진"""
    i = ZODIAC_ORDER.index(key)
    wonjin = next(b if a == i else a for a, b in WONJIN if i in (a, b))
    return {
        'samhap': [ZODIAC_ORDER[(i + 4) % 12], ZODIAC_ORDER[(i + 8) % 12]],
        'yukhap': ZODIAC_ORDER[(13 - i) % 12],
        'chung': ZODIAC_ORDER[(i + 6) % 12],
        'wonjin': ZODIAC_ORDER[wonjin],
    }


def star_relations(key):
    """같은 원소(120도), 어울리는 원소(60도), 박자가 다른 자리(90도), 마주 보는 자리(180도)"""
    i = STAR_ORDER.index(key)
    at = lambda n: STAR_ORDER[(i + n) % 12]
    return {'trine': [at(4), at(8)], 'sextile': [at(2), at(10)], 'square': [at(3), at(9)], 'opposite': at(6)}


def load(kind):
    rows = json.loads((SIGNS / f'{kind}.json').read_text(encoding='utf-8'))
    return {r['key']: r for r in rows}


def load_2027():
    out = {}
    for p in sorted((ROOT / 'tools' / 'y2027').glob('data_*.json')):
        for item in json.loads(p.read_text(encoding='utf-8')):
            out[item['key']] = item
    return out


# ── 형식 검사 ─────────────────────────────────

def n(s):
    return len(re.sub(r'\s+', ' ', s or '').strip())


TEXT_RULES = [('image', 8, 24), ('personality', 230, 420), ('work', 140, 280), ('love', 110, 260),
              ('match', 100, 220), ('friction', 100, 240)]


def check_common(kind, order, names, data, errors):
    if list(data) != order:
        errors.append(f'[{kind}] 항목 순서·개수가 다름: {list(data)}')
    for key, d in data.items():
        w = f'[{kind}:{key}]'
        for f, lo, hi in TEXT_RULES:
            L = n(d.get(f))
            if not lo <= L <= hi:
                errors.append(f'{w} {f} 길이 {L}자 (허용 {lo}~{hi})')
        kw = d.get('keywords') or []
        if len(kw) != 5 or len(set(kw)) != 5 or any(not 2 <= len(k) <= 6 for k in kw):
            errors.append(f'{w} keywords 는 서로 다른 5개, 각 2~6자')
        for f in ('strengths', 'cares'):
            items = d.get(f) or []
            if len(items) != 3:
                errors.append(f'{w} {f} 3개여야 함 (현재 {len(items)})')
            for t in items:
                if not 18 <= n(t) <= 60:
                    errors.append(f'{w} {f} 항목 길이 {n(t)}자 (허용 18~60): {t}')
        text = json.dumps(d, ensure_ascii=False)
        for b in BANNED:
            if b in text:
                errors.append(f'{w} 쓰지 않는 표현: {b}')
        if names[key] not in d.get('personality', ''):
            errors.append(f'{w} personality 에 이름({names[key]})이 없음')


def validate():
    errors = []
    zd, sd = load('zodiac'), load('star')
    zname = {k: ZODIAC[k][0] for k in ZODIAC_ORDER}
    sname = {k: STAR[k][0] for k in STAR_ORDER}
    check_common('zodiac', ZODIAC_ORDER, zname, zd, errors)
    check_common('star', STAR_ORDER, sname, sd, errors)

    for key, d in zd.items():
        w = f'[zodiac:{key}]'
        r = zodiac_relations(key)
        for k in r['samhap'] + [r['yukhap']]:
            if zname[k] not in d.get('match', ''):
                errors.append(f'{w} match 에 {zname[k]} 가 없음')
        for k in (r['chung'], r['wonjin']):
            if zname[k] not in d.get('friction', ''):
                errors.append(f'{w} friction 에 {zname[k]} 가 없음')
        inv = d.get('invest') or {}
        if not 90 <= n(inv.get('style')) <= 220:
            errors.append(f'{w} invest.style 길이 {n(inv.get("style"))}자 (허용 90~220)')
        for f in ('good', 'care'):
            items = inv.get(f) or []
            if len(items) != 2 or any(not 12 <= n(t) <= 45 for t in items):
                errors.append(f'{w} invest.{f} 는 2개, 각 12~45자')
        if not 100 <= n(inv.get('rhythm')) <= 200:
            errors.append(f'{w} invest.rhythm 길이 {n(inv.get("rhythm"))}자 (허용 100~200)')
        ask = inv.get('ask') or ''
        if not 12 <= n(ask) <= 40 or not ask.endswith('?'):
            errors.append(f'{w} invest.ask 는 12~40자의 물음 한 줄')

    for key, d in sd.items():
        w = f'[star:{key}]'
        r = star_relations(key)
        for k in r['trine'] + r['sextile']:
            if sname[k] not in d.get('match', ''):
                errors.append(f'{w} match 에 {sname[k]} 가 없음')
        for k in r['square'] + [r['opposite']]:
            if sname[k] not in d.get('friction', ''):
                errors.append(f'{w} friction 에 {sname[k]} 가 없음')

    # 같은 문장이 여러 페이지에 되풀이되면 페이지끼리 겹치는 글이 늘어난다
    seen = {}
    for kind, data in (('zodiac', zd), ('star', sd)):
        for key, d in data.items():
            inv = d.get('invest') or {}
            texts = [d.get(f, '') for f in ('personality', 'work', 'love', 'match', 'friction')]
            texts += [inv.get(f, '') for f in ('style', 'rhythm', 'ask')]
            texts += d.get('strengths', []) + d.get('cares', []) + inv.get('good', []) + inv.get('care', [])
            for t in texts:
                for sent in re.split(r'(?<=[.!?])\s+', t.strip()):
                    if n(sent) < 12:
                        continue
                    other = seen.setdefault(sent, f'{kind}:{key}')
                    if other != f'{kind}:{key}':
                        errors.append(f'[{kind}:{key}] {other} 와 같은 문장: {sent}')
    if errors:
        raise SystemExit('소개 글 형식 오류\n' + '\n'.join(errors))
    return zd, sd


# ── 페이지에 넣는 HTML ──────────────────────────

def _list(items):
    return ''.join(f'<li>{e(t)}</li>' for t in items)


def _links(keys, names, path):
    return ' · '.join(f'<a href="/{path}/{k}.html">{names[k]}</a>' for k in keys)


def _facts(rows):
    return ''.join(f'<li><b>{k}</b><span>{v}</span></li>' for k, v in rows)


def _body(name, d, josa, match_head, friction_head, facts, extra=''):
    """띠·별자리 공통 본문. josa 는 '는' 이나 '은' 자리에 들어갈 조사"""
    kw = ''.join(f'<span>#{e(k)}</span>' for k in d['keywords'])
    return f'''<!--fixed:start-->
        <section class="sign-about" id="sign-about" aria-labelledby="h-about">
            <div class="section-head"><h2 id="h-about">{name}{josa} 어떤 사람일까</h2><span>전해 내려오는 풀이</span></div>
            <p class="sign-image">{e(d['image'])}</p>
            <div class="ilju-keywords sign-keywords">{kw}</div>

            <section class="dream-section" aria-labelledby="h-pers">
                <h3 id="h-pers">{name} 성격</h3>
                <p>{e(d['personality'])}</p>
            </section>

            <div class="stem-lists">
                <section class="stem-list stem-list--good" aria-labelledby="h-str">
                    <h3 id="h-str">빛나는 점</h3>
                    <ul>{_list(d['strengths'])}</ul>
                </section>
                <section class="stem-list stem-list--care" aria-labelledby="h-care">
                    <h3 id="h-care">챙기면 좋은 점</h3>
                    <ul>{_list(d['cares'])}</ul>
                </section>
            </div>

            <section class="dream-section" aria-labelledby="h-work">
                <h3 id="h-work">{name}의 일과 돈</h3>
                <p>{e(d['work'])}</p>
            </section>
            <section class="dream-section" aria-labelledby="h-love">
                <h3 id="h-love">{name}의 연애·관계</h3>
                <p>{e(d['love'])}</p>
            </section>

            <div class="stem-lists">
                <section class="stem-list stem-list--good" aria-labelledby="h-match">
                    <h3 id="h-match">{match_head}</h3>
                    <p>{e(d['match'])}</p>
                </section>
                <section class="stem-list stem-list--care" aria-labelledby="h-fric">
                    <h3 id="h-fric">{friction_head}</h3>
                    <p>{e(d['friction'])}</p>
                </section>
            </div>

            <section class="dream-section" aria-labelledby="h-facts">
                <h3 id="h-facts">{name} 한눈에 보기</h3>
                <ul class="y27-list">{_facts(facts)}</ul>
            </section>{extra}
        </section>
        <!--fixed:end-->'''


def zodiac_about(key, d, y2027):
    name, hanja, _ = ZODIAC[key]
    names = {k: ZODIAC[k][0] for k in ZODIAC_ORDER}
    r = zodiac_relations(key)
    read, element, hours, direction, month = ZODIAC_FACTS[key]
    i = ZODIAC_ORDER.index(key)
    facts = [
        ('지지', f'{read}({hanja}) · 열두 지지의 {ORDINALS[i]} 번째'),
        ('오행', element),
        ('시간', hours),
        ('방위', direction),
        ('달', month),
    ]
    tag = y2027[key]['tag']
    line = f'2027년은 {name}에게 {e(tag)}예요.' if tag.endswith('해') else f'{e(tag)}.'
    extra = f'''

            <a class="promo" href="/2027/{key}.html">
                <div>
                    <h3>2027년 {name} 운세</h3>
                    <p>{line} 총운·재물·직장·연애와 출생연도별 흐름까지.</p>
                </div>
                <span class="arrow" aria-hidden="true">→</span>
            </a>'''
    return _body(name, d, '는',
                 f'잘 맞는 띠 · {_links(r["samhap"] + [r["yukhap"]], names, "zodiac")}',
                 f'박자가 다른 띠 · {_links([r["chung"], r["wonjin"]], names, "zodiac")}',
                 facts, extra)


def star_about(key, d):
    name, symbol, period, element, planet = STAR[key]
    names = {k: STAR[k][0] for k in STAR_ORDER}
    r = star_relations(key)
    i = STAR_ORDER.index(key)
    opp = r['opposite']
    facts = [
        ('기간', f'{period} · 열두 별자리의 {ORDINALS[i]} 번째'),
        ('상징', STAR_SYMBOL[key]),
        ('원소', f'{element}의 별자리'),
        ('수호성', planet),
        ('성질', MODALITY[i % 3]),
        ('맞은편', f'<a href="/star/{opp}.html">{names[opp]}</a>'),
    ]
    return _body(name, d, '는',
                 f'잘 맞는 별자리 · {_links(r["trine"], names, "star")}',
                 f'박자가 다른 별자리 · {_links(r["square"], names, "star")}',
                 facts)


def invest_about(key, d):
    name = ZODIAC[key][0]
    inv = d['invest']
    return f'''<!--fixed:start-->
        <section class="sign-about" id="sign-about" aria-labelledby="h-about">
            <div class="section-head"><h2 id="h-about">{name} 투자 성향</h2><span>재미로 보는 띠별 성향</span></div>
            <section class="dream-section sign-lead">
                <p>{e(inv['style'])}</p>
            </section>

            <div class="stem-lists">
                <section class="stem-list stem-list--good" aria-labelledby="h-good">
                    <h3 id="h-good">잘 맞는 습관</h3>
                    <ul>{_list(inv['good'])}</ul>
                </section>
                <section class="stem-list stem-list--care" aria-labelledby="h-care">
                    <h3 id="h-care">조심할 습관</h3>
                    <ul>{_list(inv['care'])}</ul>
                </section>
            </div>

            <section class="dream-section" aria-labelledby="h-rhythm">
                <h3 id="h-rhythm">{name}에게 어울리는 호흡</h3>
                <p>{e(inv['rhythm'])}</p>
            </section>

            <aside class="summary dream-advice" aria-label="{name}가 흔들릴 때 스스로에게 묻는 말">
                <div class="label">흔들릴 때 스스로에게 묻기</div>
                <p>{e(inv['ask'])}</p>
            </aside>

            <a class="promo promo--tight" href="/zodiac/{key}.html#sign-about">
                <div>
                    <h3>{name}는 어떤 사람일까</h3>
                    <p>{e(d['image'])} · 성격, 일과 돈, 잘 맞는 띠까지.</p>
                </div>
                <span class="arrow" aria-hidden="true">→</span>
            </a>
        </section>
        <!--fixed:end-->'''


if __name__ == '__main__':
    z, s = validate()
    print(f'띠 {len(z)}개, 별자리 {len(s)}개 형식 확인 완료')

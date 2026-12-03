"""
사이트맵 수정일 · RSS · 변경 주소 목록을 한 번에 관리

    python3 tools/site_index.py            # 생성기를 모두 돌린 뒤 마지막에 실행
    python3 tools/site_index.py --init     # 지금 상태를 기준점으로 저장 (수정일은 사이트맵 값 유지)

하는 일
    1) sitemap.xml 의 주소마다 본문(<body>~<footer>)의 해시를 tools/site_state.json 과 비교
    2) 본문이 실제로 바뀐 페이지만 lastmod 를 오늘로 바꿈 (푸터·메타만 바뀐 건 수정으로 치지 않음)
    3) feed.xml 을 새로 씀 — 가까운 날짜 페이지 몇 개 + 꿈해몽·일주·2027 같은 고정 글
    4) 알릴 주소를 tools/.changed_urls 에 적음 → tools/indexnow.py 가 읽어서 검색엔진에 알림

검색엔진에 알리는 기준 (should_notify)
    검색엔진이 이 사이트에서 하루에 가져가는 양은 몇 쪽뿐이라, 그 몫이 알찬 글로 가게 한다.
    - 고정 글(꿈해몽·일주·일간·2027·도구): 새로 생기거나 본문이 바뀌면 알림
    - 날짜 페이지(daily/<날짜>.html): 처음 생긴 날 한 번만
    - 첫 화면: 매일
    - 띠별·별자리·투자운 상세: 날마다 바뀌는 운세는 알리지 않고, 소개 글(성격·궁합·투자 성향)이
      바뀐 날에만 알림. 페이지 안의 <!--fixed:start--> ~ <!--fixed:end--> 구간으로 판단
    - 나머지 목록(별자리·투자운·날짜별): 알리지 않음
      (알리지 않는 페이지도 사이트맵에는 그대로 있고 수정일이 매일 갱신되므로 수집은 계속 됨)
"""
import argparse
import hashlib
import html
import json
import re
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
SITE = 'https://fortune.hongspot.com'
STATE = ROOT / 'tools' / 'site_state.json'
CHANGED = ROOT / 'tools' / '.changed_urls'
KST = timezone(timedelta(hours=9))
FEED_LIMIT = 30
FEED_DATES = 5        # 피드에 싣는 날짜 페이지 수 (가장 뒤 날짜부터)
# 날마다 본문이 통째로 바뀌는 상세 페이지 (띠별·별자리·투자운 12개씩)
ROTATING = ('/zodiac/', '/star/', '/invest/')
# 날마다 카드만 바뀌는 목록 페이지
HUBS = (f'{SITE}/', f'{SITE}/star.html', f'{SITE}/invest.html', f'{SITE}/daily/')
# 그중 매일 검색엔진에 알리는 것
NOTIFY_DAILY = (f'{SITE}/',)
DATE_PAGE = re.compile(r'/daily/\d{4}-\d{2}-\d{2}\.html$')
FIXED = re.compile(r'<!--fixed:start-->(.*?)<!--fixed:end-->', re.S)


def is_rotating(url):
    return any(p in url for p in ROTATING)


def is_date_page(url):
    return bool(DATE_PAGE.search(url))


def should_notify(url, is_new, fixed_changed=False):
    """바뀐 주소 가운데 IndexNow 로 알릴 것만 고른다 (기준은 파일 맨 위 설명)"""
    if is_rotating(url):
        return fixed_changed
    if is_date_page(url):
        return is_new
    if url in HUBS:
        return url in NOTIFY_DAILY
    return True


def file_for(url):
    path = url.replace(SITE, '').lstrip('/')
    if not path or path.endswith('/'):
        path += 'index.html'
    return ROOT / path


def body_hash(text):
    m = re.search(r'<body.*?(?=<footer|</body>)', text, re.S)
    body = m.group(0) if m else text
    body = re.sub(r'<script.*?</script>', '', body, flags=re.S)
    return hashlib.sha256(body.encode('utf-8')).hexdigest()[:16]


def fixed_hash(text):
    """날마다 바뀌지 않는 구간의 해시. 그런 구간이 없는 페이지는 None"""
    parts = FIXED.findall(text)
    return hashlib.sha256(''.join(parts).encode('utf-8')).hexdigest()[:16] if parts else None


def meta_of(text):
    title = re.search(r'<title>(.*?)</title>', text, re.S)
    desc = re.search(r'<meta name="description" content="(.*?)">', text, re.S)
    t = html.unescape(title.group(1)).split(' | ')[0].strip() if title else ''
    d = html.unescape(desc.group(1)).strip() if desc else ''
    return t, d


def published_of(text, fallback):
    m = re.search(r'"datePublished":"(\d{4}-\d{2}-\d{2})"', text)
    return m.group(1) if m else fallback


def write_feed(state, pages, now):
    # 날짜 페이지는 가장 뒤 날짜부터 몇 개만 싣고, 발행일은 처음 올린 날로 고정한다
    # (문구만 바뀔 때마다 새 글처럼 다시 올라가지 않게)
    dates = sorted((u for u in pages if u in state and is_date_page(u)), reverse=True)[:FEED_DATES]
    rows = [(published_of(pages[u], state[u]['lastmod']), u) for u in dates]
    # 나머지 자리는 고정 글. 날마다 바뀌는 상세·목록 페이지는 싣지 않는다
    rows += [(v['lastmod'], u) for u, v in state.items()
             if u in pages and not is_rotating(u) and not is_date_page(u) and u not in HUBS]
    # 같은 날이면 날짜 페이지 → 2027 → 꿈해몽 → 나머지 순, 그 안에서는 사이트맵에 적힌 순서
    weight = lambda u: 3 if is_date_page(u) else 2 if '/2027/' in u else 1 if '/dream/' in u else 0
    order = {u: i for i, u in enumerate(pages)}
    rows.sort(key=lambda r: (r[0], weight(r[1]), -order[r[1]]), reverse=True)
    items = ''
    for lastmod, url in rows[:FEED_LIMIT]:
        title, desc = meta_of(pages[url])
        y, m, d = map(int, lastmod.split('-'))
        pub = format_datetime(datetime(y, m, d, 0, 0, tzinfo=KST))
        items += (f'    <item>\n      <title>{escape(title)}</title>\n      <link>{escape(url)}</link>\n'
                  f'      <guid isPermaLink="true">{escape(url)}</guid>\n      <pubDate>{pub}</pubDate>\n'
                  f'      <description>{escape(desc)}</description>\n    </item>\n')
    feed = f'''<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>홍스팟 운세</title>
    <link>{SITE}/</link>
    <description>오늘의 띠별 운세, 사주 일주, 꿈해몽, 별자리, 2027년 신년운세까지 재미로 보는 운세 모음</description>
    <language>ko</language>
    <atom:link href="{SITE}/feed.xml" rel="self" type="application/rss+xml"/>
    <lastBuildDate>{format_datetime(now)}</lastBuildDate>
{items}  </channel>
</rss>
'''
    # 실린 글이 그대로면 고치지 않는다 (lastBuildDate 만 바뀌어 커밋되는 일이 없게)
    out = ROOT / 'feed.xml'
    no_date = lambda s: re.sub(r'<lastBuildDate>.*?</lastBuildDate>', '', s)
    if out.exists() and no_date(out.read_text(encoding='utf-8')) == no_date(feed):
        return
    out.write_text(feed, encoding='utf-8')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--init', action='store_true', help='현재 본문을 기준점으로 저장')
    ap.add_argument('--date', help='오늘 날짜 (기본: 한국시간 오늘)')
    args = ap.parse_args()
    now = datetime.now(KST)
    today = args.date or now.strftime('%Y-%m-%d')

    path = ROOT / 'sitemap.xml'
    sitemap = path.read_text(encoding='utf-8')
    old_lastmod = dict(re.findall(r'<loc>(.*?)</loc><lastmod>(.*?)</lastmod>', sitemap))
    state = json.loads(STATE.read_text(encoding='utf-8')) if STATE.exists() else {}

    pages, changed, new, fixed_changed, missing = {}, [], set(), set(), []
    for url in re.findall(r'<loc>(.*?)</loc>', sitemap):
        f = file_for(url.split('?')[0])
        if not f.exists():
            missing.append(url)
            continue
        text = f.read_text(encoding='utf-8')
        pages[url] = text
        h = body_hash(text)
        fh = fixed_hash(text)
        prev = state.get(url)
        if args.init:
            state[url] = {'hash': h, 'lastmod': old_lastmod.get(url, today)}
        elif not prev or prev['hash'] != h:
            state[url] = {'hash': h, 'lastmod': today}
            changed.append(url)
            if not prev:
                new.add(url)
            if fh and (not prev or prev.get('fixed') != fh):
                fixed_changed.add(url)
        if fh and url in state and (args.init or url in changed):
            state[url]['fixed'] = fh

    if missing:
        raise SystemExit(f'사이트맵에 있는데 파일이 없는 주소: {missing[:5]}')
    state = {u: v for u, v in state.items() if u in pages}
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=0, sort_keys=True) + '\n', encoding='utf-8')

    def fix(m):
        return f"<loc>{m.group(1)}</loc><lastmod>{state[m.group(1)]['lastmod']}</lastmod>"
    sitemap = re.sub(r'<loc>(.*?)</loc><lastmod>.*?</lastmod>', fix, sitemap)
    path.write_text(sitemap, encoding='utf-8')

    write_feed(state, pages, now)
    notify = [u for u in changed if should_notify(u, u in new, u in fixed_changed)]
    CHANGED.write_text('\n'.join(notify) + ('\n' if notify else ''), encoding='utf-8')
    print(f'사이트맵 {len(pages)}개, 바뀐 페이지 {len(changed)}개, 검색엔진에 알릴 주소 {len(notify)}개')


if __name__ == '__main__':
    main()

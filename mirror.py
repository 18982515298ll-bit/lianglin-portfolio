"""Mirror only published work. No administrator credentials or private requests."""
import concurrent.futures, hashlib, json, os, pathlib, re, shutil, time, urllib.request

source = 'https://lianglin-portfolio.vercel.app'
pages = 'https://18982515298ll-bit.github.io/lianglin-portfolio/'
template = pathlib.Path('template')
site = pathlib.Path('site')
marker = '<script id="published" type="application/json">'
def fetch(url):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                return response.read()
        except OSError:
            if attempt == 2: raise
            time.sleep(2**attempt)

def catalog():
    data = json.loads(fetch(source+'/api/catalog'))
    if data.get('admin') is not False or not isinstance(data.get('items'), list):
        raise ValueError('Public catalog unavailable')
    if not all(item['live'] is True for item in data['items']):
        raise ValueError('Unexpected draft')
    return data['items']

def encode(items):
    return json.dumps(items, ensure_ascii=False, separators=(',',':')).replace('<',r'\u003c')

def urls(items):
    for item in items:
        for file in item['files'] + ([item['cover']] if item.get('cover') else []):
            yield file['url']
            if file.get('poster'): yield file['poster']

def build():
    html = (template/'index.html').read_text()
    if marker not in html: return False
    items = catalog()
    serialized = encode(items)
    tag = hashlib.sha256(serialized.encode()).hexdigest()
    if os.getenv('EVENT') == 'schedule':
        try:
            if fetch(pages+'version.txt?t='+str(int(time.time()))).decode().strip() == tag:
                return False
        except OSError:
            pass
    site.mkdir()
    (site/'works').mkdir()
    for filename in ('portfolio.js','portfolio.css','globalping-check.txt'):
        shutil.copyfile(template/filename,site/filename)
    shutil.copytree(template/'media', site/'media')
    def copy(url):
        if not re.fullmatch(r'/(?:api/media/[a-f0-9-]{36}|[0-9]+\.webp|form\.mp4)',url):
            raise ValueError('Unsupported media path')
        dest = site/'works'/url.rsplit('/',1)[-1]
        local = template/'works'/dest.name
        if local.is_file():
            shutil.copyfile(local,dest)
        else:
            content = fetch(source+url)
            if not content: raise ValueError('Empty media')
            dest.write_bytes(content)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        list(pool.map(copy,set(urls(items))))
    if items != catalog(): raise RuntimeError('Catalog changed, keeping previous publication')
    before,after = html.split(marker,1)
    (site/'index.html').write_text(before+marker+serialized+'</script>'+after.split('</script>',1)[1])
    (site/'version.txt').write_text(tag+'\n')
    print('Public projects:',len(items))
    return True

if __name__ == '__main__':
    result = build()
    if 'GITHUB_OUTPUT' in os.environ:
        with open(os.environ['GITHUB_OUTPUT'],'a') as stream:
            print('publish='+str(result).lower(),file=stream)

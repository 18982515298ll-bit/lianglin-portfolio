"""Refresh the static site from the unauthenticated public catalog."""
import concurrent.futures, hashlib, json, os, pathlib, re, sys, time, urllib.request

source = 'https://lianglin-portfolio.vercel.app'
pages = 'https://18982515298ll-bit.github.io/lianglin-portfolio/'
site = pathlib.Path('site')
marker = '<script id="published" type="application/json">'
extensions = {'image/jpeg':'jpg','image/webp':'webp','image/png':'png','image/gif':'gif',
              'image/avif':'avif','application/pdf':'pdf','video/mp4':'mp4','video/webm':'webm'}

def fetch(url):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=90) as response:
                if not response.url.startswith(('https://lianglin-portfolio.vercel.app/',pages)):
                    raise ValueError('Unexpected redirect')
                return response.read()
        except OSError:
            if attempt == 2: raise
            time.sleep(2**attempt)

def catalog():
    data = json.loads(fetch(source+'/api/works'))
    if data.get('admin') is not False or not isinstance(data.get('items'), list):
        raise ValueError('Public catalog unavailable')
    if not all(item['live'] is True for item in data['items']):
        raise ValueError('Unexpected draft')
    return data['items']

def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(',',':')).replace('<',r'\u003c')

def version(items):
    return hashlib.sha256(encode(items).encode()).hexdigest()

def paths(items):
    assets = {}
    for item in items:
        for file in item['files'] + ([item['cover']] if item.get('cover') else []):
            for key,kind in [('url',file['type']),('poster','image/jpeg')]:
                url=file.get(key)
                if not url: continue
                if re.fullmatch(r'/api/media/[a-f0-9-]{36}',url):
                    name = url.split('/')[-1]+'.'+extensions[kind]
                elif re.fullmatch(r'/(?:[0-9]+\.webp|form\.mp4)',url):
                    name = url[1:]
                else:
                    raise ValueError('Unsupported asset path')
                assets[url]='works/'+name
    return assets

def update():
    html=(site/'index.html').read_text()
    before,after=html.split(marker,1)
    items = catalog()
    assets = paths(items)
    (site/'works').mkdir(exist_ok=True)
    def copy(url):
        dest = site/assets[url]
        if dest.is_file() and dest.stat().st_size: return
        content = fetch(source+url)
        if not content or content.lstrip()[:20].lower().startswith((b'<!doctype',b'<html')):
            raise ValueError('Media unavailable')
        dest.write_bytes(content)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        list(pool.map(copy,assets))
    if items != catalog(): raise RuntimeError('Catalog changed, keeping previous publication')
    for file in (site/'works').iterdir():
        if file.is_file() and file.relative_to(site).as_posix() not in assets.values():
            file.unlink()
    data=encode({'items':items,'assets':assets})
    (site/'index.html').write_text(before+marker+data+'</script>'+after.split('</script>',1)[1])
    (site/'version.txt').write_text(version(items)+'\n')
    print('Published projects:',len(items),'Media:',len(assets))

if __name__=='__main__':
    if sys.argv[1]=='check':
        latest=version(catalog())
        try:
            changed=fetch(pages+'version.txt?t='+str(int(time.time()))).decode().strip()!=latest
        except OSError:
            changed=True
        print('Refresh needed:',changed)
        with open(os.environ['GITHUB_OUTPUT'],'a') as stream:
            print('changed='+str(changed).lower(),file=stream)
    elif sys.argv[1]=='update':
        update()

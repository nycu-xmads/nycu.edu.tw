"""從學程 Instagram 抓最近的貼文，存成 data/ig.json 與 ig/<id>.jpg，給後台「從 IG 匯入」使用。"""
import io, json, os, subprocess, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone

TOKEN = os.environ.get('IG_TOKEN', '').strip()
OUT = 'data/ig.json'
API = 'https://graph.instagram.com'

def get(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read()

def load_old():
    try:
        return json.load(open(OUT, encoding='utf-8'))
    except Exception:
        return {'posts': []}

def save(d):
    os.makedirs('data', exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
        f.write('\n')

def main():
    old = load_old()
    if not TOKEN:
        old['error'] = '尚未設定 IG_TOKEN（Instagram 金鑰）'
        save(old); print(old['error']); return
    # 每週一延長金鑰期限（金鑰需建立滿 24 小時才能延長）
    note = ''
    if datetime.now(timezone.utc).weekday() == 0 and datetime.now(timezone.utc).hour < 3:
        try:
            r = json.loads(get(f'{API}/refresh_access_token?grant_type=ig_refresh_token&access_token={urllib.parse.quote(TOKEN)}'))
            new = r.get('access_token', '')
            old['tokenExpires'] = time.strftime('%Y-%m-%d', time.gmtime(time.time() + int(r.get('expires_in', 0))))
            if new and new != TOKEN:
                pat = os.environ.get('SECRETS_PAT', '')
                if pat:
                    subprocess.run(['gh', 'secret', 'set', 'IG_TOKEN', '--repo', os.environ['GH_REPO'], '--body', new],
                                   check=True, env=dict(os.environ, GH_TOKEN=pat))
                else:
                    old.pop('tokenExpires', None)
                    note = 'Instagram 金鑰已更新但無法自動存回，請學程負責人重新設定 IG_TOKEN'
        except Exception as e:
            print('延長金鑰失敗：', e)
    fields = 'id,caption,media_type,media_url,thumbnail_url,permalink,timestamp,children{media_type,media_url,thumbnail_url}'
    try:
        data = json.loads(get(f'{API}/me/media?fields={urllib.parse.quote(fields)}&limit=20&access_token={urllib.parse.quote(TOKEN)}'))
    except urllib.error.HTTPError as e:
        body = e.read().decode('utf-8', 'replace')
        old['error'] = 'Instagram 金鑰已過期或無效，請學程負責人重新設定' if e.code in (400, 401, 403) else f'Instagram 回應錯誤 {e.code}'
        save(old); print(old['error'], body); sys.exit(1)
    from PIL import Image
    os.makedirs('ig', exist_ok=True)
    posts = []
    for m in data.get('data', []):
        src = m.get('thumbnail_url') if m.get('media_type') == 'VIDEO' else m.get('media_url')
        if m.get('media_type') == 'CAROUSEL_ALBUM' and m.get('children', {}).get('data'):
            c = m['children']['data'][0]
            src = c.get('thumbnail_url') if c.get('media_type') == 'VIDEO' else c.get('media_url')
        img = f"ig/{m['id']}.jpg"
        if src and not os.path.exists(img):
            try:
                im = Image.open(io.BytesIO(get(src))).convert('RGB')
                im.thumbnail((1200, 1200))
                im.save(img, 'JPEG', quality=85)
            except Exception as e:
                print('圖片下載失敗', m['id'], e); img = ''
        elif not src:
            img = ''
        posts.append({'id': m['id'], 'permalink': m.get('permalink', ''), 'time': m.get('timestamp', ''),
                      'type': m.get('media_type', ''), 'caption': m.get('caption', ''), 'image': img})
    out = {'updated': datetime.now(timezone.utc).isoformat(timespec='minutes'), 'posts': posts}
    if old.get('tokenExpires'): out['tokenExpires'] = old['tokenExpires']
    if note: out['error'] = note
    # 貼文沒變就不更新時間，避免每 3 小時產生一次修改
    if [p['id'] for p in posts] == [p['id'] for p in old.get('posts', [])] and \
       [p['caption'] for p in posts] == [p['caption'] for p in old.get('posts', [])] and not note and not old.get('error'):
        print('沒有新貼文'); return
    save(out); print('貼文數', len(posts))

main()

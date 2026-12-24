#!/bin/bash
# What kinds of files does WhatsApp accept from another app's "Send"? Reads the manifest of the official app
# (whatsapp.com/android), nothing else.
mkdir -p out && cd out
UA="Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Mobile Safari/537.36"
DESK="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36"
echo start > facts.txt
for ua in "$UA" "$DESK"; do
  for u in https://www.whatsapp.com/android/ https://www.whatsapp.com/android/?lang=en https://www.whatsapp.com/download https://faq.whatsapp.com/1158717514796233/; do
    curl -sL -A "$ua" -H "Accept: text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8" -H "Accept-Language: en-US,en;q=0.9" -H "Sec-Fetch-Mode: navigate" -H "Sec-Fetch-Dest: document" -H "Sec-Fetch-Site: none" -H "Upgrade-Insecure-Requests: 1" "$u" -o /tmp/p.html -w "%{http_code} %{url_effective}\n" >> facts.txt
    echo "  $(wc -c < /tmp/p.html) bytes" >> facts.txt
    cat /tmp/p.html >> /tmp/page.html
    python3 - >> facts.txt <<'P'
import re, html
t = open('/tmp/p.html', encoding='utf-8', errors='replace').read()
print('  title:', re.findall(r'<title[^>]*>(.*?)</title>', t, re.S)[:1], '| apk words:', [t[max(0, m.start() - 90):m.end() + 20] for m in re.finditer(r'\.apk', t)][:2])
P
  done
done
head -c 700 /tmp/p.html >> facts.txt; echo >> facts.txt
url=$(python3 - <<'P'
import re, html
t = open('/tmp/page.html', encoding='utf-8', errors='replace').read()
t = html.unescape(t).replace('\\/', '/').replace('\\u0026', '&').replace('\\u003D', '=').replace('\\u003d', '=')
hits = re.findall(r'https://[^"\'\s<>\\]+\.apk[^"\'\s<>\\]*', t)
print(hits[0] if hits else '')
P
)
echo "found an address: ${url:0:80}" >> facts.txt
for u in "$url" https://www.whatsapp.com/android/current/WhatsApp.apk https://www.whatsapp.com/android/WhatsApp.apk; do
  [ -n "$u" ] || continue
  curl -sL -A "$UA" "$u" -o /tmp/wa.apk -w "%{http_code} %{size_download} %{content_type}\n" >> facts.txt
  unzip -l /tmp/wa.apk AndroidManifest.xml > /dev/null 2>&1 && break
done
ls -la /tmp/wa.apk >> facts.txt
B=$(ls -d $ANDROID_HOME/build-tools/* | sort -V | tail -1)
$B/aapt dump badging /tmp/wa.apk | grep -E "^package|sdkVersion|native-code" >> facts.txt
$B/aapt dump xmltree /tmp/wa.apk AndroidManifest.xml > /tmp/manifest.txt
python3 - >> facts.txt <<'P'
import re
# every intent-filter with SEND: which activity, which types
stack, activity, out = [], None, []
cur = None
for line in open('/tmp/manifest.txt', encoding='utf-8', errors='replace'):
    m = re.match(r'(\s*)E: ([\w-]+)', line)
    if m:
        depth, tag = len(m.group(1)), m.group(2)
        if cur and depth <= cur['depth']:
            out.append(cur); cur = None
        if tag in ('activity', 'activity-alias', 'service', 'receiver', 'provider'):
            activity = {'tag': tag, 'name': ''}
        if tag == 'intent-filter':
            cur = {'depth': depth, 'activity': activity, 'actions': [], 'types': [], 'other': []}
        last = tag
        continue
    m = re.search(r'A: android:(\w+)\([^)]*\)=(?:"([^"]*)"|(.*))', line)
    if m:
        key, val = m.group(1), m.group(2) if m.group(2) is not None else m.group(3)
        if last in ('activity', 'activity-alias', 'service', 'receiver', 'provider') and key == 'name' and not activity['name']:
            activity['name'] = val
        if cur:
            if last == 'action' and key == 'name': cur['actions'].append(val)
            elif last == 'data' and key == 'mimeType': cur['types'].append(val)
            elif last == 'data': cur['other'].append(key + '=' + val)
if cur: out.append(cur)
for f in out:
    if any('SEND' in a for a in f['actions']):
        print('\n', f['activity']['tag'], f['activity']['name'], '\n   actions:', ', '.join(f['actions']), '\n   types:', ', '.join(f['types']), '\n   other:', ', '.join(f['other']))
P
cat facts.txt

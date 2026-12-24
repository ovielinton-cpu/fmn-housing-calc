#!/bin/bash
# What kinds of files does WhatsApp accept from another app's "Send"? Reads the manifest of the official app
# (whatsapp.com/android), nothing else.
mkdir -p out && cd out
UA="Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0 Mobile Safari/537.36"
curl -sL -A "$UA" https://www.whatsapp.com/android/ -o /tmp/page.html
echo "page: $(wc -c < /tmp/page.html) bytes" > facts.txt
url=$(python3 - <<'P'
import re, html
t = open('/tmp/page.html', encoding='utf-8', errors='replace').read()
t = html.unescape(t).replace('\\/', '/').replace('\\u0026', '&')
hits = re.findall(r'https://[^"\'\s<>\\]+\.apk[^"\'\s<>\\]*', t)
print(hits[0] if hits else '')
P
)
echo "found an address: ${url:0:80}" >> facts.txt
curl -sL -A "$UA" "$url" -o /tmp/wa.apk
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

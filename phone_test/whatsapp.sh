#!/bin/bash
# whatsapp.sh FILE: the official app from whatsapp.com, to see whether it opens from our "Send" (no account, no message)
UA="Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Mobile Safari/537.36"
mkdir -p "$(dirname "$1")"
curl -sL -A "$UA" -H "Accept: text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8" -H "Accept-Language: en-US,en;q=0.9" -H "Sec-Fetch-Mode: navigate" -H "Sec-Fetch-Dest: document" -H "Sec-Fetch-Site: none" -H "Upgrade-Insecure-Requests: 1" "https://www.whatsapp.com/android/?lang=en" -o /tmp/wa.html
url=$(python3 - <<'P'
import re, html
t = html.unescape(open('/tmp/wa.html', encoding='utf-8', errors='replace').read()).replace('\\/', '/').replace('\\u0026', '&').replace('\\u003D', '=').replace('\\u003d', '=')
hits = re.findall(r'https://[^"\'\s<>\\]+\.apk[^"\'\s<>\\]*', t)
print(hits[0] if hits else '')
P
)
echo "address: ${url:0:60}"
curl -sL -A "$UA" "$url" -o /tmp/wa.apk -w "%{http_code} %{size_download}\n"
unzip -l /tmp/wa.apk AndroidManifest.xml > /dev/null 2>&1 && mv /tmp/wa.apk "$1"
ls -la "$1"

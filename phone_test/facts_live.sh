#!/bin/bash
# The rules of live Ajo's place, tried on Firebase's own test server.
mkdir -p out; exec > >(tee out/facts_live.txt) 2>&1; date
for v in 4.11.2 4.11.0 4.7.2; do curl -fsS -o db.jar https://storage.googleapis.com/firebase-preview-drop/emulator/firebase-database-emulator-v$v.jar && echo "test server $v" && break; done
java -version 2>&1 | head -1
java -jar db.jar --host 127.0.0.1 --port 9000 > out/db.log 2>&1 &
for i in $(seq 1 40); do curl -s -o /dev/null http://127.0.0.1:9000/.json?ns=demo-live && break; sleep 1; done
echo "rules: $(curl -s -X PUT -H 'Authorization: Bearer owner' --data-binary @phone_test/live/rules.json 'http://127.0.0.1:9000/.settings/rules.json?ns=demo-live')"
CODE=phone_test/live python3 phone_test/live/test_place.py 'http://127.0.0.1:9000/?ns=demo-live'; echo "exit $?"
curl -s -D - -o /dev/null 'http://127.0.0.1:9000/a/xxxxxxxxxxxxxxxxxxxxxx/v.json?ns=demo-live' | head -20
tail -20 out/db.log | cut -c1-300; date
echo "--- what a browser asks before it writes"; curl -s -D - -o /dev/null -X OPTIONS -H 'Origin: https://ovielinton-cpu.github.io' -H 'Access-Control-Request-Method: PUT' -H 'Access-Control-Request-Headers: content-type' 'http://127.0.0.1:9000/m/xxxxxxxxxxxxxxxxxxxxxx/yyyyyyyyyyyy.json?ns=demo-live&print=silent' | head -20

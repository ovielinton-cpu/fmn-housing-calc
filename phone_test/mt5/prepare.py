"""The helper for MT5, and a test copy of it that needs no account: made-up trades, but the real lock and the real way to the place."""
import json, re, sys
sys.path[:0] = ["phone_test/mt5", "."]
import datetime
import live_ajo as live, mt5_link as M
src = open("phone_test/mt5/Linton_Link.mq5", encoding="utf-8").read()
what = sys.argv[1]
if what == "make":
    link = M.new_link(datetime.datetime.now())
    post = live.Post()
    link = M.lay_down(post, link, {"0": (5, 12.5)})  # (without an account its number is 0)
    json.dump(link, open("link.json", "w"))
    test = M.helper(src, link["key"])

    def swap(old, new):
        global test
        assert test.count(old) == 1, (test.count(old), old)
        test = test.replace(old, new)
    # no account here: a name is made up for it, and it doesn't wait for the broker
    swap('if(!TerminalInfoInteger(TERMINAL_CONNECTED) || AccountInfoInteger(ACCOUNT_LOGIN) == 0) {', 'if(false) {')
    swap('   g_login = 0;\n   g_ready = true;', '   g_login = -1;\n   g_ready = true;')
    i = test.index("string Everything(int &count)")
    test = test[:i] + '''string Everything(int &count)
{
   count = 2;
   return "{\\"v\\":1,\\"acc\\":\\"3255\\",\\"srv\\":" + Words("Test \\"server\\" \\\\ 1") + ",\\"cur\\":\\"USC\\",\\"demo\\":1,\\"lev\\":2000,\\"bal\\":538.4,\\"eq\\":578.9,\\"off\\":0,\\"at\\":" + IntegerToString((long)TimeGMT()) + ",\\"open\\":[],\\"cash\\":[],\\"trades\\":[[101,\\"XAUUSDm\\",1," + Num(0.02, 3) + ",1798708000,1798715200," + Num(2650.123, 3) + "," + Num(2646.0, 3) + "," + Num(-8.49) + ",102430," + Words("SMC 5-step") + ",4,8.25,3],[104,\\"EURUSDm\\",-1,0.5,1798722400,1798744000,1.105,1.102,150,0," + Words("") + ",1,0,1]]}";
}
string Everything_(int &count)
''' + test[i + len("string Everything(int &count)\n"):]
    test = test.replace('   Send();\n   Paint();\n}', '   Send();\n   Paint();\n   Print("STATUS ", g_status, " limits ", g_limit_day, " ", g_limit_week);\n   if(!g_need || g_ended) { Print("TEST DONE"); TerminalClose(0); }\n}')
    open("Linton_Test.mq5", "w", encoding="utf-8").write(test)
    open("Linton_Link.mq5", "w", encoding="utf-8").write(M.helper(src, link["key"]))
    print("made; the address:", M.ADDRESS)
elif what == "look":
    link = json.load(open("link.json"))
    new, seen = M.look(live.Post(), link)
    print("CAME FROM MT5:", json.dumps(new, ensure_ascii=False)[:1500] if new else "nothing")
    good = any(one["trades"][0]["mod"] == "SMC 5-step" and one["trades"][0]["net"] == -8.49 and one["trades"][1]["mod"] == "By hand" and one["srv"] == 'Test "server" \\ 1' for one in new.values() if len(one["trades"]) == 2)
    print("THE WHOLE WAY WORKS" if good else "NOT YET")
elif what == "away":
    link = json.load(open("link.json"))
    M.take_away(live.Post(), link)
    print("cleaned")

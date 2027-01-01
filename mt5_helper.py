"""The helper that runs in MT5 and sends closed trades to the app. Made by build_tools/mt5/make.py from Linton_Link.mq5: change it there."""
SOURCE = r'''//+------------------------------------------------------------------+
//|                                                 Linton_Link.mq5  |
//|  Sends your closed trades from MT5 to your Linton Finance Hub.   |
//|                                                                  |
//|  It never trades and never touches your robots. Put it on a      |
//|  chart of its own. What it sends is locked with your code: only  |
//|  your app can read it. Trades made by hand come along too, also  |
//|  those from your phone: it reads the account.                    |
//|                                                                  |
//|  Once: Tools > Options > Expert Advisors (or Experts) > tick     |
//|  "Allow WebRequest for listed URL" and add                       |
//|  https://linton-live-default-rtdb.europe-west1.firebasedatabase.app
//+------------------------------------------------------------------+
#property copyright   "Linton Finance Hub"
#property link        "https://ovielinton-cpu.github.io/hub/"
#property version     "1.00"
#property description "Sends your closed trades to your Linton Finance Hub, with the name of the module that opened them."
#property description "It never trades. Put it on a chart of its own."

input string InpCode   = "";     // The code from your app (Trading, Link MT5)
input int    InpDays   = 365;    // At the start: trades of the last ... days
input bool   InpPush   = true;   // Tell my phone (MT5 push) when my loss limit is reached

#define WEB   "https://linton-live-default-rtdb.europe-west1.firebasedatabase.app"
#define MOST  600                // so many trades are sent, the newest first
#define EVERY 600                // with open trades: the account again after so many seconds

uchar    g_key[], g_lock[], g_seal[];
string   g_place = "", g_slot = "", g_status = "";
bool     g_need = true, g_ready = false, g_ended = false, g_trouble = false;
ulong    g_last = 0, g_wait = 0, g_asked = 0;
int      g_sent = 0, g_count = 0;
double   g_closed_today = 0, g_closed_week = 0, g_limit_day = 0, g_limit_week = 0;
datetime g_told_day = 0, g_told_week = 0, g_counted_on = 0, g_monday = 0;
long     g_login = 0;

//+------------------------------------------------------------------+
//| LETTERS, AND THE LOCK (the same as in the app)                    |
//+------------------------------------------------------------------+
void Bytes(const string text, uchar &out[])
{
   int n = StringToCharArray(text, out, 0, WHOLE_ARRAY, CP_UTF8);
   ArrayResize(out, n > 0 ? n - 1 : 0);                            // (without the zero at the end)
}

void Sha(const uchar &data[], uchar &out[])
{
   uchar none[];
   CryptEncode(CRYPT_HASH_SHA256, data, none, out);
}

void Mac(const uchar &key[], const uchar &data[], uchar &out[])    // HMAC-SHA256
{
   uchar inner[], outer[], h[];
   int n = ArraySize(data), m = ArraySize(key);
   ArrayResize(inner, 64 + n);
   ArrayResize(outer, 96);
   for(int i = 0; i < 64; i++)
   {
      int k = i < m ? key[i] : 0;
      inner[i] = (uchar)(k ^ 0x36);
      outer[i] = (uchar)(k ^ 0x5C);
   }
   if(n > 0) ArrayCopy(inner, data, 64, 0, n);
   Sha(inner, h);
   ArrayCopy(outer, h, 64, 0, 32);
   Sha(outer, out);
}

void Part(const string what, uchar &out[])
{
   uchar words[];
   Bytes("linton live ajo: " + what, words);
   Mac(g_key, words, out);
}

string Short(const uchar &data[])                                  // letters for an address: base64 without + / =
{
   uchar none[], out[];
   CryptEncode(CRYPT_BASE64, data, none, out);
   string text = CharArrayToString(out, 0, ArraySize(out), CP_UTF8);
   StringReplace(text, "+", "-");
   StringReplace(text, "/", "_");
   StringReplace(text, "=", "");
   return text;
}

bool Long(string text, uchar &out[])
{
   StringReplace(text, "-", "+");
   StringReplace(text, "_", "/");
   while(StringLen(text) % 4 != 0) text += "=";
   uchar none[], letters[];
   Bytes(text, letters);
   return CryptDecode(CRYPT_BASE64, letters, none, out) > 0;
}

void Mix(const uchar &nonce[], uchar &data[])                      // the data with a stream of chance over it
{
   uchar block[16], stream[];
   ArrayCopy(block, nonce, 0, 0, 12);
   int n = ArraySize(data);
   for(int at = 0, k = 0; at < n; at += 32, k++)
   {
      block[12] = (uchar)((k >> 24) & 0xFF);
      block[13] = (uchar)((k >> 16) & 0xFF);
      block[14] = (uchar)((k >> 8) & 0xFF);
      block[15] = (uchar)(k & 0xFF);
      Mac(g_lock, block, stream);
      for(int i = 0; i < 32 && at + i < n; i++) data[at + i] = (uchar)(data[at + i] ^ stream[i]);
   }
}

void Seal(const string kind, const uchar &nonce[], const uchar &body[], uchar &out[])
{
   uchar all[];
   Bytes(kind + "|", all);
   int n = ArraySize(all);
   ArrayResize(all, n + 12 + ArraySize(body));
   ArrayCopy(all, nonce, n, 0, 12);
   ArrayCopy(all, body, n + 12);
   Mac(g_seal, all, out);
}

string Locked(const string kind, const string text)
{
   static int turn = 0;
   uchar data[], nonce[], seal[], raw[], chance[];
   Bytes(text, data);
   Bytes(g_slot + "|" + IntegerToString((long)TimeLocal()) + "|" + IntegerToString((long)GetMicrosecondCount()) + "|" + IntegerToString(MathRand()) + "|" + IntegerToString(turn++) + "|" + DoubleToString(AccountInfoDouble(ACCOUNT_EQUITY), 2), chance);
   Mac(g_key, chance, nonce);
   ArrayResize(nonce, 12);
   Mix(nonce, data);
   Seal(kind, nonce, data, seal);
   int n = ArraySize(data);
   ArrayResize(raw, 1 + 12 + n + 16);
   raw[0] = 3;                                                     // 3: not pressed together
   ArrayCopy(raw, nonce, 1, 0, 12);
   ArrayCopy(raw, data, 13, 0, n);
   ArrayCopy(raw, seal, 13 + n, 0, 16);
   return Short(raw);
}

bool Unlocked(const string kind, const string text, string &out)
{
   uchar raw[], nonce[], body[], seal[];
   if(!Long(text, raw) || ArraySize(raw) < 30 || raw[0] != 3) return false;
   int n = ArraySize(raw) - 29;
   ArrayResize(nonce, 12);
   ArrayResize(body, n);
   ArrayCopy(nonce, raw, 0, 1, 12);
   ArrayCopy(body, raw, 0, 13, n);
   Seal(kind, nonce, body, seal);
   for(int i = 0; i < 16; i++) if(seal[i] != raw[13 + n + i]) return false;
   Mix(nonce, body);
   out = CharArrayToString(body, 0, n, CP_UTF8);
   return true;
}

//+------------------------------------------------------------------+
//| WHAT IS SENT                                                      |
//+------------------------------------------------------------------+
string Words(string text)                                          // a text as JSON wants it
{
   string out = "\"";
   int n = StringLen(text);
   for(int i = 0; i < n && i < 64; i++)
   {
      ushort c = StringGetCharacter(text, i);
      if(c < 32) continue;
      if(c == '"' || c == '\\') out += "\\";
      out += ShortToString(c);
   }
   return out + "\"";
}

string Num(const double x, const int digits = 2)
{
   if(!MathIsValidNumber(x)) return "0";
   string s = DoubleToString(x, digits);
   if(StringFind(s, ".") >= 0)                                     // 1.2300 -> 1.23
   {
      int n = StringLen(s);
      while(n > 1 && StringGetCharacter(s, n - 1) == '0') n--;
      if(StringGetCharacter(s, n - 1) == '.') n--;
      s = StringSubstr(s, 0, n);
   }
   return s;
}

int Digits_(const string symbol)
{
   int d = (int)SymbolInfoInteger(symbol, SYMBOL_DIGITS);
   return d > 0 && d < 9 ? d : 5;
}

bool StillOpen(const long id)
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
      if(PositionGetTicket(i) > 0 && PositionGetInteger(POSITION_IDENTIFIER) == id) return true;
   return false;
}

double Risk(const string symbol, const int side, const double lots, const double price, const double stop)
{
   double money = 0;
   if(stop <= 0 || lots <= 0 || price <= 0) return 0;
   if(!OrderCalcProfit(side > 0 ? ORDER_TYPE_BUY : ORDER_TYPE_SELL, symbol, lots, price, stop, money)) return 0;
   return money < 0 ? -money : 0;
}

// One closed trade: [id, symbol, 1 buy or -1 sell, lots, opened, closed, price in, price out, won or lost with all costs,
// magic number, comment of the order that opened it (the name of the module), why it was closed, money at risk at the start,
// who opened it (0 by hand on a PC, 1 on a phone, 2 in the browser, 3 a robot)]
string OneTrade(const long id, double &net, datetime &closed)
{
   net = 0;
   closed = 0;
   if(!HistorySelectByPosition(id)) return "";
   string symbol = "", comment = "";
   int side = 0;
   long magic = 0, why = 0, who = -1, order = 0;
   double in_lots = 0, in_value = 0, out_lots = 0, out_value = 0, stop = 0;
   datetime opened = 0;
   int n = HistoryDealsTotal();
   for(int i = 0; i < n; i++)
   {
      ulong d = HistoryDealGetTicket(i);
      if(d == 0) continue;
      long type = HistoryDealGetInteger(d, DEAL_TYPE), entry = HistoryDealGetInteger(d, DEAL_ENTRY);
      net += HistoryDealGetDouble(d, DEAL_PROFIT) + HistoryDealGetDouble(d, DEAL_SWAP) + HistoryDealGetDouble(d, DEAL_COMMISSION) + HistoryDealGetDouble(d, DEAL_FEE);
      if(type != DEAL_TYPE_BUY && type != DEAL_TYPE_SELL) continue;
      double lots = HistoryDealGetDouble(d, DEAL_VOLUME), price = HistoryDealGetDouble(d, DEAL_PRICE);
      datetime when = (datetime)HistoryDealGetInteger(d, DEAL_TIME);
      if(symbol == "") symbol = HistoryDealGetString(d, DEAL_SYMBOL);
      if(entry == DEAL_ENTRY_IN)
      {
         if(side == 0)
         {
            side = type == DEAL_TYPE_BUY ? 1 : -1;
            opened = when;
            magic = HistoryDealGetInteger(d, DEAL_MAGIC);
            comment = HistoryDealGetString(d, DEAL_COMMENT);
            order = HistoryDealGetInteger(d, DEAL_ORDER);
            who = HistoryDealGetInteger(d, DEAL_REASON);
         }
         in_lots += lots;
         in_value += lots * price;
      }
      else
      {
         if(side == 0) { side = type == DEAL_TYPE_BUY ? -1 : 1; opened = when; magic = HistoryDealGetInteger(d, DEAL_MAGIC); }
         out_lots += lots;
         out_value += lots * price;
         if(when >= closed) { closed = when; why = HistoryDealGetInteger(d, DEAL_REASON); }
      }
   }
   if(symbol == "" || side == 0 || out_lots <= 0) return "";
   if(order > 0 && HistoryOrderSelect((ulong)order))
   {
      if(comment == "") comment = HistoryOrderGetString((ulong)order, ORDER_COMMENT);
      if(magic == 0) magic = HistoryOrderGetInteger((ulong)order, ORDER_MAGIC);
      stop = HistoryOrderGetDouble((ulong)order, ORDER_SL);
   }
   int dig = Digits_(symbol);
   double began = in_lots > 0 ? in_value / in_lots : 0, ended = out_value / out_lots, size = in_lots > 0 ? in_lots : out_lots;
   return "[" + IntegerToString(id) + "," + Words(symbol) + "," + IntegerToString(side) + "," + Num(size, 3) + "," + IntegerToString((long)opened) + "," + IntegerToString((long)closed) + "," + Num(began, dig) + "," + Num(ended, dig) + ","
          + Num(net) + "," + IntegerToString(magic) + "," + Words(comment) + "," + IntegerToString(why) + "," + Num(Risk(symbol, side, size, began, stop)) + "," + IntegerToString(who) + "]";
}

string OpenTrades()
{
   string out = "";
   int n = PositionsTotal(), k = 0;
   for(int i = 0; i < n && k < 60; i++)
   {
      if(PositionGetTicket(i) == 0) continue;
      string symbol = PositionGetString(POSITION_SYMBOL);
      int dig = Digits_(symbol), side = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? 1 : -1;
      out += (k++ > 0 ? "," : "") + "[" + IntegerToString(PositionGetInteger(POSITION_IDENTIFIER)) + "," + Words(symbol) + "," + IntegerToString(side) + "," + Num(PositionGetDouble(POSITION_VOLUME), 3) + "," + IntegerToString(PositionGetInteger(POSITION_TIME)) + "," + Num(PositionGetDouble(POSITION_PRICE_OPEN), dig) + ","
             + Num(PositionGetDouble(POSITION_PROFIT) + PositionGetDouble(POSITION_SWAP)) + "," + IntegerToString(PositionGetInteger(POSITION_MAGIC)) + "," + Words(PositionGetString(POSITION_COMMENT)) + "]";
   }
   return out;
}

string Everything(int &count)
{
   datetime now = TimeCurrent(), end = now + 2 * 86400, from = now - (datetime)(MathMax(1, MathMin(InpDays, 3650))) * 86400;
   if(!HistorySelect(from, end)) { count = -1; return ""; }
   long ids[];
   int n = 0, total = HistoryDealsTotal(), moves = 0;
   string cash = "";
   ArrayResize(ids, 0, MOST);
   for(int i = total - 1; i >= 0; i--)                             // the newest first
   {
      ulong d = HistoryDealGetTicket(i);
      if(d == 0) continue;
      long type = HistoryDealGetInteger(d, DEAL_TYPE), entry = HistoryDealGetInteger(d, DEAL_ENTRY);
      if(type == DEAL_TYPE_BALANCE && moves < 60)                  // money put in, or taken out
         cash += (moves++ > 0 ? "," : "") + "[" + IntegerToString((long)d) + "," + IntegerToString(HistoryDealGetInteger(d, DEAL_TIME)) + "," + Num(HistoryDealGetDouble(d, DEAL_PROFIT)) + "]";
      if((type != DEAL_TYPE_BUY && type != DEAL_TYPE_SELL) || entry == DEAL_ENTRY_IN || n >= MOST) continue;
      long id = HistoryDealGetInteger(d, DEAL_POSITION_ID);
      bool known = false;
      for(int k = n - 1; k >= 0 && !known; k--) known = ids[k] == id;
      if(known) continue;
      ArrayResize(ids, n + 1, MOST);
      ids[n++] = id;
   }
   datetime today = now - now % 86400;
   MqlDateTime t;
   TimeToStruct(now, t);
   datetime monday = today - ((t.day_of_week + 6) % 7) * 86400;
   string trades = "";
   count = 0;
   g_closed_today = g_closed_week = 0;
   for(int k = 0; k < n; k++)
   {
      if(StillOpen(ids[k])) continue;                              // only a part of it was closed: it comes when it is over
      double net;
      datetime closed;
      string one = OneTrade(ids[k], net, closed);
      if(one == "") continue;
      if(closed >= today) g_closed_today += net;
      if(closed >= monday) g_closed_week += net;
      trades += (count++ > 0 ? "," : "") + one;
   }
   g_counted_on = today;
   g_monday = monday;
   int ahead = (int)MathRound((double)(TimeTradeServer() - TimeGMT()) / 900.0) * 900;   // the clock of the broker
   return "{\"v\":1,\"acc\":" + Words(Short()) + ",\"srv\":" + Words(AccountInfoString(ACCOUNT_SERVER)) + ",\"cur\":" + Words(AccountInfoString(ACCOUNT_CURRENCY))
          + ",\"demo\":" + (AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_REAL ? "0" : "1") + ",\"lev\":" + IntegerToString(AccountInfoInteger(ACCOUNT_LEVERAGE)) + ",\"bal\":" + Num(AccountInfoDouble(ACCOUNT_BALANCE)) + ",\"eq\":" + Num(AccountInfoDouble(ACCOUNT_EQUITY))
          + ",\"off\":" + IntegerToString(ahead) + ",\"at\":" + IntegerToString((long)TimeGMT()) + ",\"open\":[" + OpenTrades() + "],\"cash\":[" + cash + "],\"trades\":[" + trades + "]}";
}

//+------------------------------------------------------------------+
//| GOING THERE                                                       |
//+------------------------------------------------------------------+
int Ask(const string method, const string path, const string body, string &answer)
{
   char data[], got[];
   string back = "";
   if(body != "")
   {
      int n = StringToCharArray(body, data, 0, WHOLE_ARRAY, CP_UTF8);
      ArrayResize(data, n > 0 ? n - 1 : 0);
   }
   ResetLastError();
   int code = WebRequest(method, WEB + "/" + path, "Content-Type: application/json\r\n", 15000, data, got, back), error = GetLastError();
   answer = code == -1 ? IntegerToString(error) : ArraySize(got) > 0 ? CharArrayToString(got, 0, WHOLE_ARRAY, CP_UTF8) : "";   // (an empty answer would be an error of its own)
   return code;
}

void Send()
{
   int count = 0;
   string all = Everything(count);
   if(count < 0) { Later("MT5 is still loading its history."); return; }
   string answer, body = "{\"t\":{\".sv\":\"timestamp\"},\"d\":\"" + Locked("t", all) + "\"}";
   int code = Ask("PUT", "r/" + g_place + "/" + g_slot + ".json?print=silent", body, answer);
   g_trouble = false;
   if(code == 200 || code == 204)
   {
      g_need = false;
      g_wait = 0;
      g_count = count;
      g_sent++;
      g_status = "Linked. " + IntegerToString(count) + " closed trades are in your app.\nLast sent: " + TimeToString(TimeLocal(), TIME_DATE | TIME_MINUTES);
      if(g_sent == 1) Print("Linton Link: ", count, " trades sent. From now on every closed trade goes to the app.");
   }
   else if(code == 401 || code == 403)
   {
      g_ended = true;
      g_status = "The app doesn't know this code (any more).\nOpen Trading, Link MT5 in the app, and use the code you see there.";
      Print("Linton Link: the code is not known (", code, "). ", answer);
   }
   else if(code == -1 && answer == "4014")
   {
      g_trouble = true;
      Later("One step is missing:\nTools > Options > Expert Advisors (or Experts) > tick \"Allow WebRequest for listed URL\" and add\n" + WEB);
   }
   else Later("No answer from the internet (" + IntegerToString(code) + ", " + StringSubstr(answer, 0, 60) + "). It tries again by itself.");
}

void Later(const string why)
{
   g_wait = g_wait == 0 ? 15 : MathMin(g_wait * 2, 300);
   if(g_trouble) g_wait = 10;
   if(g_status != why) Print("Linton Link: ", why);
   g_status = why;
}

double Found(const string text, const string name)
{
   int at = StringFind(text, "\"" + name + "\":");
   return at < 0 ? 0 : StringToDouble(StringSubstr(text, at + StringLen(name) + 3, 20));
}

string Short()                                                     // the last four digits of the account: that is all the app gets to know
{
   string login = IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN));
   return StringSubstr(login, MathMax(0, StringLen(login) - 4));
}

bool Limits()                                                      // the loss limits that you typed in, in the app, for this account
{
   string answer, text;
   int code = Ask("GET", "a/" + g_place + "/d.json", "", answer);
   if(code != 200) return false;
   StringReplace(answer, "\"", "");
   if(!Unlocked("s", answer, text)) return true;                   // (there are none)
   g_limit_day = Found(text, "day " + Short());
   g_limit_week = Found(text, "week " + Short());
   return true;
}

void Watch()                                                       // is a limit reached?
{
   if(g_limit_day <= 0 && g_limit_week <= 0) return;
   datetime now = TimeCurrent(), today = now - now % 86400;
   if(today != g_counted_on) { g_need = true; return; }            // a new day: count again
   double open_now = AccountInfoDouble(ACCOUNT_PROFIT), day = g_closed_today + open_now, week = g_closed_week + open_now;
   string money = " " + AccountInfoString(ACCOUNT_CURRENCY);
   if(g_limit_day > 0 && day <= -g_limit_day && g_told_day != today)
   {
      g_told_day = today;
      Tell("Loss limit for today reached: " + DoubleToString(day, 2) + money + ". Time to stop.");
   }
   if(g_limit_week > 0 && week <= -g_limit_week && g_told_week != g_monday)
   {
      g_told_week = g_monday;
      Tell("Loss limit for this week reached: " + DoubleToString(week, 2) + money + ". Time to stop.");
   }
}

void Tell(const string words)
{
   Print("Linton Link: ", words);
   if(InpPush) SendNotification(words);
}

void Paint()
{
   Comment("LINTON FINANCE HUB\n" + g_status + "\nThis helper never trades.");
}

//+------------------------------------------------------------------+
//| MT5 CALLS THESE                                                   |
//+------------------------------------------------------------------+
int OnInit()
{
   string code = InpCode;
   StringTrimLeft(code);
   StringTrimRight(code);
   Bytes(code, g_key);
   g_status = "One moment ...";
   if(MQLInfoInteger(MQL_TESTER)) { Print("Linton Link works on a live chart, not in the strategy tester."); return INIT_SUCCEEDED; }
   if(StringLen(code) != 22)
   {
      g_status = "The code is missing. Open Trading, Link MT5 in the app:\nthere you find the code, or this file with the code in it.";
      Paint();
      return INIT_SUCCEEDED;
   }
   uchar part[];
   MathSrand((int)GetTickCount());
   Part("lock", g_lock);
   Part("seal", g_seal);
   Part("place", part);
   ArrayResize(part, 16);
   g_place = Short(part);
   g_login = 0;
   g_ready = true;
   g_need = true;
   g_ended = false;
   g_last = g_wait = g_asked = 0;
   EventSetTimer(3);
   Paint();
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   EventKillTimer();
   Comment("");
}

void Account()                                                     // every account has a place of its own
{
   long login = AccountInfoInteger(ACCOUNT_LOGIN);
   if(login == g_login) return;
   uchar part[];
   Part("slot|" + IntegerToString(login) + "|" + AccountInfoString(ACCOUNT_SERVER), part);
   ArrayResize(part, 9);
   g_slot = Short(part);
   g_login = login;
   g_told_day = g_told_week = 0;
   g_need = true;
}

void OnTrade() { g_need = true; }

void OnTick() {}

void OnTimer()
{
   if(!g_ready || g_ended) return;
   if(!TerminalInfoInteger(TERMINAL_CONNECTED) || AccountInfoInteger(ACCOUNT_LOGIN) == 0) { g_status = "MT5 has no connection to your broker just now."; Paint(); return; }
   Account();
   ulong now = GetTickCount64() / 1000;
   if(now >= g_asked) g_asked = now + (Limits() ? 1800 : 60);
   Watch();
   if(!g_need && PositionsTotal() > 0 && now - g_last >= EVERY) g_need = true;
   if(!g_need || (g_last > 0 && now - g_last < MathMax((ulong)5, g_wait))) { Paint(); return; }
   g_last = now;
   Send();
   Paint();
}
//+------------------------------------------------------------------+
'''

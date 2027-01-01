"""The page "How to use the app": topics, each with a few steps and a button that leads to the right place.

The words stand in topics(), so that a new button needs only a new line there. main.py hands over what is needed of the
app itself (kit)."""
import flet as ft

import countries
import habits
import one_line
from brand import APP_NAME, HUB, ONLINE

GOLD, INK, SOFT = "#FFD54F", "#2A0845", "#D9CFE6"
PURPLE, DARK = "#4B0082", "#222222"  # on the white windows; at night main.py turns them light


def topics(personal=False, widget=True, online=False):
    """[(heading, [(id, icon, colour, title, what it is about, [steps], (page, words on the button) or None), ...]), ...]"""
    I, circle, an = ft.Icons, countries.circle(), countries.circle(an=True)
    home = countries.at_home()
    word = circle if circle != "Circle" else "savings group"
    out = [
        *([("This app on an iPhone", [
            ("iphone", I.ADD_TO_HOME_SCREEN_ROUNDED, "#80D8FF", "On your Home Screen", "Like any other app, also without internet", [
                "In Safari, tap the Share sign. On a newer iPhone, tap the three dots first. Then choose Add to Home Screen.",
                "Always open it from there. On the Home Screen your iPhone keeps your figures. What you write in Safari itself can be deleted after a week without a visit.",
                "Your figures are only on this phone, nowhere else. So save a backup file now and then: Tools, Backup & restore.",
                "Reminders show when you open the app: online, nothing can come while it is closed.",
                "It keeps itself up to date. A new version is there the next time you open it."], ("Tools", "Go to Tools"))])] if online else []),
        ("The first minutes", [
            ("start", I.ROCKET_LAUNCH_ROUNDED, GOLD, "Begin here", "Your money in ten seconds a day", [
                "Tap the yellow + at the bottom, choose Income, and write down what came in this month.",
                "Tap + again whenever you spend something: type the amount, tap a category, and tap Save expense.",
                f'Several at once? Write them in the line What for, for example "{one_line.example()}". With the microphone of your keyboard you can just say it.',
                "Home shows what is left this month, and how much a day is safe to spend. Your to-dos and repeating entries are taken off already.",
                "The money sign of your country is in Tools, Settings, Country and currency."], ("Home", "Go to Home")),
            ("correct", I.EDIT_ROUNDED, "#64B5F6", "Correct or delete an entry", "And find an old one", [
                "Open Money and tap the entry. Change what is wrong, and save.",
                "To delete it, tap the entry and then Delete. Undo brings it back.",
                "Tools, Search finds any entry of any month: type a word, a category or an amount.",
                "With an amount, tap Above or Below: then you see all that was more, or less. Between asks for a second amount, and Largest first puts the big ones at the top."], ("Money Tracker", "Go to Money")),
            *([] if online else [("receipts", I.RECEIPT_LONG_ROUNDED, "#FFAB91", "Photos of receipts", "Never look for one again", [
                "When you write something down, tap the little camera beside the bank charge. Take a photo, or choose one that is on your phone.",
                "For an entry that is there already: tap it in Money, and then Add a photo of the receipt.",
                "Tools, My receipts shows all of them, month by month. With PDF you send the receipts of a month to your office or your partner.",
                "The photos stay on your phone. In Backup & restore, leave With my receipts on: then they come along to a new phone."], ("Receipts", "Go to my receipts")),
            ("documents", I.BADGE_ROUNDED, "#80CBC4", "Your documents", ("NIN slip, driver's licence, voter's card, passport" if home else "ID card, driver's licence, passport and more"), [
                "Tools, My documents. Tap what it is, and take a photo of the front, then of the back. A photo or a PDF that is on your phone already will do as well.",
                "The app finds the card in the photo and cuts it out straight. When the gold line around it isn't right, pull the corners.",
                "Write down its number and the day it runs out. Then you copy the number with one tap, and your phone tells you in good time.",
                "Send a copy asks who it is for, and writes that across the copy with the day. So it is no use to anybody else.",
                "They stay on this phone. With a PIN (Tools, Settings, App lock) the app asks for it before it shows them. In Backup & restore they go into your backup file, locked with a word that you choose."], ("Documents", "Go to my documents"))]),
            ("favourites", I.PUSH_PIN_ROUNDED, "#F48FB1", "Your favourites on Home", "The four tools that you open most", [
                "On Home, tap Change beside the small pictures under your balance.",
                "Tap the tools you want, up to four, in the order you want them. Tap one again to take it away.",
                "When you choose none, Home shows none. Tools, My favourites on Home brings them back."], ("Home", "Go to Home")),
        ]),
        (f"Your {word}", [
            ("group", I.GROUPS_ROUNDED, "#CE93D8", f"Start {an} group" if circle != "Circle" else "Start a savings group", "For the one who keeps the list", [
                f"Open the {circle} page and tap Create a group.",
                "Write down how much each member pays, how often, and the first payment day.",
                "Type the names, one after the other. Somebody who saves with two hands is added twice.",
                "Tap Draw the order live, and the app draws who collects when. Or tap Set the order myself, for an order that you agreed on.",
                "In every round: tap a name when the money comes in. When the round is over, tap Advance to the next round. There you can also skip somebody, who then collects later."],
             ("Ajo Groups", f"Go to {circle}")),
            ("live", I.SENSORS_ROUNDED, "#FF8A80", "Make your group live", "For the admin: all members see it on their phones", [
                "Open your group, scroll down, and tap Go live.",
                "Send the link to your group chat. Members need no app: without it, and on an iPhone, the link opens in the browser.",
                "When somebody joins, the whole group says welcome. Members type their own bank account, and you approve it with one tap. You can also write it down yourself.",
                "When a member says “I have paid”, it stands at the top of your page. Look at the receipt, and look in your bank. Then tap Confirm: all members see the tick, and this one gets a receipt from the app.",
                "Under Options you decide whether a receipt is a must, make a new link, or stop the live group. Only you can change anything."],
             ("Ajo Groups", f"Go to {circle}")),
            ("member", I.PERSON_PIN_ROUNDED, "#80E8D0", "I am a member. What do I do?", "Follow your group, and say that you have paid", [
                "Tap the link that your admin sent you. It opens a page with your group. To have the group in this app too: copy the link, then open the " + circle + " page here and tap Join with a link." if online
                else "Tap the link that your admin sent you. It opens in this app, and on an iPhone in the browser.",
                "Choose your name, and the whole group says welcome. Now the page shows when it is your turn, and how much you pay.",
                "Under Where shall your money go? you type your own bank account, so that there is no mistake in it. The admin approves it.",
                "When you pay: tap Copy beside the bank account of the one who collects, and paste the number in your bank app. Check the name there before you send.",
                "Then tap I have paid. Add the bank's receipt, now or later: a screenshot" + (" or a photo" if online else ", a photo or a PDF") + ". Only the admin can open it, and it is deleted when your payment is confirmed.",
                "When the admin has confirmed it, tap My receipt. That is your proof, to save or to share.",
                *([] if online else ["Say yes when the app asks whether your phone shall tell you when it is your turn. Later you find this under Options."])], ("Ajo Groups", f"Go to {circle}")),
            ("draw", I.CASINO_ROUNDED, "#FFB74D", "Draw the order together", "Everybody watches it at the same moment", [
                "Write down the names, the amount and the first payment day. Then tap Draw the order live, and check the names.",
                "Choose All members, on their own phones. Then choose when: in 5 minutes, or at a time of your own.",
                "Send the link to your group chat. Who taps it sees the time run down, in the app or in the browser, also on an iPhone. You can send it again until the draw, and who has the app is reminded ten minutes before.",
                "Stay on the page of the group. The draw begins by itself, on all phones at the same moment.",
                "The order is saved for everybody. With Share the order you send a picture of it to the group chat."], None),
        ]),
        ("Plan your money", [
            ("calendar", I.CALENDAR_MONTH_ROUNDED, "#4DD0E1", "The money calendar", "What comes and what goes, day by day", [
                f"Tools, Money calendar. Your bills, paydays, to-dos, debts and {circle} rounds stand in it already: green comes in, red goes out.",
                "Tap a day to see what is on it, or to plan something for it.",
                "When your money may not reach until the next payday, those days are red. Home tells you ten days before.",
                "Put your salary, rent and bills under Repeating entries: the more the app knows, the better it looks ahead."], ("Calendar", "Go to the calendar")),
            ("own", I.DIAMOND_ROUNDED, "#B39DDB", "What I own, minus what I owe", "And for how many months it would last", [
                "Tools, What I own: type how much is in your bank account and how much cash you have. Land or a car can come too. Your savings goals, debts and groups are counted by themselves.",
                "What I have, minus What I owe, is Really mine. Once a month, tap a line and bring its amount up to date. Then you see whether it grows.",
                "If no salary came tells you for how many weeks or months your money would be enough. The app counts what you need in a month. Is it wrong? Type your own number.",
                "Fixed every month shows how much of your income is gone before you begin."], ("Standing", "Go to What I own")),
            ("budget", I.SAVINGS_ROUNDED, "#81C784", "Budgets, and what repeats", "Before the money is gone", [
                "Money, Budgets: set how much a month may go to Food, Transport and so on. The app warns you before it is used up.",
                "Tools, Repeating entries: rent, salary and bills are written down by themselves on their day.",
                "What you buy often can be one tap: the button at the top of the Money page, Quick Add shortcuts."], ("Money Tracker", "Go to Money")),
            ("todo", I.CHECKLIST_ROUNDED, "#90CAF9", "To-dos and savings goals", "What the salary is for", [
                "On Home, tap + Add beside To-do, and write down what you want to pay or buy this month. With a date, " + ("the app reminds you when you open it." if online else "your phone reminds you."),
                "Tick it when it is done. When you delete one, the app asks whether to write its amount down as an expense.",
                "A savings goal is there as well: name it, set the amount, and add to it whenever you can."], ("Home", "Go to Home")),
            ("debts", I.HANDSHAKE_ROUNDED, "#F48FB1", "Who owes who", "Debts, with reminders", [
                "Tools, Debts: write down who owes you, and whom you owe, with a date.",
                "When a part is paid back, tap the debt and write down the payment. You can also remind somebody on WhatsApp there.",
                "When the money shows up in Money with the same name and amount, the app marks the debt as paid.",
                "Before you borrow: What does a loan cost? shows what you pay every month, and the real interest. Some loans cost twice what they say.",
                "My plan out of debt shows which one to pay first, and in which month you are free."], ("Debts", "Go to Debts")),
            ("rates", I.CURRENCY_EXCHANGE_ROUNDED, "#AED581", "Today's rates", "Dollars, pounds, euros and many more", [
                "Tools, Today's rates shows what other money costs in yours, every day.",
                "Type an amount at the top, and choose from what into what you want to change it.",
                "Tap Change to choose which ones you see. The first three stand on Home" + (", and on the widget." if widget else "."),
                "You changed money, or got some from abroad? Tap The rate you really got, and type both amounts. You see what it cost you against the official rate."], ("Rates", "Go to the rates")),
        ]),
        ("Every morning", [
            ("weather", I.BEACH_ACCESS_ROUNDED, "#4FC3F7", "The weather", "When will it rain?", [
                "Tools, Weather: choose your state and your local government, or type the name of a town, also a part of a large one, like Festac or Wuse." if home else "Tools, Weather: choose your town. The app never looks where you are.",
                "Tap Add a place for one more, like the town where you work. At the top you go from one to the other. Tap its name in the picture to change it, or to take it out.",
                "You see the weather of this hour, and when rain comes. Below it, hour by hour, and the next days.",
                "A shower can fall two streets away and miss you. When the picture says rain and you see none, tap No rain here, and it is put right.",
                *([] if online else ["Switch on Tell me when it rains or Tell me when it is very hot, and your phone says so at 7 in the morning."]),
                "It also stands on Home" + (", with a line for each place, and on the widget: there the first two have room." if widget else ", with a line for each place."),
                "It works without internet, with the last forecast. A new one only comes while the app is open, so look in at least every second day."], ("Weather", "Go to the weather")),
        ]),
        ("Your business", [
            ("cash", I.MENU_BOOK_ROUNDED, GOLD, "Keep a petty cash book", "What each bird, goat or bag has cost you", [
                "Tools, Petty Cash Book: tap Start a book. Write down your capital, and how many you begin with, for example 100 birds.",
                "Tap Expense for everything you buy: food, drugs, transport. The app takes it off your capital, and shares all costs among your birds. That is the cost of one.",
                "Tap Died or sold when some die. The costs are then shared by fewer, so each one costs more. Write down there what you sell, too, and money for eggs or milk.",
                "Type a price under What would you earn, and you see your profit before you sell.",
                "With Share this book you send it to your partners: as a picture, a PDF or an Excel file. A backup file takes it to a new phone."], ("Cash Book", "Go to the cash book")),
        ]),
        ("For traders", [
            ("trading", I.CANDLESTICK_CHART_ROUNDED, "#81C784", "Forex trading", "Lot size, loss limit and journal", [
                "Tools, Forex trading, Lot size: choose gold, a pair or an index. Type your balance, the price where you get in, and your stop. You see how many lots, and what you would lose. It knows cent accounts too.",
                "Set a loss limit, for a day and for a week. Each account has its own. When it is reached, the app tells you to stop.",
                "Journal shows a month of green and red days. Tap a day or a trade to see more, and to write a note.",
                "EAs shows which EA or which strategy earns, and which one costs you money.",
                "Broker: write down what you put in and what you took out. Then you see what trading really brought you, in your own money.",
                "Market shows when London and New York are open, and the days of the big news" + ("." if online else ". With the bell, your phone tells you half an hour before."),
                "You don't trade? At the bottom of the page, tap Turn trading off."], ("Trading", "Go to trading")),
            ("mt5", I.LINK_ROUNDED, "#B39DDB", "Link MT5 to your journal", "Your trades write themselves down", [
                "You need MT5 on a PC, laptop or VPS once. Tools, Forex trading, Link MT5, and tap Begin.",
                "Send the helper to yourself. On the PC, in MT5: File, Open Data Folder, MQL5, Experts. Put the file in there, open it with a double click, and press F7.",
                "In MT5: Tools, Options, Expert Advisors (or Experts). Tick Allow WebRequest, and add the address that the app shows you.",
                "Drag Linton_Link onto a chart of its own. After a few seconds your trades are in the app, each with the name of the EA that opened it.",
                "You trade by hand, or on your phone? Those trades come too. Open MT5 on the PC now and then, and choose your strategy with one tap.",
                "The helper never trades, and it doesn't touch your EAs. Your trades travel locked: only your phone can read them."], ("MT5", "Go to the link")),
        ]),
        ("Keep going", [
            ("streak", I.LOCAL_FIRE_DEPARTMENT_ROUNDED, "#FFB74D", "Your streak and your galaxy", "Every success adds a world", [
                "Write something down every day, and your streak grows. Spent nothing? Tap Nothing today: that counts too.",
                "Every success adds a world to My galaxy: a week in a row, a goal that is full, a month within your budgets. " + f"There are {len(habits.WORLDS)} to discover.",
                "Tools, Savings challenges: put a little aside every day, or 52 weeks long, and tick it off.",
                "Tools, My week shows how this week compares, in a picture that you can share."], ("My Galaxy", "Go to my galaxy")),
            *([] if online else [("evening", I.NOTIFICATIONS_ACTIVE_ROUNDED, "#FFD54F", "Reminders and the evening question", "Answer right in the notification", [
                f'In the evening your phone asks what you spent. Tap Answer under the question, type for example "{one_line.example()}", and send it. Each one becomes an entry of its own.',
                "Spent nothing? Tap Nothing today. When you have written something down yourself that day, your phone doesn't ask.",
                "Tools, Settings, Evening question: switch it on or off, and choose the time. There you also see what became of the last question.",
                "Tools, Settings, Sound: one short sound, or a ring of 20 seconds, as loud as a call.",
                "Nothing comes? Try it with Tools, Settings, Try a reminder. Some phones put apps to sleep: allow this one under Battery, No restrictions."], ("Settings", "Go to Settings"))]),
            ("year", I.PLAY_CIRCLE_ROUNDED, "#FFB74D", "Your year as a show", "Your best month, and the day big money came", [
                "Tools, My year: tap Watch, and your year passes by, page after page. A tap goes on, a tap on the left edge goes back.",
                "At the end you can share it as a picture. Amounts are only on it when you switch them on.",
                "With the arrows you see the years before. Tap a month to open it in Money."], ("My Year", "Go to my year")),
            ("storm", I.ROCKET_LAUNCH_ROUNDED, "#FF8A65", "Bill Storm, the game", "Guard your galaxy against the bills", [
                "Tools, Bill Storm. Bills fly at your worlds. Tap one, and your cannon shoots it down before it lands.",
                "Never touch a bomb! It explodes, and takes points away. In January there is one, and every month brings more.",
                "Large ones take more than one shot. Every third month a debt comes: keep tapping, and it gets smaller until it is paid.",
                "Once a month your salary passes by. Catch it, and your shield gets stronger by 1. A bonus clears the whole sky.",
                "You begin with a shield of 3, and 1 more for every world that you have discovered. When it is gone, the game is over.",
                "Hits in a row count up to five times as much. How many months do you last?"], ("Bill Storm", "Play it now")),
            *([("widget", I.WIDGETS_ROUNDED, "#80D8FF", "The widget", "The app on your phone's own screen", [
                "Tools, Widget: your phone asks, and you tap Add. It takes about a quarter of your screen.",
                "It shows what is safe to spend today, the weather, the rates, and what comes next. The + on it opens a new entry at once.",
                "Its sky follows the clock: pink in the morning, turquoise from 10, red from 5 in the evening, and deep blue from 8 at night.",
                "Is it too small? Hold it and pull its lower edge down. Some phones can't do that: then pull it to Remove, and add it again from Tools.",
                "If you hide your amounts, the widget hides them too."], ("Tools", "Go to Tools"))] if widget else []),
        ]),
        ("Your records", [
            ("phone", I.PHONE_ANDROID_ROUNDED, "#64B5F6", "A new phone", "Take everything with you", [
                "On the old phone: Tools, Backup & restore, Save a backup file. Keep it in " + ("Files or iCloud" if online else "Google Drive") + ", or send it to yourself on WhatsApp as a document, not as a photo.",
                f"On the new phone: open {APP_NAME} (Android: from Google Play, iPhone: {HUB.split('//')[1].strip('/')}). There, tap Backup & restore, and Restore from a file.",
                "All three profiles, your groups, debts, cash books, trades, goals and to-dos come back. Live groups go on where they were."], ("Tools", "Go to Tools")),
            ("private", I.LOCK_ROUNDED, "#FF8A80", "Keep it private", "A PIN, and hidden amounts", [
                "Tools, Settings, App lock: set a PIN. The app asks for it every time.",
                "The eye on Home hides your amounts, for when somebody looks over your shoulder.",
                "Your figures stay on your phone. Only two things go online, when you ask for it, and both are locked: a group that you make live (nobody without its link can read it), and the trades that your own MT5 sends you."], ("Settings", "Go to Settings")),
            *([] if online else [("files", I.FOLDER_OPEN_ROUNDED, "#90CAF9", "PDF, Excel and Word files", "Read them, change them, send them", [
                "Tools, Office and PDF files: open a file from your phone. In WhatsApp you can also tap a file and choose this app.",
                "Two fingers make it larger. Tap a cell or a line to change it, or fill in a form.",
                "Save it, or send it on."], ("Office", "Go to the files"))]),
            ("look", I.AUTO_AWESOME_ROUNDED, "#B39DDB", "The look", "Bright or galaxy, moving or still", [
                "The moon on Home switches between the bright look and the night galaxy.",
                "The corners beside the moon clear the screen: only the galaxy is left, and the worlds you discovered come closer. A tap anywhere brings everything back.",
                "There, one finger moves a world and two fingers make it larger or smaller. Anywhere else your finger draws with shining stars.",
                "Does your phone feel slow? Tools, Settings, Motion effects: switch them off, and nothing moves any more."], ("Settings", "Go to Settings")),
        ]),
    ]
    if home:
        out.append(("For Nigeria", [
            ("salary", I.WORK_ROUNDED, "#FF8A65", "Salary, PAYE and housing", "What you take home", [
                "Tools, Salary and PAYE: type your basic salary and your allowances. The app takes off pension, NHF and tax, with the rules of the Nigeria Tax Act 2025.",
                "Tools, Housing upfront works out your housing money for the year.",
                "The results are estimates. Ask your HR department for the exact amount."], ("Salary", "Go to the salary"))]))
    if personal:
        out.append(("Only in your personal app", [
            ("alerts", I.SYNC_ROUNDED, "#81C784", "Bank alerts", "They write themselves down", [
                "Tools, Bank alerts: give the app the two permissions once.",
                "Every debit and credit alert then becomes an entry in Money by itself. Tap an entry to give it a better category or note; the app can remember that for the next time.",
                "A debit that fits a to-do ticks it off, and money from a member ticks the name in the group."], ("Tools", "Go to Tools"))]))
    return out


class Guide:
    def __init__(self, kit):
        self.kit = kit
        self.body = ft.Column([], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    def all(self):
        return topics(self.kit.personal(), self.kit.has_widget(), ONLINE)

    async def refresh(self):
        kit = self.kit
        self.body.controls = [
            kit.panel([kit.nav_row(ft.Icons.SCHOOL_ROUNDED, GOLD, "The short tour", "The app in one minute", lambda e: kit.tour())]),
            *[kit.panel([ft.Text(heading, color="white", size=15, weight=ft.FontWeight.BOLD), *[kit.nav_row(t[1], t[2], t[3], t[4], self.opener(t[0])) for t in rows]], spacing=8) for heading, rows in self.all()],
        ]
        kit.redraw()

    def opener(self, name):
        return lambda e: self.show(name)

    def show(self, name):
        """One topic, in a window."""
        kit = self.kit
        topic = next((t for _h, rows in self.all() for t in rows if t[0] == name), None)
        if topic is None:
            return
        _id, icon, colour, title, _about, steps, there = topic

        async def go(e):
            kit.page.pop_dialog()
            await (kit.play() if there[0] == "Bill Storm" else kit.open_page(there[0]))

        def step(n, words):
            return ft.Row([ft.Container(ft.Text(str(n), size=13, color="white", weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER), width=26, height=26, border_radius=13, bgcolor="#8E24AA", alignment=ft.Alignment(0, 0)),
                           ft.Text(words, size=14, color=DARK, expand=True)], spacing=11, vertical_alignment=ft.CrossAxisAlignment.START)
        kit.show_dialog(ft.AlertDialog(
            modal=False, scrollable=True, bgcolor="#FFFFFF",
            title=ft.Row([ft.Icon(icon, color=colour, size=26), ft.Text(title, color=PURPLE, size=19, weight=ft.FontWeight.BOLD, expand=True)], spacing=10),
            content=ft.Container(ft.Column([step(n + 1, words) for n, words in enumerate(steps)], spacing=13, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), width=310),
            actions=[ft.TextButton("Close", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE)),
                     *([ft.ElevatedButton(there[1], on_click=go, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))] if there else [])], actions_alignment=ft.MainAxisAlignment.END))
        kit.redraw()

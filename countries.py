"""Countries and their money: which sign stands in front of an amount, and how many decimals it can have.

The app asks once where you are. Everything that writes an amount asks this file. Nothing is ever converted: when you
choose another country, 5,000 stays 5,000 and only the sign changes.

The two tables come from the official list (Unicode CLDR 48). The signs are the ones people write there in our letters,
and only those that the app's own font has, because pictures and PDF files are drawn with it."""
import contextlib
import contextvars
import unicodedata

# code: (name, sign, decimals, size). size: about how many of them make one US dollar, as 1, 10, 100, 1000 or 10000.
# It is only used for the examples in empty boxes and for rounding "safe to spend a day".
CURRENCIES = {
    "AED": ("Emirati dirham", "AED", 2, 1),
    "AFN": ("Afghan afghani", "AFN", 2, 100),
    "ALL": ("Albanian lek", "Lek", 2, 100),
    "AMD": ("Armenian dram", "AMD", 2, 100),
    "AOA": ("Angolan kwanza", "Kz", 2, 1000),
    "ARS": ("Argentine peso", "$", 2, 1000),
    "AUD": ("Australian dollar", "$", 2, 1),
    "AWG": ("Aruban florin", "Afl.", 2, 1),
    "AZN": ("Azerbaijani manat", "AZN", 2, 1),
    "BAM": ("Bosnian convertible mark", "KM", 2, 1),
    "BBD": ("Barbadian dollar", "$", 2, 1),
    "BDT": ("Bangladeshi taka", "Tk", 2, 100),
    "BHD": ("Bahraini dinar", "BD", 3, 1),
    "BIF": ("Burundian franc", "FBu", 0, 1000),
    "BMD": ("Bermudan dollar", "$", 2, 1),
    "BND": ("Brunei dollar", "$", 2, 1),
    "BOB": ("Bolivian boliviano", "Bs", 2, 10),
    "BRL": ("Brazilian real", "R$", 2, 1),
    "BSD": ("Bahamian dollar", "$", 2, 1),
    "BTN": ("Bhutanese ngultrum", "Nu.", 2, 100),
    "BWP": ("Botswana pula", "P", 2, 10),
    "BYN": ("Belarusian ruble", "Br", 2, 1),
    "BZD": ("Belize dollar", "$", 2, 1),
    "CAD": ("Canadian dollar", "$", 2, 1),
    "CDF": ("Congolese franc", "FC", 2, 1000),
    "CHF": ("Swiss franc", "CHF", 2, 1),
    "CLP": ("Chilean peso", "$", 0, 1000),
    "CNY": ("Chinese yuan", "¥", 2, 10),
    "COP": ("Colombian peso", "$", 2, 1000),
    "CRC": ("Costa Rican colón", "₡", 2, 1000),
    "CUP": ("Cuban peso", "$", 2, 10),
    "CVE": ("Cape Verdean escudo", "Esc", 2, 100),
    "CZK": ("Czech koruna", "Kč", 2, 10),
    "DJF": ("Djiboutian franc", "Fdj", 0, 100),
    "DKK": ("Danish krone", "kr", 2, 10),
    "DOP": ("Dominican peso", "RD$", 2, 100),
    "DZD": ("Algerian dinar", "DA", 2, 100),
    "EGP": ("Egyptian pound", "E£", 2, 10),
    "ERN": ("Eritrean nakfa", "Nfk", 2, 10),
    "ETB": ("Ethiopian birr", "Br", 2, 100),
    "EUR": ("euro", "€", 2, 1),
    "FJD": ("Fijian dollar", "$", 2, 1),
    "FKP": ("Falkland Islands pound", "£", 2, 1),
    "GBP": ("British pound", "£", 2, 1),
    "GEL": ("Georgian lari", "GEL", 2, 1),
    "GHS": ("Ghanaian cedi", "GH₵", 2, 10),
    "GIP": ("Gibraltar pound", "£", 2, 1),
    "GMD": ("Gambian dalasi", "D", 2, 100),
    "GNF": ("Guinean franc", "FG", 0, 10000),
    "GTQ": ("Guatemalan quetzal", "Q", 2, 10),
    "GYD": ("Guyanese dollar", "$", 2, 100),
    "HKD": ("Hong Kong dollar", "HK$", 2, 10),
    "HNL": ("Honduran lempira", "L", 2, 10),
    "HTG": ("Haitian gourde", "G", 2, 100),
    "HUF": ("Hungarian forint", "Ft", 0, 100),
    "IDR": ("Indonesian rupiah", "Rp", 0, 10000),
    "ILS": ("Israeli shekel", "₪", 2, 1),
    "INR": ("Indian rupee", "₹", 2, 100),
    "IQD": ("Iraqi dinar", "IQD", 2, 1000),
    "IRR": ("Iranian rial", "IRR", 0, 10000),
    "ISK": ("Icelandic króna", "kr", 0, 100),
    "JMD": ("Jamaican dollar", "J$", 2, 100),
    "JOD": ("Jordanian dinar", "JD", 3, 1),
    "JPY": ("Japanese yen", "¥", 0, 100),
    "KES": ("Kenyan shilling", "KSh", 2, 100),
    "KGS": ("Kyrgyz som", "som", 2, 100),
    "KHR": ("Cambodian riel", "KHR", 2, 1000),
    "KMF": ("Comorian franc", "CF", 0, 100),
    "KPW": ("North Korean won", "₩", 0, 1000),
    "KRW": ("South Korean won", "₩", 0, 1000),
    "KWD": ("Kuwaiti dinar", "KD", 3, 1),
    "KYD": ("Cayman Islands dollar", "CI$", 2, 1),
    "KZT": ("Kazakhstani tenge", "₸", 2, 1000),
    "LAK": ("Laotian kip", "₭", 0, 10000),
    "LBP": ("Lebanese pound", "LL", 0, 10000),
    "LKR": ("Sri Lankan rupee", "Rs", 2, 100),
    "LRD": ("Liberian dollar", "L$", 2, 100),
    "LSL": ("Lesotho loti", "M", 2, 10),
    "LYD": ("Libyan dinar", "LD", 3, 1),
    "MAD": ("Moroccan dirham", "DH", 2, 10),
    "MDL": ("Moldovan leu", "L", 2, 10),
    "MGA": ("Malagasy ariary", "Ar", 2, 1000),
    "MKD": ("Macedonian denar", "den", 2, 100),
    "MMK": ("Myanmar kyat", "K", 2, 1000),
    "MNT": ("Mongolian tugrik", "₮", 2, 1000),
    "MOP": ("Macanese pataca", "MOP$", 2, 10),
    "MRU": ("Mauritanian ouguiya", "UM", 2, 10),
    "MUR": ("Mauritian rupee", "Rs", 2, 10),
    "MVR": ("Maldivian rufiyaa", "Rf", 2, 10),
    "MWK": ("Malawian kwacha", "MK", 2, 1000),
    "MXN": ("Mexican peso", "$", 2, 10),
    "MYR": ("Malaysian ringgit", "RM", 2, 1),
    "MZN": ("Mozambican metical", "MT", 2, 100),
    "NAD": ("Namibian dollar", "N$", 2, 10),
    "NGN": ("Nigerian naira", "₦", 2, 1000),
    "NIO": ("Nicaraguan córdoba", "C$", 2, 10),
    "NOK": ("Norwegian krone", "kr", 2, 10),
    "NPR": ("Nepalese rupee", "Rs", 2, 100),
    "NZD": ("New Zealand dollar", "$", 2, 1),
    "OMR": ("Omani rial", "OMR", 3, 1),
    "PAB": ("Panamanian balboa", "B/.", 2, 1),
    "PEN": ("Peruvian sol", "S/", 2, 1),
    "PGK": ("Papua New Guinean kina", "K", 2, 1),
    "PHP": ("Philippine peso", "₱", 2, 100),
    "PKR": ("Pakistani rupee", "Rs", 2, 100),
    "PLN": ("Polish zloty", "zł", 2, 1),
    "PYG": ("Paraguayan guarani", "₲", 0, 10000),
    "QAR": ("Qatari riyal", "QR", 2, 1),
    "RON": ("Romanian leu", "lei", 2, 1),
    "RSD": ("Serbian dinar", "RSD", 2, 100),
    "RUB": ("Russian ruble", "₽", 2, 100),
    "RWF": ("Rwandan franc", "FRw", 0, 1000),
    "SAR": ("Saudi riyal", "SAR", 2, 1),
    "SBD": ("Solomon Islands dollar", "$", 2, 10),
    "SCR": ("Seychellois rupee", "SCR", 2, 10),
    "SDG": ("Sudanese pound", "SDG", 2, 1000),
    "SEK": ("Swedish krona", "kr", 2, 10),
    "SGD": ("Singapore dollar", "S$", 2, 1),
    "SHP": ("Saint Helena pound", "£", 2, 1),
    "SLE": ("Sierra Leonean leone", "Le", 2, 10),
    "SOS": ("Somali shilling", "Sh", 2, 1000),
    "SRD": ("Surinamese dollar", "Sr$", 2, 10),
    "SSP": ("South Sudanese pound", "SSP", 2, 1000),
    "STN": ("São Tomé & Príncipe dobra", "Db", 2, 10),
    "SYP": ("Syrian pound", "SYP", 2, 100),
    "SZL": ("Swazi lilangeni", "E", 2, 10),
    "THB": ("Thai baht", "฿", 2, 10),
    "TJS": ("Tajikistani somoni", "SM", 2, 10),
    "TMT": ("Turkmenistani manat", "TMT", 2, 1),
    "TND": ("Tunisian dinar", "DT", 3, 1),
    "TOP": ("Tongan pa’anga", "T$", 2, 1),
    "TRY": ("Turkish lira", "₺", 2, 10),
    "TTD": ("Trinidad & Tobago dollar", "TT$", 2, 10),
    "TWD": ("New Taiwan dollar", "NT$", 2, 10),
    "TZS": ("Tanzanian shilling", "TSh", 2, 1000),
    "UAH": ("Ukrainian hryvnia", "₴", 2, 10),
    "UGX": ("Ugandan shilling", "USh", 0, 1000),
    "USD": ("US dollar", "$", 2, 1),
    "UYU": ("Uruguayan peso", "$", 2, 10),
    "UZS": ("Uzbekistani som", "so‘m", 0, 10000),
    "VES": ("Venezuelan bolívar", "Bs.", 2, 100),
    "VND": ("Vietnamese dong", "₫", 0, 10000),
    "VUV": ("Vanuatu vatu", "VT", 0, 100),
    "WST": ("Samoan tala", "WS$", 2, 1),
    "XAF": ("CFA franc (Central Africa)", "FCFA", 0, 1000),
    "XCD": ("East Caribbean dollar", "EC$", 2, 1),
    "XCG": ("Caribbean guilder", "Cg", 2, 1),
    "XOF": ("CFA franc (West Africa)", "FCFA", 0, 1000),
    "XPF": ("CFP franc", "XPF", 0, 100),
    "YER": ("Yemeni rial", "YER", 2, 1000),
    "ZAR": ("South African rand", "R", 2, 10),
    "ZMW": ("Zambian kwacha", "K", 2, 10),
    "ZWG": ("Zimbabwe gold", "ZiG", 2, 10),
}

# two letters: (name, currency)
COUNTRIES = {
    "AF": ("Afghanistan", "AFN"), "AX": ("Åland Islands", "EUR"), "AL": ("Albania", "ALL"), "DZ": ("Algeria", "DZD"), "AS": ("American Samoa", "USD"),
    "AD": ("Andorra", "EUR"), "AO": ("Angola", "AOA"), "AI": ("Anguilla", "XCD"), "AG": ("Antigua and Barbuda", "XCD"), "AR": ("Argentina", "ARS"),
    "AM": ("Armenia", "AMD"), "AW": ("Aruba", "AWG"), "AU": ("Australia", "AUD"), "AT": ("Austria", "EUR"), "AZ": ("Azerbaijan", "AZN"),
    "BS": ("Bahamas", "BSD"), "BH": ("Bahrain", "BHD"), "BD": ("Bangladesh", "BDT"), "BB": ("Barbados", "BBD"), "BY": ("Belarus", "BYN"),
    "BE": ("Belgium", "EUR"), "BZ": ("Belize", "BZD"), "BJ": ("Benin", "XOF"), "BM": ("Bermuda", "BMD"), "BT": ("Bhutan", "BTN"),
    "BO": ("Bolivia", "BOB"), "BA": ("Bosnia and Herzegovina", "BAM"), "BW": ("Botswana", "BWP"), "BR": ("Brazil", "BRL"),
    "VG": ("British Virgin Islands", "USD"), "BN": ("Brunei", "BND"), "BG": ("Bulgaria", "EUR"), "BF": ("Burkina Faso", "XOF"),
    "BI": ("Burundi", "BIF"), "KH": ("Cambodia", "KHR"), "CM": ("Cameroon", "XAF"), "CA": ("Canada", "CAD"), "CV": ("Cape Verde", "CVE"),
    "BQ": ("Caribbean Netherlands", "USD"), "KY": ("Cayman Islands", "KYD"), "CF": ("Central African Republic", "XAF"), "TD": ("Chad", "XAF"),
    "CL": ("Chile", "CLP"), "CN": ("China", "CNY"), "CO": ("Colombia", "COP"), "KM": ("Comoros", "KMF"), "CG": ("Congo (Brazzaville)", "XAF"),
    "CD": ("Congo, DR (Kinshasa)", "CDF"), "CK": ("Cook Islands", "NZD"), "CR": ("Costa Rica", "CRC"), "CI": ("Côte d’Ivoire (Ivory Coast)", "XOF"),
    "HR": ("Croatia", "EUR"), "CU": ("Cuba", "CUP"), "CW": ("Curaçao", "XCG"), "CY": ("Cyprus", "EUR"), "CZ": ("Czechia", "CZK"),
    "DK": ("Denmark", "DKK"), "DJ": ("Djibouti", "DJF"), "DM": ("Dominica", "XCD"), "DO": ("Dominican Republic", "DOP"), "EC": ("Ecuador", "USD"),
    "EG": ("Egypt", "EGP"), "SV": ("El Salvador", "USD"), "GQ": ("Equatorial Guinea", "XAF"), "ER": ("Eritrea", "ERN"), "EE": ("Estonia", "EUR"),
    "SZ": ("Eswatini (Swaziland)", "SZL"), "ET": ("Ethiopia", "ETB"), "FK": ("Falkland Islands", "FKP"), "FO": ("Faroe Islands", "DKK"),
    "FJ": ("Fiji", "FJD"), "FI": ("Finland", "EUR"), "FR": ("France", "EUR"), "GF": ("French Guiana", "EUR"), "PF": ("French Polynesia", "XPF"),
    "GA": ("Gabon", "XAF"), "GM": ("Gambia", "GMD"), "GE": ("Georgia", "GEL"), "DE": ("Germany", "EUR"), "GH": ("Ghana", "GHS"),
    "GI": ("Gibraltar", "GIP"), "GR": ("Greece", "EUR"), "GL": ("Greenland", "DKK"), "GD": ("Grenada", "XCD"), "GP": ("Guadeloupe", "EUR"),
    "GU": ("Guam", "USD"), "GT": ("Guatemala", "GTQ"), "GG": ("Guernsey", "GBP"), "GN": ("Guinea", "GNF"), "GW": ("Guinea-Bissau", "XOF"),
    "GY": ("Guyana", "GYD"), "HT": ("Haiti", "HTG"), "HN": ("Honduras", "HNL"), "HK": ("Hong Kong", "HKD"), "HU": ("Hungary", "HUF"),
    "IS": ("Iceland", "ISK"), "IN": ("India", "INR"), "ID": ("Indonesia", "IDR"), "IR": ("Iran", "IRR"), "IQ": ("Iraq", "IQD"),
    "IE": ("Ireland", "EUR"), "IM": ("Isle of Man", "GBP"), "IL": ("Israel", "ILS"), "IT": ("Italy", "EUR"), "JM": ("Jamaica", "JMD"),
    "JP": ("Japan", "JPY"), "JE": ("Jersey", "GBP"), "JO": ("Jordan", "JOD"), "KZ": ("Kazakhstan", "KZT"), "KE": ("Kenya", "KES"),
    "KI": ("Kiribati", "AUD"), "XK": ("Kosovo", "EUR"), "KW": ("Kuwait", "KWD"), "KG": ("Kyrgyzstan", "KGS"), "LA": ("Laos", "LAK"),
    "LV": ("Latvia", "EUR"), "LB": ("Lebanon", "LBP"), "LS": ("Lesotho", "LSL"), "LR": ("Liberia", "LRD"), "LY": ("Libya", "LYD"),
    "LI": ("Liechtenstein", "CHF"), "LT": ("Lithuania", "EUR"), "LU": ("Luxembourg", "EUR"), "MO": ("Macau", "MOP"), "MG": ("Madagascar", "MGA"),
    "MW": ("Malawi", "MWK"), "MY": ("Malaysia", "MYR"), "MV": ("Maldives", "MVR"), "ML": ("Mali", "XOF"), "MT": ("Malta", "EUR"),
    "MH": ("Marshall Islands", "USD"), "MQ": ("Martinique", "EUR"), "MR": ("Mauritania", "MRU"), "MU": ("Mauritius", "MUR"), "YT": ("Mayotte", "EUR"),
    "MX": ("Mexico", "MXN"), "FM": ("Micronesia", "USD"), "MD": ("Moldova", "MDL"), "MC": ("Monaco", "EUR"), "MN": ("Mongolia", "MNT"),
    "ME": ("Montenegro", "EUR"), "MS": ("Montserrat", "XCD"), "MA": ("Morocco", "MAD"), "MZ": ("Mozambique", "MZN"), "MM": ("Myanmar", "MMK"),
    "NA": ("Namibia", "NAD"), "NR": ("Nauru", "AUD"), "NP": ("Nepal", "NPR"), "NL": ("Netherlands", "EUR"), "NC": ("New Caledonia", "XPF"),
    "NZ": ("New Zealand", "NZD"), "NI": ("Nicaragua", "NIO"), "NE": ("Niger", "XOF"), "NG": ("Nigeria", "NGN"), "NU": ("Niue", "NZD"),
    "KP": ("North Korea", "KPW"), "MK": ("North Macedonia", "MKD"), "MP": ("Northern Mariana Islands", "USD"), "NO": ("Norway", "NOK"),
    "OM": ("Oman", "OMR"), "PK": ("Pakistan", "PKR"), "PW": ("Palau", "USD"), "PS": ("Palestine", "ILS"), "PA": ("Panama", "PAB"),
    "PG": ("Papua New Guinea", "PGK"), "PY": ("Paraguay", "PYG"), "PE": ("Peru", "PEN"), "PH": ("Philippines", "PHP"), "PL": ("Poland", "PLN"),
    "PT": ("Portugal", "EUR"), "PR": ("Puerto Rico", "USD"), "QA": ("Qatar", "QAR"), "RE": ("Réunion", "EUR"), "RO": ("Romania", "RON"),
    "RU": ("Russia", "RUB"), "RW": ("Rwanda", "RWF"), "BL": ("Saint Barthélemy", "EUR"), "SH": ("Saint Helena", "SHP"),
    "KN": ("Saint Kitts and Nevis", "XCD"), "LC": ("Saint Lucia", "XCD"), "MF": ("Saint Martin", "EUR"), "PM": ("Saint Pierre and Miquelon", "EUR"),
    "VC": ("Saint Vincent and Grenadines", "XCD"), "WS": ("Samoa", "WST"), "SM": ("San Marino", "EUR"), "ST": ("São Tomé & Príncipe", "STN"),
    "SA": ("Saudi Arabia", "SAR"), "SN": ("Senegal", "XOF"), "RS": ("Serbia", "RSD"), "SC": ("Seychelles", "SCR"), "SL": ("Sierra Leone", "SLE"),
    "SG": ("Singapore", "SGD"), "SX": ("Sint Maarten", "XCG"), "SK": ("Slovakia", "EUR"), "SI": ("Slovenia", "EUR"), "SB": ("Solomon Islands", "SBD"),
    "SO": ("Somalia", "SOS"), "ZA": ("South Africa", "ZAR"), "KR": ("South Korea", "KRW"), "SS": ("South Sudan", "SSP"), "ES": ("Spain", "EUR"),
    "LK": ("Sri Lanka", "LKR"), "SD": ("Sudan", "SDG"), "SR": ("Suriname", "SRD"), "SE": ("Sweden", "SEK"), "CH": ("Switzerland", "CHF"),
    "SY": ("Syria", "SYP"), "TW": ("Taiwan", "TWD"), "TJ": ("Tajikistan", "TJS"), "TZ": ("Tanzania", "TZS"), "TH": ("Thailand", "THB"),
    "TL": ("Timor-Leste", "USD"), "TG": ("Togo", "XOF"), "TK": ("Tokelau", "NZD"), "TO": ("Tonga", "TOP"), "TT": ("Trinidad and Tobago", "TTD"),
    "TN": ("Tunisia", "TND"), "TR": ("Türkiye (Turkey)", "TRY"), "TM": ("Turkmenistan", "TMT"), "TC": ("Turks and Caicos Islands", "USD"),
    "TV": ("Tuvalu", "AUD"), "VI": ("U.S. Virgin Islands", "USD"), "UG": ("Uganda", "UGX"), "UA": ("Ukraine", "UAH"),
    "AE": ("United Arab Emirates", "AED"), "GB": ("United Kingdom", "GBP"), "US": ("United States", "USD"), "UY": ("Uruguay", "UYU"),
    "UZ": ("Uzbekistan", "UZS"), "VU": ("Vanuatu", "VUV"), "VA": ("Vatican City", "EUR"), "VE": ("Venezuela", "VES"), "VN": ("Vietnam", "VND"),
    "WF": ("Wallis and Futuna", "XPF"), "EH": ("Western Sahara", "MAD"), "YE": ("Yemen", "YER"), "ZM": ("Zambia", "ZMW"), "ZW": ("Zimbabwe", "USD"),
}

HOME = "NG"  # where the app comes from: its salary and housing tools follow the law there
NEAR = ("NG", "GH", "KE", "UG", "TZ", "RW", "ZM", "ZW", "CM", "BJ", "TG", "NE", "BF", "ML", "TD", "AO", "SD", "ZA")  # shown first
COMMON = ("USD", "EUR", "GBP")


class Money:
    """One currency. front: what stands before the number (₦1,250 but KSh 1,250)."""
    __slots__ = ("code", "name", "sign", "decimals", "size", "front")

    def __init__(self, code):
        self.code = code
        self.name, self.sign, self.decimals, self.size = CURRENCIES[code]
        apart = len(self.sign) > 1 and unicodedata.category(self.sign[-1]) != "Sc"
        self.front = self.sign + ("\u00a0" if apart else "")


_mine = {"country": HOME, "money": Money("NGN")}
_here = contextvars.ContextVar("money_here", default=None)  # another currency for a moment, see using()


def money():
    """The currency that counts here and now."""
    return _here.get() or _mine["money"]


def country():
    return _mine["country"]


def at_home():
    """In Nigeria? The PAYE and housing tools are only right there."""
    return _mine["country"] == HOME


# A savings group where everybody pays in and each round one member collects: people know it under another name in
# almost every country, and the app says it their way. (Where the name isn't sure: "Circle".)
CIRCLES = {"NG": "Ajo", "GH": "Susu", "LR": "Susu", "SL": "Osusu", "GM": "Osusu", "KE": "Chama", "TZ": "Upatu", "RW": "Ikimina", "ZM": "Chilimba", "ZW": "Mukando",
           "ZA": "Stokvel", "BW": "Motshelo", "CM": "Njangi", "ET": "Equb", "ER": "Ekub", "SO": "Hagbad", "SD": "Sanduk", "AO": "Kixikila", "MZ": "Xitique", "CD": "Likelemba",
           "JM": "Partner", "TT": "Sou-sou", "HT": "Sol", "DO": "San", "MX": "Tanda", "PK": "Committee", "PH": "Paluwagan", "ID": "Arisan",
           **{c: "Tontine" for c in ("BJ", "BF", "ML", "NE", "TG", "SN", "CI", "GA", "CG", "GN", "TD", "CF")}}


def circle(an=False):
    """Ajo, Susu, Chama ... an=True: with "a" or "an" in front."""
    word = CIRCLES.get(_mine["country"], "Circle")
    return f"{'an' if word[0] in 'AEIOU' else 'a'} {word}" if an else word


def circle_words():
    """What it is, for the tour and for somebody without a group."""
    word = circle()
    return f"{word} is a savings group{', like a susu, chama, stokvel or tontine' if word == 'Circle' else ''}: everybody pays in, and each round one member collects."


def choose(country, code=None):
    """Your country, and your currency when it is another one than people have there."""
    _mine["country"] = country if country in COUNTRIES else HOME
    _mine["money"] = Money(code if code in CURRENCIES else COUNTRIES[_mine["country"]][1])
    return _mine["money"]


@contextlib.contextmanager
def using(code):
    """An Ajo group from another country keeps its own sign."""
    if code not in CURRENCIES or code == money().code:
        yield
        return
    token = _here.set(Money(code))
    try:
        yield
    finally:
        _here.reset(token)


# ---- writing amounts
def _number(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return 0.0
    return value if value == value and abs(value) != float("inf") else 0.0


def write(value, decimals=2):
    """₦1,250.00, and -₦1,250.00 (not ₦-1,250.00). decimals=2 means: as many as this money has."""
    m, value = money(), _number(value)
    return f"{'-' if value < 0 else ''}{m.front}{abs(value):,.{m.decimals if decimals else 0}f}"


def exact(value):
    """₦9,300 or ₦9,326.88: the decimals only when there are some. A thin space keeps the minus from running into
    the bars of the ₦."""
    m, value = money(), _number(value)
    whole = abs(value - round(value)) < 0.0005 if m.decimals == 3 else abs(value - round(value)) < 0.005
    return f"{'-' + chr(0x2009) if value < 0 else ''}{m.front}{abs(value):,.{0 if whole else m.decimals or 2}f}"


def short(value):
    """For small spaces: ₦850, ₦12.5K, ₦1.2M."""
    m, value = money(), _number(value)
    minus, v = "-" if value < 0 else "", abs(value)
    if v >= 1_000_000_000:
        return f"{minus}{m.front}{v / 1_000_000_000:.1f}B".replace(".0B", "B")
    if v >= 1_000_000:
        return f"{minus}{m.front}{v / 1_000_000:.1f}M".replace(".0M", "M")
    if v >= 10_000:
        return f"{minus}{m.front}{v / 1_000:.1f}K".replace(".0K", "K")
    return f"{minus}{m.front}{v:,.0f}"


def example(in_naira):
    """A typical amount for the examples: 50000 in Nigeria is 5000 in Kenya and 50 in Europe."""
    return max(1, round(in_naira * money().size / 1000))


def day_step():
    """"Safe to spend a day" is rounded down to this."""
    return 10 if money().size >= 1000 else 1


def step_down(value):
    """1,234 is 1,230: an amount that somebody can keep in mind."""
    return value // day_step() * day_step()


def step_up(value):
    return -(-value // day_step()) * day_step()


# ---- choosing
def flag(code):
    """The flag as two special letters; phones draw the picture."""
    return "".join(chr(0x1F1E6 + ord(c) - 65) for c in code)


def plain(text):
    """For searching: no capitals, no accents."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.replace("’", "'")) if not unicodedata.combining(c)).lower().strip()


def by_name():
    return sorted(COUNTRIES, key=lambda c: plain(COUNTRIES[c][0]))


def find_countries(words):
    """By the name of the country, its two letters, or its money (dollar, KES, ksh)."""
    words = plain(words)
    if not words:
        return by_name()
    first, then, last = [], [], []
    for c in by_name():
        name, code = COUNTRIES[c]
        of, sign = CURRENCIES[code][:2]
        if plain(name).startswith(words):
            first.append(c)
        elif words in plain(name) or words == c.lower():
            then.append(c)
        elif words in plain(of) or words in (code.lower(), plain(sign)):
            last.append(c)
    return first + then + last


def find_currencies(words):
    words = plain(words)
    every = sorted(CURRENCIES, key=lambda c: plain(CURRENCIES[c][0]))
    if not words:
        return every
    return [c for c in every if words in plain(CURRENCIES[c][0]) or words == plain(CURRENCIES[c][1]) or c.lower().startswith(words)
            or any(words in plain(name) for name, code in COUNTRIES.values() if code == c)]


ZONES = {"Africa/Lagos": "NG", "Africa/Accra": "GH", "Africa/Nairobi": "KE", "Africa/Kampala": "UG", "Africa/Dar_es_Salaam": "TZ", "Africa/Kigali": "RW", "Africa/Lusaka": "ZM",
         "Africa/Harare": "ZW", "Africa/Douala": "CM", "Africa/Porto-Novo": "BJ", "Africa/Lome": "TG", "Africa/Niamey": "NE", "Africa/Ouagadougou": "BF", "Africa/Bamako": "ML",
         "Africa/Ndjamena": "TD", "Africa/Luanda": "AO", "Africa/Khartoum": "SD", "Africa/Johannesburg": "ZA", "Africa/Cairo": "EG", "Africa/Abidjan": "CI", "Africa/Dakar": "SN",
         "Africa/Addis_Ababa": "ET", "Africa/Freetown": "SL", "Africa/Monrovia": "LR", "Africa/Banjul": "GM", "Africa/Blantyre": "MW", "Africa/Maputo": "MZ", "Africa/Gaborone": "BW",
         "Europe/London": "GB", "Asia/Kolkata": "IN", "Asia/Dubai": "AE"}


def guess(clues, zone=""):
    """The first clue that is a country (the network the phone is on, its SIM card), then its time zone."""
    for clue in clues:
        clue = str(clue or "").strip().upper()
        if clue in COUNTRIES:
            return clue
    return ZONES.get(zone, "")


def money_name():
    """'naira', but 'Kenyan shilling (KES)': for files that somebody else may open."""
    return "naira" if money().code == "NGN" else f"{money().name} ({money().code})"


def words(country_code=None, code=None):
    """'Kenya, Kenyan shilling (KSh)'"""
    c = country_code or _mine["country"]
    name, sign = CURRENCIES[code or (_mine["money"].code if country_code is None else COUNTRIES[c][1])][:2]
    return f"{COUNTRIES[c][0]}, {name} ({sign})"

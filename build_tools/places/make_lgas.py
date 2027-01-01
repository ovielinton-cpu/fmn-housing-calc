"""Makes lgas.py, the states of Nigeria with their 774 local governments, for the weather, from GeoNames (CC BY 4.0).
    curl -O https://download.geonames.org/export/dump/NG.zip && unzip NG.zip NG.txt
    python build_tools/places/make_lgas.py NG.txt
Each local government stands at the town where it sits (its headquarters), so that the weather is that of the town and not of
the bush in the middle. The names were compared with the list of the electoral commission (INEC)."""
import collections
import math
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[2]
COLUMNS = "id name ascii also lat lon kind code country cc2 a1 a2 a3 a4 people high dem zone changed".split()
# The same local government a second time.
TWICE = {"9485472", "9485473", "9485475", "9485477", "9485478", "9485480", "9485481", "9485482", "9485483", "9485484", "9492098"}
# How the people there write it. After "=": what it is also called.
BETTER = {"Obi Nwga": "Obingwa", "Osisioma Ngwa": "Osisioma", "Isiala-Ngwa North": "Isiala Ngwa North", "Isiala-Ngwa South": "Isiala Ngwa South", "Umu-Nneochi": "Umunneochi", "Larmurde": "Lamurde", "Teungo": "Toungo",
          "Urue Offong/Oruko": "Urue-Offong/Oruko", "Damban": "Dambam", "Jama'Are": "Jama'are", "Tafawa-Balewa": "Tafawa Balewa", "Yenegoa": "Yenagoa", "Oturkpo": "Otukpo", "Bukuru": "Buruku", "Markurdi": "Makurdi",
          "Askira-Uba": "Askira/Uba", "Kala-Balge": "Kala/Balge", "Iguegben": "Igueben", "Igbo-Eze-North": "Igbo Eze North", "Igbo-Eze-South": "Igbo Eze South", "Igbo-Etiti": "Igbo Etiti", "Oji-River": "Oji River",
          "Municipal Area Council": "Abuja Municipal=AMAC", "Shomgom": "Shongom", "Aboh-Mbaise": "Aboh Mbaise", "Ahiazu-Mbaise": "Ahiazu Mbaise", "Ehime -Mbano": "Ehime Mbano", "Ezinihitte": "Ezinihitte Mbaise", "Mbatoli": "Mbaitoli",
          "Ngor-Okpala": "Ngor Okpala", "Unuimo": "Onuimo", "Biriniwa": "Birniwa", "Malam Maduri": "Malam Madori", "Sule Tankakar": "Sule Tankarkar", "Jema'A": "Jema'a", "Kuban": "Kubau", "Garum Mallam": "Garun Mallam",
          "Dambatta": "Dambatta=Danbatta", "Aleiro": "Aliero", "Koko-Besse": "Koko/Besse", "Wasagu-Danko": "Wasagu/Danko", "Kogi": "Kogi=Koton Karfe", "Igalamela-Odolu": "Igalamela/Odolu", "Pategi": "Pategi=Patigi",
          "Ajeromi/Ifelodun": "Ajeromi-Ifelodun", "Amuwo Odofin": "Amuwo-Odofin", "Eti Osa": "Eti-Osa", "Ibeju Lekki": "Ibeju-Lekki", "Ifako/Ijaye": "Ifako-Ijaiye", "Oshodi/Isolo": "Oshodi-Isolo", "Shomolu": "Shomolu=Somolu",
          "Nasarawa Egon": "Nasarawa Eggon", "Muya": "Munya", "Egbado North": "Yewa North=Egbado North", "Egbado South": "Yewa South=Egbado South", "Ado Odo/Ota": "Ado-Odo/Ota", "Shagamu": "Sagamu=Shagamu",
          "Aiyedade": "Ayedaade", "Aiyedire": "Ayedire", "Ilesha East": "Ilesa East=Ilesha East", "Ilesha West": "Ilesa West=Ilesha West", "Ola Oluwa": "Olaoluwa", "Orelope": "Oorelope", "Ori Ire": "Oriire", "Ado-Ekiti": "Ado Ekiti",
          "Gbonyin": "Gbonyin=Aiyekire", "Qua'An Pan": "Qua'an Pan", "Akuku Toru": "Akuku-Toru", "Emuoha": "Emohua", "Ogu Bolo": "Ogu/Bolo", "Omumma": "Omuma", "Port-Harcourt": "Port Harcourt", "Wamako": "Wamakko",
          "Dange-Shuni": "Dange/Shuni", "Barde": "Bade", "Borsari": "Bursari", "Tarmua": "Tarmuwa", "Birnin Magaji-Kiyaw": "Birnin Magaji/Kiyaw"}
SITS = {"Atiba": (7.87, 3.94)}  # in Oyo town
HOW_MANY = {"Abia": 17, "Adamawa": 21, "Akwa Ibom": 31, "Anambra": 21, "Bauchi": 20, "Bayelsa": 8, "Benue": 23, "Borno": 27, "Cross River": 18, "Delta": 25, "Ebonyi": 13, "Edo": 18, "Ekiti": 16, "Enugu": 17, "Gombe": 11, "Imo": 27,
            "Jigawa": 27, "Kaduna": 23, "Kano": 44, "Katsina": 34, "Kebbi": 21, "Kogi": 21, "Kwara": 16, "Lagos": 20, "Nasarawa": 13, "Niger": 25, "Ogun": 20, "Ondo": 18, "Osun": 30, "Oyo": 33, "Plateau": 17, "Rivers": 23,
            "Sokoto": 23, "Taraba": 16, "Yobe": 17, "Zamfara": 14}


def main(path):
    rows = [dict(zip(COLUMNS, line.rstrip("\n").split("\t"))) for line in open(path, encoding="utf-8")]
    states = {r["a1"]: r["name"].replace(" State", "") for r in rows if r["kind"] == "A" and r["code"] == "ADM1"}
    seats = {}
    for r in rows:
        if r["kind"] == "P" and r["code"] in ("PPLA2", "PPLA", "PPLC"):
            seats.setdefault((r["a1"], r["a2"]), (float(r["lat"]), float(r["lon"])))
    out, known = collections.defaultdict(list), set()
    for r in rows:
        if r["kind"] != "A" or r["code"] != "ADM2" or r["id"] in TWICE:
            continue
        name = r["name"].replace(" Local Government Area", "")
        known.add(name)
        name = BETTER.get(name, name)
        lat, lon = float(r["lat"]), float(r["lon"])
        seat = seats.get((r["a1"], r["a2"]))
        if seat and math.hypot(seat[0] - lat, (seat[1] - lon) * math.cos(math.radians(lat))) * 111.2 < 100:
            lat, lon = seat
        lat, lon = SITS.get(name, (lat, lon))
        out[states[r["a1"]]].append(f"{name}|{lat:.2f}|{lon:.2f}")
    capital = out.pop("Federal Capital Territory")
    assert len(capital) == 6 and {s: len(v) for s, v in out.items()} == HOW_MANY, {s: len(v) for s, v in out.items()}
    assert set(BETTER) <= known, set(BETTER) - known
    lists = {**{f"{s} State": v for s, v in out.items()}, "Abuja (FCT)": capital}
    text = '"""The states of Nigeria with their 774 local governments, for the weather. Made by build_tools/places/make_lgas.py: don\'t\nchange it by hand. From GeoNames (geonames.org), CC BY 4.0."""\n'
    text += "# * begins a state; name=other name|north|east\nAREAS = \"\"\"\\\n" + "\n".join("\n".join(["*" + s] + sorted(v)) for s, v in sorted(lists.items())) + "\n\"\"\"\n"
    (APP / "lgas.py").write_text(text, encoding="utf-8")
    print(len(lists), "states", sum(map(len, lists.values())), "local governments", len(text), "characters")


if __name__ == "__main__":
    main(sys.argv[1])

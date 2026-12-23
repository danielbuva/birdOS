#!/usr/bin/env python3
"""zones.py ZONE1970.TAB > zones.h: one city for every place with a time of its own."""
import sys

PARTS = {"America": "AMERICA", "Europe": "EUROPE", "Asia": "ASIA", "Africa": "AFRICA",
         "Australia": "AUSTRALIA", "Pacific": "PACIFIC", "Atlantic": "ATLANTIC", "Indian": "INDIAN OCEAN",
         "Antarctica": "ANTARCTICA"}
# Cities people look for whose time is another city's. All are links in every zoneinfo.
MORE = """Europe/Amsterdam Europe/Copenhagen Europe/Oslo Europe/Stockholm Europe/Luxembourg
Europe/Bratislava Europe/Ljubljana Europe/Sarajevo Europe/Skopje Europe/Zagreb Europe/Vaduz
Atlantic/Reykjavik Africa/Accra Africa/Addis_Ababa Africa/Dakar Africa/Kinshasa Africa/Luanda
Africa/Kampala Asia/Kuala_Lumpur Asia/Phnom_Penh Asia/Vientiane Asia/Kuwait Asia/Bahrain
Asia/Muscat America/Nassau""".split()

zones = [line.split("\t")[2].strip() for line in open(sys.argv[1]) if line[0] != "#"] + MORE
rows = sorted({(PARTS[z.split("/")[0]], z.split("/", 1)[1].split("/")[-1].replace("_", " ").upper(), z)
               for z in zones})
print("/* Made by zones.py from tzdata's zone1970.tab (public domain). */")
print("static const struct { const char *part, *city, *zone; } zones[] = {")
for part, city, zone in rows:
    print(f'    {{"{part}", "{city}", "{zone}"}},')
print('    {"NO CITY", "UTC", "UTC"},\n};')

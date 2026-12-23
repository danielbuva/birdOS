#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""block.py OUT: the block list as WebKit reads it.

A short list on purpose: the companies behind most ads and trackers, by domain. A long list such as
EasyList has 60,000 rules, needs compiling on the handheld and memory on every page. Each line below
is a company's own ad or tracking domain, so blocking it breaks no site's real content. Only requests to
another site are blocked: opening one of these addresses itself still works.
"""
import json
import re
import sys

DOMAINS = """
doubleclick.net googlesyndication.com googleadservices.com google-analytics.com googletagmanager.com
googletagservices.com adservice.google.com 2mdn.net adnxs.com adsrvr.org amazon-adsystem.com criteo.com
criteo.net taboola.com outbrain.com pubmatic.com rubiconproject.com openx.net casalemedia.com
indexww.com smartadserver.com adform.net media.net bidswitch.net 3lift.com sharethrough.com
teads.tv yieldmo.com gumgum.com sovrn.com lijit.com contextweb.com 33across.com adroll.com mathtag.com
advertising.com adcolony.com applovin.com inmobi.com moatads.com doubleverify.com adsafeprotected.com
serving-sys.com flashtalking.com innovid.com tremorhub.com spotxchange.com springserve.com
scorecardresearch.com quantserve.com quantcount.com chartbeat.com chartbeat.net hotjar.com hotjar.io
mouseflow.com fullstory.com clarity.ms crazyegg.com mixpanel.com amplitude.com segment.io segment.com
heapanalytics.com kissmetrics.io optimizely.com branch.io appsflyer.com adjust.com kochava.com
newrelic.com nr-data.net bugsnag.com omtrdc.net demdex.net everesttech.net adobedtm.com
bluekai.com krxd.net exelator.com eyeota.net crwdcntrl.net agkn.com rlcdn.com tapad.com id5-sync.com
liadm.com intentiq.com zemanta.com revcontent.com mgid.com popads.net popcash.net propellerads.com
exoclick.com juicyads.com trafficjunky.net adsterra.com analytics.tiktok.com
ads-twitter.com analytics.twitter.com bat.bing.com snap.licdn.com px.ads.linkedin.com ct.pinterest.com
sc-static.net tr.snapchat.com mc.yandex.ru an.yandex.ru top-fwz1.mail.ru
""".split()

rules = [{"trigger": {"url-filter": rf"^https?://([^/]+\.)?{re.escape(d)}[:/]", "load-type": ["third-party"]},
          "action": {"type": "block"}} for d in sorted(set(DOMAINS))]
with open(sys.argv[1], "w") as out:
    json.dump(rules, out)

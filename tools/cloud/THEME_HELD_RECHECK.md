# Held Down frame dispatch review

**Verified guest evidence, not handheld timing.** Source frozen at `91439c88bf808f8bfec333c5a9658bd5f91e339d` (tree `85709abea753d50abc91022673b8d1c6c8e0f599`). All 82 compiled look inventory entries have two dispositions: 79 actual barrier-bearing paths, two with no framebuffer barrier during the measured hold, one unavailable without external compiled art. Every repeated result row matched exactly (maximum, path, selection movement, poll and barrier counts, ordinary control frame hash). For the 74 looks measured entirely after the VM recovery the complete frame/poll series and observed poll states also match across repeats; the first eight pre-recovery logs were not retained, so only the recorded complete row, not the unseen intermediate series, was compared.

## Method

Use existing `tools/cloud/theme-held-review.py` with the project `launcher-action-dispatch.c` bounded series plugin. Signed Debian Clang/LLD 19.1.7, AArch64 cross SDK GCC 14.2, QEMU-user 7.2.22, official QEMU API header SHA256 `19f277b037d05a8bcb5069f2f81a465d177208e5903048a915c56627d4c3748e`. After VM recycling the unchanged plugin source was rebuilt with signed Bookworm GLib headers, SHA256 `5b4bc39664f040e1026a8ceb574e7e55b6b122a209302e4e46640c70e42ca9cd` (previously used J plugin); the first run used `b03d9bde9cfb6b2f42f636d25aa4a27d2d10a13d24a83517bf3817d5fda931e9`. All eight repeated row fields, source and catalog matched across the recovery; no mixing of source revisions. Scratch-only fixed-directory wrapper keeps the same absolute fixture path for each repeat. Catalog of 10,000 original placeholder game entries SHA256 `bc1fbcbfc5b06bd672de4f9ebcd45195a1bba4edb89af5ec980ff20c4129316b`. No external art pack. Each run drives ordinary A selections (route aa or aaa), verifies real game view and 10,000 entries, then one Down value=1 for 1,200 simulated ms and one value=0 release. No synthetic repeat events or internal view jump. Ordinary, instrumented, and traced full film hashes and selected-state checkpoints match. A frame interval starts at poll return or preceding barrier, ends at the next actual interactive framebuffer barrier. Poll spans can include multiple barriers or follow-up work; rank the maximum actual individual frame interval, **not** the whole poll span. Counts are guest instruction dispatch, not retirement, energy, time, or H700 latency. Selection movement and actual frame barriers are different: selected content during the hold can move once or multiple times, or remain unchanged. No barrier is unranked, not zero frame cost. Artbook uses its plain fallback; Plumage's compiled art pack was unavailable.

## Frozen rank

All ranked maximum frame dispatch values are exact twice for this source. Poll maximum is shown separately, not used to order the rank. For the first eight rows from before the reset, only the recovered repeat's full poll sequence was retained. The remaining rows have exactly matching per-poll and per-barrier counts and state sequences across both runs.

| Look | Status | Route | Selection (before/held/released) | Moves | Polls | Barriers | Max frame dispatch (both) | Max poll dispatch | Whole film SHA256 |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| cardinal | PASS | aaa | 0/1/1 | 1 | 10 | 9 | 9671195 | 9673749 | b6f7293ae714a0ac4b7d8b82c6fa62e47f04fcd843e99949a8efe57136c2069a |
| pigeonholes | PASS | aaa | 0/4/4 | 1 | 41 | 41 | 8912886 | 17810133 | 7825c42d227b92a2bbe5f975e832d1dfecb6177981315afaae004666dc979da8 |
| peacock | PASS | aaa | 0/1/1 | 1 | 10 | 9 | 6845876 | 6849018 | 90dbb0627cf4bbf81c3f288fe360edbc9315e30b33e3c42337677a4b8e55214f |
| sparrow | PASS | aaa | 0/4/4 | 1 | 8 | 7 | 6129817 | 6130414 | 55ab04a0eb990cc1cc31b7f59ecd7a310360fbefb44edb412589d0f402099e96 |
| nightjar | PASS | aaa | 0/5/5 | 1 | 44 | 43 | 5695439 | 5696076 | 86b2c37dea36127db3d7c613f09ef48d222d794924d13f775a7f6d37d1688352 |
| fantail | PASS | aaa | 0/1/1 | 1 | 8 | 7 | 5169077 | 5169663 | 3a858527e9afafa0184c9da6fbe9fd8747ecb58012aa632b31f2386820873835 |
| hummingbird | PASS | aaa | 0/1/1 | 1 | 76 | 76 | 4502503 | 4504545 | 4fa464c7039ce82b6ca72bab4047f22abca100217247f6aea49e113381f2237e |
| plover | PASS | aaa | 0/1/1 | 1 | 12 | 11 | 4311476 | 4312083 | 22b717fcf43dedf59e99633faff31e5ed1759ece0162c4a917da98521c08d0d1 |
| shearwater | PASS | aaa | 0/1/1 | 1 | 10 | 9 | 4064833 | 4066827 | 0cc1974354a51b32b485550bc45dc2d897be2942e6f77e1f212d3f42b615ead6 |
| cockatoo | PASS | aaa | 0/1/1 | 1 | 5 | 4 | 3928664 | 3930685 | 8ce411b720fbb73f60426acee739b8f7fb4e5c722798dd0690f700eb61fcf072 |
| toucan | PASS | aaa | 0/1/1 | 1 | 10 | 9 | 3687903 | 3688513 | 132e52e9d157a1b4d9ca6c0a80ff0a6a83378eb150002f4dca8f6b17e81febb8 |
| waxwing | PASS | aaa | 0/1/1 | 1 | 14 | 13 | 3595752 | 3596358 | 3175ead8e99a5611179a49f1eb0934f57defcc7991bc92a96c671757e7a006ae |
| lookout | PASS | aaa | 0/1/1 | 1 | 11 | 10 | 3577203 | 3577813 | ac710c1b92edc9d49f6848ef3355579e0c4d047f1052c515a8d35725f2c3724f |
| merlin | PASS | aaa | 0/1/1 | 1 | 12 | 11 | 3454642 | 3457208 | 91e9d99d88480ce60eade9a272b7eaedaa9eab4fca3516b82933fade3c57a86d |
| tanager | PASS | aaa | 0/4/4 | 1 | 11 | 10 | 3386730 | 3388796 | e85e550af54ea6e8cf4c7b8211907979acbb9a5b8d9fceace8c8fa95b425eb39 |
| avocet | PASS | aaa | 0/1/1 | 1 | 12 | 11 | 3173916 | 3174522 | 9d8b4b4184e3b2b31cb2a9e9a870fcb190a09f0298d5724e7a26a069dbfb0c30 |
| linnet | PASS | aa | 0/1/1 | 1 | 3 | 1 | 3172711 | 3174721 | 80997fbe871c759bddc940e18ae13c258c164e33cc294cc7032fc19ca5ca2f27 |
| lyrebird | PASS | aaa | 0/1/1 | 1 | 10 | 9 | 3131499 | 3133584 | 9f3fe220c1eaed9a11613664d579d9a9b3aa38c3f151cf4f5b016fb7bcb813ff |
| roller | PASS | aaa | 0/1/1 | 1 | 10 | 9 | 3061847 | 3062435 | af552ca355fd0cdcbfce9feb67c8767603a9376e63bd953545b58d8ba805ce37 |
| heron | PASS | aaa | 0/1/1 | 1 | 11 | 10 | 3038514 | 3039126 | a639e513c158cbf325a2c90bfc52aa11c6ea0c98a37343375e44422370e237da |
| sandpiper | PASS | aaa | 0/1/1 | 1 | 11 | 10 | 2976642 | 2977587 | e5658d1603d4f0e43d15519ff65eb67eb8dfe6a8f0a6241112e825e63a7e55d1 |
| lifelist | PASS | aa | 0/1/1 | 1 | 3 | 1 | 2897573 | 2899585 | 0712e87899d83125d0b710aeff018d0386e132bfff0330f96c3cb6fd64cd0ddc |
| bladebird | PASS | aa | 0/1/1 | 1 | 3 | 1 | 2825735 | 2827801 | 67642c5a9d44f652c172c0ed09be403d3aa7a93ad3ed223bbd51b90813421222 |
| xmbird | PASS | aa | 0/1/1 | 1 | 46 | 44 | 2790832 | 2791453 | 7749725a7b88445c1444a84f7a00a5de8867294632e5d73c962276e196e52222 |
| dipper | PASS | aaa | 0/1/1 | 1 | 2 | 1 | 2764777 | 2766797 | 727e426c5ea259d229610a709421fb762d7b635598fd7d6bae8573675c855c80 |
| goshawk | PASS | aaa | 0/1/1 | 1 | 5 | 4 | 2746286 | 2747571 | ad02845abaac22a3f07573ee46eccb336f62c679ef0f0d269dfac8dcef0499b4 |
| swift | PASS | aaa | 0/1/1 | 1 | 7 | 6 | 2709719 | 2711762 | 92ca3aa6e677a55b6b1f0d57e8683b9486fd7e8c0adae041780135d9b54397ed |
| oriole | PASS | aaa | 0/1/1 | 1 | 8 | 7 | 2548243 | 2548853 | d7ffd4d7e0cbd648aa3fb281568ff28fdb07c3af18e24a75dd3e29d4f2b2c425 |
| shrike | PASS | aaa | 0/1/1 | 1 | 5 | 4 | 2538333 | 2538933 | 979011134e2f5bb3720529dafbd04850eb70ff44638200f0d287c932916d4f27 |
| skylark | PASS | aaa | 0/1/1 | 1 | 10 | 9 | 2508817 | 2510880 | 0cf99ff4c2ec6dfd7a7089ce4f0487e729364ac86767cf2b9d0702863b04297d |
| cormorant | PASS | aaa | 0/1/1 | 1 | 8 | 7 | 2491409 | 2493974 | 89a958ece117b420bc21e6bbf9686668b8fc4152b20ea8a83527d95fb64b2cea |
| lark | PASS | aaa | 0/1/1 | 1 | 10 | 9 | 2488150 | 2488761 | 2d1c38d5e30c3ca4bff8af656a7b361c012255a9701bda549a3e4260513c2216 |
| roadrunner | PASS | aaa | 0/1/1 | 1 | 24 | 23 | 2442529 | 2443120 | a2f15003021bffb15ebc87c582cb0b251a290bab80bbd49782a8eba494c40c5d |
| violetear | PASS | aaa | 0/1/1 | 1 | 2 | 1 | 2435634 | 2437658 | 128076eef28b0ee05ac654ccf6ab504dc378513993cfcdeccb79644a838441d6 |
| albatross | PASS | aaa | 0/1/1 | 1 | 9 | 8 | 2422115 | 2422701 | 4e392ad9fecc434468d367cf911fd4e2bc36d6234f0a92709e43979e6f72a10e |
| goldcrest | PASS | aaa | 0/1/1 | 1 | 2 | 1 | 2299810 | 2302346 | 2b3dbab0a70d88e8e2cb30c8519675c01b84b109a2863e567a6f1c297b3f9574 |
| magpie | PASS | aaa | 0/1/1 | 1 | 10 | 9 | 2199562 | 2201661 | d62a75053121a13ad61363b3d14b5784bff1f4c7d8bd9d642bbe81084499e8e8 |
| crossbill | PASS | aaa | 0/1/1 | 1 | 2 | 1 | 2156953 | 2159485 | 3fcee6f7ab7cf9390162c4488a323353158d3c3e2a78b44da4742cac959a6a9c |
| nuthatch | PASS | aaa | 0/1/1 | 1 | 2 | 1 | 2155187 | 2157723 | eb314980d001fbb60013fd7fcc5aab20bf803886a56d8b15b21f8cd2fa7bb4f8 |
| bellbird | PASS | aaa | 0/1/1 | 1 | 2 | 1 | 2152829 | 2154840 | 762d20529ae5e1c5cb316be2cabaf772e322d0f7bbadfc1bd9056356b79f3109 |
| nightingale | PASS | aaa | 0/1/1 | 1 | 23 | 22 | 2149320 | 2151369 | dfdc544c0eaa5b467799af52d6cfda85539d98b4c6fdba6a62d9ec79e3365ccb |
| roost | PASS | aaa | 0/1/1 | 1 | 76 | 76 | 2129893 | 2131936 | bf3adaf491e917690dcd70fb2f81f1519ce5bc345673345168214229132b6427 |
| siskin | PASS | aaa | 0/1/1 | 1 | 9 | 8 | 2121340 | 2121945 | 5c82b4da07899265135eb51821620b274df503a1cf3874a7775de6594c9ae46a |
| lovebird | PASS | aaa | 0/5/5 | 1 | 11 | 10 | 2118879 | 2119468 | 157ef97442f4166e4f151ffb44055268a53394f8245c4186f76a52a26ac3d7d2 |
| gannet | PASS | aaa | 0/1/1 | 1 | 10 | 10 | 2112444 | 2190528 | 444fcf205b62a28765c2553aea4c76cde9f53a40be47ccc016d80873eb1ce66b |
| halcyon | PASS | aaa | 0/1/1 | 1 | 2 | 1 | 2084233 | 2086274 | e00b374ca6162df0f67289730936f9ff26b8efa8d4ce4fa5acc37c675e45a013 |
| egret | PASS | aaa | 0/1/1 | 1 | 2 | 1 | 2030206 | 2032761 | 2922d2916b7b1c728182ba1b4f45a1e42b794c305b0da5cc7337652d301567db |
| phoebe | PASS | aaa | 0/1/1 | 1 | 11 | 10 | 2016546 | 2018585 | b4a1c3cf68f826821e91635c0aa977a40c5ef990ea6f46827a90b4419b0ce3d8 |
| chorus | PASS | aa | 0/10/11 | 11 | 66 | 64 | 1994189 | 1996260 | a7edfd45e4ed6a128af9fc0604845a24501ac2bef5f56c7c621be7387c114672 |
| puffin | PASS | aaa | 0/1/1 | 1 | 11 | 10 | 1981107 | 1981715 | f223e45a01a13503b10c14a356a6e2c8ecc01063b67492df90a278a89914546e |
| weaver | PASS | aaa | 0/1/1 | 1 | 2 | 1 | 1980574 | 1983109 | 08f7fab8167d04d3b4c8a912abf3f12c960040493fea35e3811cd14dadf83349 |
| birdcube | PASS | aaa | 0/1/1 | 1 | 38 | 37 | 1958059 | 1960153 | b10b588983da7fa3ce008028d91432d193a43d95bd3b3ae2401520b5b3745bb7 |
| turnstone | PASS | aaa | 0/1/1 | 1 | 13 | 12 | 1956113 | 1958159 | 3b9d62922b66e1cf557e842e75b1c13beb1cbe3b222700a78a01f0f38ae3d8d9 |
| lorikeet | PASS | aaa | 0/1/1 | 1 | 6 | 5 | 1936187 | 1938211 | a3ea5a3c2c2229a5bf61a035739352cdf59d44acf648c99c9913f7475f0a285e |
| tumbler | PASS | aaa | 0/1/1 | 1 | 11 | 10 | 1932306 | 1932901 | b129cc09e5492f541febc663fb7c78d740792e3a1d7254473f9de926eb453f74 |
| warbler | PASS | aaa | 0/1/1 | 1 | 22 | 21 | 1837845 | 1844950 | 9174d301d0f4c44560f5bb962c8a6c4bb272a0bc5037399e0fdd1e6c4de091f1 |
| bunting | PASS | aaa | 0/4/4 | 1 | 8 | 7 | 1828820 | 1829417 | 3088c1ef62bf965d077d80f006c537413e3d8724b066386c468a610ac1635751 |
| jay | PASS | aaa | 0/1/1 | 1 | 2 | 1 | 1757188 | 1759724 | 0306dbeb7b3e034be1e3e3c158da8174436bf1dd414e4be5f1a0814b430129f4 |
| condor | PASS | aaa | 0/1/1 | 1 | 2 | 1 | 1449242 | 1451234 | 3ffbae43653e74f29c323adca22b700ac6c427289538a649576a53bc8a3c85a9 |
| finch | PASS | aaa | 0/1/1 | 1 | 18 | 20 | 1434534 | 2517467 | 923ee10bc3a61bb0ef6c9da894e3d062109370976ce7dde3a644987b99b6059d |
| bowerbird | PASS | aaa | 0/1/1 | 1 | 2 | 1 | 1384392 | 1386405 | f73091c491a5f96d6df611c924063f2bedf4587461bf26935dca2ce0814e9437 |
| courser | PASS | aaa | 0/1/1 | 1 | 9 | 9 | 1176990 | 1179056 | dbc60a83788511c019a9c30699481d26a45a2ad25fd3cf5037cf130ad167303c |
| stopover | PASS | aaa | 0/1/1 | 1 | 20 | 18 | 1096624 | 1098666 | 0e2c3f0488521e2b25c81cebd3f1a51de6f42e2121a29c6fa161db044b007ec0 |
| dunnock | PASS | aaa | 0/4/4 | 1 | 3 | 2 | 1025878 | 1028048 | 1e42deb10f8ae52b06df83e51e30607e461ecca2f2832d52b06aae8883959baf |
| kestrel | PASS | aaa | 0/1/1 | 1 | 2 | 1 | 990976 | 992994 | b0ded32898a5e2024c0b5833c9501ee9d79b1db103dd80f461d813eae81c9596 |
| robin | PASS | aaa | 0/1/1 | 1 | 13 | 13 | 968365 | 970411 | 599b87583d871dd452a629a69ae70c9941e864a9e3e394e38eef29534eea14d4 |
| amber | PASS | aaa | 0/1/1 | 1 | 10 | 10 | 834793 | 2047382 | 300824173ed124217949b3c18c2be530b35404406f8429c5d4642a5ac7b08205 |
| raven | PASS | aaa | 0/1/1 | 1 | 13 | 12 | 736947 | 739019 | 08bbc97f4ded8460f54baf808296fd7d4e81554492754ca3ee105baa425005df |
| waxbill | PASS | aaa | 0/1/1 | 1 | 2 | 1 | 717242 | 719244 | 61b80539a6f0863256a131cdbbdabe1247889983a939c96ccd24838f5d8e0a50 |
| wheelbird | PASS | aaa | 0/1/1 | 1 | 2 | 1 | 552746 | 554971 | 9ab735ca307a4e28f724587d600664b465ea2fffcde3d6875a858dda7ec7c34a |
| owlet | PASS | aaa | 0/1/1 | 1 | 13 | 13 | 542994 | 545058 | 8f3ad87eedcdbe4884a1b2e040c18d3a7b9d86a8e5dabaf745870dbb5d439d63 |
| kingfisher | PASS | aaa | 0/1/1 | 1 | 22 | 20 | 500949 | 503033 | 051a311e85c7e2801964eb8dbd0d30d322e42e74d184883b31e1582f328345bc |
| tern | PASS | aa | 0/1/1 | 1 | 3 | 1 | 326302 | 328321 | dd3ace9e6cc8a5a18483ce35c9b4ecdba756c247a2e96552003c02f123a134eb |
| birdtext | PASS | aaa | 0/1/1 | 1 | 2 | 1 | 289955 | 291963 | a9d6926fda168dfd05367459bc763836fa2869cffea001af6ceba9543638f246 |
| familiar | PASS | aaa | 0/1/1 | 1 | 2 | 4 | 280292 | 837415 | fa203917c0d4c7dcbc23bb41e8cea199c6549e7f9e908650c280b9b642270db8 |
| jotter | PASS | aa | 0/1/1 | 1 | 3 | 3 | 216450 | 596648 | f90f8354667bfd3de800640e41daf0b6e15fce8d2832cce7f0ab003178e93168 |
| treecreeper | PASS | aaa | 0/1/1 | 1 | 2 | 1 | 210906 | 212953 | 5e8d8bb90a3187c7a6923e8688d420e069a97428e71bfdc0dbc4af41d7966856 |
| artbook | PASS | aaa | 0/1/1 | 1 | 2 | 1 | 59415 | 61502 | 8b7698c013b88d54d0390ffa529c9b9dfddd84eed59e8181331558bf48b76536 |
| duckling | PASS | aaa | 0/1/1 | 1 | 2 | 1 | 55741 | 58040 | 8269dc2756bfdd2b932fa9876d82d404a7759eef49456042937e02caa69cfa5c |
| pipit | NO_BARRIER | aaa | 0/1/1 | 1 | 9 | 0 | - | 14169504 | 6537ea084362c3b34a9f26780b08080766ff4053f21c4f3178293bc50e3877ca |
| plumage | UNAVAILABLE | - | -/-/- | - | - | - | - | - | - |
| wagtail | NO_BARRIER | aaa | 0/0/0 | 0 | 2 | 0 | - | 904 | 00bcabd686ebcb00479fc762d804a3d9447966d02d6a1f2b49adfdcd3aee8819 |

## Current-main reconciliation

While the frozen matrix ran, main advanced to `9c9d1ba82b671faa49e5aba1f146284e8235a6c6` (tree `a57e8db0b8f7281cdc2c19ab4dccfe28f49ca122`). Shared launcher, bird-look, home-style, basics and flock kit sources changed, several look-local sources changed, and Harrier, Osprey and Rook were added (85 inventory entries). Do not relabel this historical 82-entry matrix as an exhaustive latest-main ranking. The three most expensive recorded paths are Cardinal (9,671,195 dispatched instructions), Pigeonholes (8,912,886), and Peacock (6,845,876). The next three are Sparrow (6,129,817), Nightjar (5,695,439), and Fantail (5,169,077). Review the latest actual paths before selecting an optimization; Q's Peacock and Nightjar candidates were not in the frozen source. No look, shared renderer, or test expectation was modified during the ranking.

## Bounded current-main check

On the newer `9c9d1ba82` source, repeated the frozen top three, next three, and three new looks. This is nine actual paths, not an exhaustive 85-look rerank. The standard aa/aaa oracle failed as expected with the changed default Home for Sparrow (A launches the recent game) and the three new looks (one A already enters the actual 10,000-game view; another launches content). Kept that negative route evidence, then changed **only** the scratch route tuple to `a` (Harrier, Osprey, Rook) or `uaaa` (Sparrow, Up into the dock's Play tile, then actual game list). The real 10,000-entry view and before/released checkpoints, ordinary/instrumented/traced whole film equality, and repeat equality remain required. Rook's Down is a system direction, not necessarily a move to another game: no game selection change was observed even though one framebuffer barrier occurred. All nine paths below have two exact repeats including full poll and frame series and state. Cardinal, Pigeonholes, Peacock, Nightjar and Fantail also match the frozen maximum counts and film hashes. Sparrow's current route is different, and its maximum rises by 120 dispatches; do not call this an isolated renderer regression. New looks are lower on these witnessed routes, and the three original leaders remain the three highest among this bounded set.

| Look | Route | Selection (before/held/released) | Polls | Barriers | Max frame dispatch (both) | Max poll dispatch (both) | Whole film SHA256 |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| cardinal | aaa | 0/1/1 | 10 | 9 | 9671195 | 9673749 | b6f7293ae714a0ac4b7d8b82c6fa62e47f04fcd843e99949a8efe57136c2069a |
| pigeonholes | aaa | 0/4/4 | 41 | 41 | 8912886 | 17810133 | 7825c42d227b92a2bbe5f975e832d1dfecb6177981315afaae004666dc979da8 |
| peacock | aaa | 0/1/1 | 10 | 9 | 6845876 | 6849018 | 90dbb0627cf4bbf81c3f288fe360edbc9315e30b33e3c42337677a4b8e55214f |
| sparrow | uaaa | 0/4/4 | 8 | 7 | 6129937 | 6130534 | c089cf5f2ccb2f08e1955851d2e9c8f17da73c7ee6a22b8419fc236942d6b0fa |
| nightjar | aaa | 0/5/5 | 44 | 43 | 5695439 | 5696076 | 86b2c37dea36127db3d7c613f09ef48d222d794924d13f775a7f6d37d1688352 |
| fantail | aaa | 0/1/1 | 8 | 7 | 5169077 | 5169663 | 3a858527e9afafa0184c9da6fbe9fd8747ecb58012aa632b31f2386820873835 |
| harrier | a | 0/1/1 | 10 | 8 | 1866130 | 1866742 | 049a1a1498a43c742c674373de33fb23d6997f889220874e18473709fc756929 |
| osprey | a | 0/4/4 | 10 | 8 | 1807612 | 1808234 | d82abfeb9330cc341ad84f7814ec11349311f61f11fbafae7644d0e9e04e1ee4 |
| rook | a | 0/0/0 | 3 | 1 | 1733585 | 1736239 | 237bd6374296e5401f64a5bdd2472b9b1bbc1dcc2f438ff8e5fb034594c441e1 |

A later shared-source or selection change requires a fresh matched baseline before any performance claim. This report identifies candidates; it does not enable an optimization, change visuals or imply device latency.

At report preparation main advanced again to `86b029691db40cbc4c7c5c2c362c3528cd6e31f3` (tree `21fe64a854d71a1d31e61ec1b8e6b970e8c86134`). Shared launcher, generated menu and film changed again, as did new-look headers. No measurement here is attributed to that newer source. Preserve the exact frozen and bounded current-check revisions above rather than continually restart the full matrix.

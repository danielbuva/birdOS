# On B, detached. The kiosk's adaptive timing against lead 0, with a test program and then in two games.
# fix/kiosk/bird-kiosk is the kiosk under test. Plans are BUSY_LOOPS:LEADS:WORK_MS; r after a lead is real-time priority 1.
cd /run/bird-lab; : > mode; : > env
KIOSK=/run/bird-lab/fix/kiosk/bird-kiosk timeout -s TERM -k 60 3600 python3 -B kiosk2.py ka.jsonl 0:0,3,0r,3r:0,8,12,15 4:0,3,0r,3r:0,8,12,15 2> ka.err
# Only if that passes. These use the installed kiosk; arm 0 is lead 0, 3 is lead 3.
[ -z "${GAMES:-}" ] || { PRESS=544 timeout -s TERM -k 60 1200 python3 -B kgame.py kg2.jsonl DS 0 3 3 0 2> kg2.err
 PRESS=304 timeout -s TERM -k 60 1200 python3 -B kgame.py kg3.jsonl PSP 0 3 3 0 2> kg3.err; }

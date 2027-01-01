#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reviewed ordinary wording: exact generated lookup and three-size text fit."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
# Each language's reviewed corrections are independent of the English keys.
REVIEWED={
    "es": {
        "A DETAILS   B BACK": ("A DETALLES   B ATRÁS","hint"),
        "DETAILS": ("DETALLES","text"),
        "THE PC IS SLOW. CLOSE OTHER APPS ON IT": ("EL PC VA LENTO. CIERRA OTRAS APPS EN ÉL","text"),
        "Connected. Waiting for the other handheld...": ("CONECTADO. ESPERANDO A LA OTRA CONSOLA...","text"),
        "ALSO RINGS DURING GAMES": ("TAMBIÉN SUENA DURANTE LOS JUEGOS","text"),
    },
    "fr": {
        'A DETAILS   B BACK': ('A DÉTAILS   B RETOUR','hint'),
        'DETAILS': ('DÉTAILS','text'),
        'THE PC IS SLOW. CLOSE OTHER APPS ON IT': ('PC LENT. FERMEZ SES AUTRES APPLIS.','text'),
        'Connected. Waiting for the other handheld...': ("CONNECTÉ. ATTENTE DE L'AUTRE CONSOLE...",'text'),
        'ALSO RINGS DURING GAMES': ('SONNE AUSSI EN JEU','text'),
        "Achievements you earn offline are saved on the card and sent the next time you're online.": ('LES SUCCÈS GAGNÉS HORS LIGNE RESTENT SUR LA CARTE ET SONT ENVOYÉS À VOTRE RETOUR EN LIGNE.','wrap'),
        "Achievements aren't earned while signed out. Unsent ones are saved on the card and sent after you sign in again.": ('DÉCONNECTÉ, VOUS NE GAGNEZ PAS DE SUCCÈS. CEUX EN ATTENTE RESTENT SUR LA CARTE ET SERONT ENVOYÉS À LA RECONNEXION.','wrap'),
        "Couldn't sign in. Try again.": ('CONNEXION IMPOSSIBLE. RÉESSAYEZ.','text'),
    },
    "de": {
        'A DETAILS   B BACK': ('A DETAILS   B ZURÜCK','hint'),
        'DETAILS': ('DETAILS','text'),
        'THE PC IS SLOW. CLOSE OTHER APPS ON IT': ('PC LANGSAM. ANDERE APPS SCHLIESSEN.','text'),
        'Connected. Waiting for the other handheld...': ('VERBUNDEN. WARTE AUF DAS ANDERE GERÄT...','text'),
        'ALSO RINGS DURING GAMES': ('KLINGELT AUCH IM SPIEL','text'),
        "Couldn't sign in. Try again.": ('ANMELDUNG FEHLGESCHLAGEN. VERSUCHE ES ERNEUT.','wrap'),
        "Achievements you earn offline are saved on the card and sent the next time you're online.": ('OFFLINE VERDIENTE ERFOLGE BLEIBEN AUF DER KARTE UND WERDEN GESENDET, SOBALD DU WIEDER ONLINE BIST.','wrap'),
        "Achievements aren't earned while signed out. Unsent ones are saved on the card and sent after you sign in again.": ('OHNE ANMELDUNG SAMMELST DU KEINE ERFOLGE. AUSSTEHENDE ERFOLGE BLEIBEN AUF DER KARTE UND WERDEN NACH DER ANMELDUNG GESENDET.','wrap'),
    },
    "it": {
        'A DETAILS   B BACK': ('A DETTAGLI   B INDIETRO','hint'),
        'DETAILS': ('DETTAGLI','text'),
        'THE PC IS SLOW. CLOSE OTHER APPS ON IT': ('PC LENTO. CHIUDI LE ALTRE APP.','text'),
        'Connected. Waiting for the other handheld...': ("CONNESSO. ATTENDO L'ALTRA CONSOLE...",'text'),
        'ALSO RINGS DURING GAMES': ('SUONA ANCHE DURANTE IL GIOCO','text'),
        "Couldn't sign in. Try again.": ('ACCESSO NON RIUSCITO. RIPROVA.','text'),
        "Achievements you earn offline are saved on the card and sent the next time you're online.": ('GLI OBIETTIVI OTTENUTI OFFLINE RESTANO SULLA SCHEDA E VENGONO INVIATI QUANDO TORNI ONLINE.','wrap'),
        "Achievements aren't earned while signed out. Unsent ones are saved on the card and sent after you sign in again.": ('SENZA ACCESSO NON OTTIENI OBIETTIVI. QUELLI IN ATTESA RESTANO SULLA SCHEDA E VENGONO INVIATI AL PROSSIMO ACCESSO.','wrap'),
    },
    "pt": {
        'A DETAILS   B BACK': ('A DETALHES   B VOLTAR','hint'),
        'DETAILS': ('DETALHES','text'),
        'THE PC IS SLOW. CLOSE OTHER APPS ON IT': ('PC LENTO. FECHE OS OUTROS APPS.','text'),
        'Connected. Waiting for the other handheld...': ('CONECTADO. AGUARDANDO O OUTRO PORTÁTIL...','text'),
        'ALSO RINGS DURING GAMES': ('TOCA TAMBÉM DURANTE OS JOGOS','text'),
        "Couldn't sign in. Try again.": ('NÃO FOI POSSÍVEL ENTRAR. TENTE NOVAMENTE.','wrap'),
        "Achievements you earn offline are saved on the card and sent the next time you're online.": ('AS CONQUISTAS OBTIDAS OFFLINE FICAM NO CARTÃO E SÃO ENVIADAS QUANDO VOCÊ VOLTA A FICAR ONLINE.','wrap'),
        "Achievements aren't earned while signed out. Unsent ones are saved on the card and sent after you sign in again.": ('SEM ENTRAR NA CONTA, VOCÊ NÃO GANHA CONQUISTAS. AS PENDENTES FICAM NO CARTÃO E SÃO ENVIADAS AO ENTRAR DE NOVO.','wrap'),
    },
    "ja": {
        'A DETAILS   B BACK': ('A 詳細   B 戻る','hint'),
        'DETAILS': ('詳細','text'),
        'THE PC IS SLOW. CLOSE OTHER APPS ON IT': ('PCが遅いです。他のアプリを閉じてください','text'),
        'Connected. Waiting for the other handheld...': ('接続済み。相手の本体を待っています...','text'),
        'ALSO RINGS DURING GAMES': ('ゲーム中も鳴ります','text'),
        "Couldn't sign in. Try again.": ('ログインできませんでした。もう一度お試しください。','wrap'),
        "Achievements you earn offline are saved on the card and sent the next time you're online.": ('オフラインで獲得した実績はカードに保存され、次にオンラインになったときに送信されます。','wrap'),
        "Achievements aren't earned while signed out. Unsent ones are saved on the card and sent after you sign in again.": ('ログアウト中は実績を獲得できません。未送信の実績はカードに保存され、再ログイン時に送信されます。','wrap'),
    },
    "ko": {
        'A DETAILS   B BACK': ('A 자세히   B 뒤로','hint'),
        'DETAILS': ('자세히','text'),
        'THE PC IS SLOW. CLOSE OTHER APPS ON IT': ('PC가 느립니다. 다른 앱을 닫으세요','text'),
        'Connected. Waiting for the other handheld...': ('연결됨. 상대 기기를 기다리는 중...','text'),
        'ALSO RINGS DURING GAMES': ('게임 중에도 울립니다','text'),
        "Couldn't sign in. Try again.": ('로그인하지 못했습니다. 다시 시도하세요.','wrap'),
        "Achievements you earn offline are saved on the card and sent the next time you're online.": ('오프라인에서 달성한 업적은 카드에 저장되며 다음에 온라인에 연결하면 전송됩니다.','wrap'),
        "Achievements aren't earned while signed out. Unsent ones are saved on the card and sent after you sign in again.": ('로그아웃 상태에서는 업적을 얻을 수 없습니다. 아직 전송되지 않은 업적은 카드에 저장되며 다시 로그인하면 전송됩니다.','wrap'),
    },
    "zh": {
        'A DETAILS   B BACK': ('A 详情   B 返回','hint'),
        'DETAILS': ('详情','text'),
        'THE PC IS SLOW. CLOSE OTHER APPS ON IT': ('电脑太慢。请关闭其他应用','text'),
        'Connected. Waiting for the other handheld...': ('已连接。等待对方掌机...','text'),
        'ALSO RINGS DURING GAMES': ('游戏中也会响','text'),
        "Couldn't sign in. Try again.": ('无法登录。请重试。','text'),
        "Achievements you earn offline are saved on the card and sent the next time you're online.": ('离线获得的成就会保存在卡上，下次联网时发送。','wrap'),
        "Achievements aren't earned while signed out. Unsent ones are saved on the card and sent after you sign in again.": ('未登录时无法获得成就。未发送的成就保存在卡上，重新登录后发送。','wrap'),
    },
    "ru": {
        'A DETAILS   B BACK': ('A ПОДРОБНО   B НАЗАД','hint'),
        'DETAILS': ('ПОДРОБНОСТИ','text'),
        'THE PC IS SLOW. CLOSE OTHER APPS ON IT': ('ПК МЕДЛЕННЫЙ. ЗАКРОЙТЕ ДРУГИЕ ПРИЛОЖЕНИЯ','text'),
        'Connected. Waiting for the other handheld...': ('ПОДКЛЮЧЕНО. ЖДЕМ ВТОРУЮ КОНСОЛЬ...','text'),
        'ALSO RINGS DURING GAMES': ('ЗВОНИТ И В ИГРЕ','text'),
        "Couldn't sign in. Try again.": ('НЕ УДАЛОСЬ ВОЙТИ. ПОВТОРИТЕ ПОПЫТКУ.','wrap'),
        "Achievements you earn offline are saved on the card and sent the next time you're online.": ('ДОСТИЖЕНИЯ, ПОЛУЧЕННЫЕ БЕЗ СЕТИ, СОХРАНЯЮТСЯ НА КАРТЕ И ОТПРАВЛЯЮТСЯ ПРИ СЛЕДУЮЩЕМ ПОДКЛЮЧЕНИИ.','wrap'),
        "Achievements aren't earned while signed out. Unsent ones are saved on the card and sent after you sign in again.": ('БЕЗ ВХОДА В АККАУНТ ДОСТИЖЕНИЯ НЕ НАЧИСЛЯЮТСЯ. НЕОТПРАВЛЕННЫЕ ХРАНЯТСЯ НА КАРТЕ И ОТПРАВЛЯЮТСЯ ПОСЛЕ ВХОДА.','wrap'),
    },
}
MENU={
    "es": {"ADD GAME BOY, NES, SNES, MEGA DRIVE, ARCADE OR PSP GAMES":"AÑADE JUEGOS: GAME BOY, NES, SNES, MEGA DRIVE, ARCADE O PSP"},
    "fr": {'ADD GAME BOY, NES, SNES, MEGA DRIVE, ARCADE OR PSP GAMES':'AJOUTEZ : GAME BOY, NES, SNES, MEGA DRIVE, ARCADE OU PSP'},
    "de": {'FASTEST GRAPHICS. APPLIES TO THE NEXT GAME': 'SCHNELLSTE GRAFIK. AB NÄCHSTEM SPIEL', 'THE MOST WIDELY USED': 'AM WEITESTEN VERBREITET', 'SOME GAMES ONLY WORK ON ONE': 'MANCHE SPIELE LAUFEN NUR AUF EINEM', 'ADD GAME BOY, NES, SNES, MEGA DRIVE, ARCADE OR PSP GAMES': 'SPIELE HINZUFÜGEN: GB, NES, SNES, MD, ARCADE ODER PSP', 'FASTEST': 'AM RASCHSTEN', 'OPENS FASTEST. EXTRAS YOU': 'STARTET AM RASCHSTEN.', 'TURN ON STILL WORK': 'AKTIVE EXTRAS BLEIBEN AN'},
    "it": {'FASTEST GRAPHICS. APPLIES TO THE NEXT GAME': 'GRAFICA PIÙ VELOCE. DAL PROSSIMO GIOCO', 'THE MOST WIDELY USED': 'IL PIÙ DIFFUSO', 'SOME GAMES ONLY WORK ON ONE': 'ALCUNI GIOCHI FUNZIONANO SOLO SU UNO', 'ADD GAME BOY, NES, SNES, MEGA DRIVE, ARCADE OR PSP GAMES': 'AGGIUNGI: GAME BOY, NES, SNES, MEGA DRIVE, ARCADE O PSP', 'OPENS FASTEST. EXTRAS YOU': 'APRE PIÙ IN FRETTA.', 'TURN ON STILL WORK': 'GLI EXTRA ATTIVI FUNZIONANO'},
    "pt": {'THE MOST WIDELY USED': 'O MAIS USADO', 'SOME GAMES ONLY WORK ON ONE': 'ALGUNS JOGOS SÓ FUNCIONAM EM UM', 'ADD GAME BOY, NES, SNES, MEGA DRIVE, ARCADE OR PSP GAMES': 'ADICIONE: GAME BOY, NES, SNES, MEGA DRIVE, ARCADE OU PSP', 'FASTEST': 'MAIS RÁPIDO', 'OPENS FASTEST. EXTRAS YOU': 'ABRE MAIS RÁPIDO.', 'TURN ON STILL WORK': 'EXTRAS ATIVOS FUNCIONAM'},
    "ja": {'THE MOST WIDELY USED': '最も広く使われています', 'SOME GAMES ONLY WORK ON ONE': '一方でしか動かないゲームもあります', 'ADD GAME BOY, NES, SNES, MEGA DRIVE, ARCADE OR PSP GAMES': 'GB, NES, SNES, MD, アーケード, PSPのゲームを追加', 'NOT ENOUGH DATA YET': 'まだデータが不足しています', 'UPDATER': 'アップデート', 'VIBRATION': '振動'},
    "ko": {'THE MOST WIDELY USED': '가장 널리 사용됨', 'SOME GAMES ONLY WORK ON ONE': '일부 게임은 한쪽에서만 실행됨', 'ADD GAME BOY, NES, SNES, MEGA DRIVE, ARCADE OR PSP GAMES': 'GB, NES, SNES, MD, 아케이드, PSP 게임을 추가하세요', 'NOT ENOUGH DATA YET': '아직 데이터가 부족함'},
    "zh": {'THE MOST WIDELY USED': '用得最多', 'SOME GAMES ONLY WORK ON ONE': '有些游戏只在其中一个能运行', 'ADD GAME BOY, NES, SNES, MEGA DRIVE, ARCADE OR PSP GAMES': '请添加GB, NES, SNES, MD, 街机或PSP游戏', 'NOT ENOUGH DATA YET': '数据还不足'},
    "ru": {'THE MOST WIDELY USED': 'САМЫЙ РАСПРОСТРАНЕННЫЙ', 'SOME GAMES ONLY WORK ON ONE': 'НЕКОТОРЫЕ ИГРЫ РАБОТАЮТ ЛИШЬ НА ОДНОМ', 'ADD GAME BOY, NES, SNES, MEGA DRIVE, ARCADE OR PSP GAMES': 'ДОБАВЬТЕ ИГРЫ: GB, NES, SNES, MD, АРКАДЫ, PSP', 'NOT ENOUGH DATA YET': 'ПОКА МАЛО ДАННЫХ'},
}
cc=shutil.which(os.environ.get("CC","cc"))
if sys.platform!="linux" or not cc:
    print("SKIP: native reviewed wording needs Linux and a C compiler")
    sys.exit(77)
for lang, expected in MENU.items():
    rows=dict(line.split("\t",1) for line in (ROOT/"launcher/menu-text"/f"{lang}.tsv").read_text().splitlines() if "\t" in line and not line.startswith("#"))
    for key,value in expected.items(): assert rows[key]==value,(lang,key,rows[key])
with tempfile.TemporaryDirectory(prefix="bird-z1-wording-") as tmp:
    work=Path(tmp);words=work/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (work/"layout").write_text("normal\n");(work/"style").write_text("colour\n")
    source=work/"wording.c"
    source.write_text(r'''
#include "bird-kit.h"
#include <assert.h>
#include <string.h>
static struct kit_event none(int limit,void *data){(void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};}
int main(int argc,char **argv){
    assert(argc==4);kit_open_inside(none,NULL);kit_page("APP");
    assert(!strcmp(kit_word(argv[1]),argv[2]));
    if(!strcmp(argv[3],"hint")) {
        assert(kit_hint_width(argv[1])>0 && kit_hint_width(argv[1])<=KIT_W);
        kit_help(argv[1]);
    } else if(!strcmp(argv[3],"wrap")) {
        int end=kit_text_wrap(50,80,KIT_W-100,2,KIT_TEXT,argv[1]);
        assert(end>80 && end<=190);
    } else {
        assert(kit_text_width(argv[1],2)>0 && kit_text_width(argv[1],2)<=KIT_W-100);
        kit_status(argv[1]);
    }
    return 0;
}
''')
    count=0
    for device in (None,"rg35xxsp","rgcubexx"):
        exe=work/"check"; flags=[]
        if device:flags=[f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/{device}/bird-device-contract.h"']
        subprocess.run([cc,"-std=gnu11","-O1","-Wall","-Wextra","-Werror","-I",KIT,*flags,
                        source,KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm","-o",exe],check=True)
        for lang, reviewed in REVIEWED.items():
            env={**os.environ,"KIT_WORDS":str(words),"KIT_LANGUAGE":lang,"KIT_LAYOUT":str(work/"layout"),"KIT_LAYOUT_STYLE":str(work/"style")}
            for key,(value,kind) in reviewed.items():
                subprocess.run([exe,key,value,kind],env=env,check=True,timeout=10)
                count+=1
    print(f"PASS {count} reviewed native wording/fit checks and {sum(map(len,MENU.values()))} menu notes")

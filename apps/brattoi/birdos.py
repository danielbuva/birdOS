#!/usr/bin/env python3
"""Brattoi on birdOS. Sets where things are and what the help is about, then
runs Brattoi's own screens (docs/APPS.md). No network: the app store fetches the models."""

import os
import sys

APP = os.environ.get("BIRD_APP") or os.path.dirname(os.path.abspath(__file__))
HOME = os.environ.get("BIRD_HOME") or os.environ["HOME"]
FILES = os.environ.get("BIRD_FILES") or HOME
CHAT_MODELS = ("Qwen2.5-0.5B-Instruct-Q4_0.gguf", "SmolLM2-360M-Instruct-Q4_0.gguf")

QUESTIONS = [
    "How do I add games?",
    "Where do BIOS files go?",
    "How do I leave a game?",
    "How do I change the brightness?",
    "How do I make a favorite?",
    "How do I update birdOS?",
    "How do I make the battery last longer?",
    "How do I change the home tiles?",
]

sys.path.insert(0, APP)
sys.dont_write_bytecode = True  # the package is read-only
os.environ.setdefault("BRATTOI_FONT", os.path.join(APP, "DejaVuSans.ttf"))


def setup():
    """Point Brattoi at the app's folders. Returns its screens, ready to run."""
    import gui
    ask, chat, models = gui.ask, gui.chat, gui.models

    ask.LLAMA = os.path.join(APP, "bin", "llama-completion")
    ask.PACK = os.path.join(APP, "help.jsonl")
    ask.HERE = models.HERE = FILES
    ask.MODEL = ""
    chat.MODEL_SETTING = os.path.join(HOME, "model.txt")
    chat.CONTROLS_SEEN = os.path.join(HOME, "controls_seen")

    ask.NAME, ask.SITE = "birdOS", "github.com/danielbuva/birdOS"
    ask.HELP_SYSTEM = (
        "You are a helper for birdOS, the system of this handheld game console. "
        "Answer the question using only the notes about birdOS, in two or three short sentences. "
        "If the notes do not answer it, say you are not sure. "
        "Never mention shops, stores or buying games."
    )
    ask.SYNONYMS = {"rom": "games", "roms": "games", "game": "games", "favourite": "favorite",
                    "favorites": "favorite", "quit": "leave", "exit": "leave", "upgrade": "update"}
    chat.HELP_QUESTIONS = QUESTIONS
    chat.DOCS_DATE = "December 2026"
    chat.WARNING = chat.WARNING.replace("and MustardOS ", "").replace("muos.dev", "the birdOS page")
    qwen = next((f for f in CHAT_MODELS if os.path.isfile(os.path.join(FILES, f))), CHAT_MODELS[0])
    chat.AUTO_FILES = dict(chat.AUTO_FILES, chat=qwen)
    if qwen != CHAT_MODELS[0]:
        chat.AUTO_LABEL = "Auto: Granite help, SmolLM2 chat"

    # Only what is on the card: adding a model is the app store's job.
    all_rows = gui.ModelsScreen.rows
    gui.ModelsScreen.rows = lambda self: [r for r in all_rows(self) if r[3] is None or models.installed(r[3])]
    gui.ModelsScreen.NOTE = "Best for help first. Add models in the app store."

    # A small model often says only part of an answer, and takes a while to start.
    # The note it reads is right and ready at once, so show it first.
    start_talk = gui.Talk.__init__

    def talk(self, app, title, system=None, first=None, question=None):
        start_talk(self, app, title, system, first, question)
        hits = ask.search(app.docs, question) if question else []
        if hits:
            self.entries.insert(1, ["", hits[0][1]["text"]])
    gui.Talk.__init__ = talk

    def model_ready(self):
        if ask.MODEL and os.path.isfile(ask.MODEL):
            return True
        self.push(gui.Menu(self, "Brattoi needs a brain", [], None,
                           note="No model is on the card. Add Brattoi's models in the app store."))
        return False
    gui.App.model_ready = model_ready
    return gui


def cache(advice):
    """Start reading the help model while the person picks, or drop the models from memory."""
    for name in os.listdir(FILES):
        if name.endswith(".gguf") and (advice != os.POSIX_FADV_WILLNEED or name.startswith("granite")):
            try:
                with open(os.path.join(FILES, name), "rb") as model:
                    os.posix_fadvise(model.fileno(), 0, 0, advice)
            except OSError:
                pass


if __name__ == "__main__":
    gui = setup()
    cache(os.POSIX_FADV_WILLNEED)
    code = gui.main()
    cache(os.POSIX_FADV_DONTNEED)
    sys.exit(code)

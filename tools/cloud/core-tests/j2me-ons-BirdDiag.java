// SPDX-License-Identifier: GPL-2.0-or-later
// Original MIDP diagnostic; no imported art, fonts, code, or recordings.
import javax.microedition.midlet.MIDlet;
import javax.microedition.lcdui.Canvas;
import javax.microedition.lcdui.Display;
import javax.microedition.lcdui.Graphics;
import javax.microedition.media.Manager;

public final class BirdDiag extends MIDlet {
    protected void startApp() {
        Screen s = new Screen();
        s.setFullScreenMode(true);
        Display.getDisplay(this).setCurrent(s);
    }
    protected void pauseApp() {}
    protected void destroyApp(boolean unconditional) {}

    static final class Screen extends Canvas {
        private boolean fired;
        protected void paint(Graphics g) {
            int w = getWidth();
            int h = getHeight();
            g.setColor(0x102231);
            g.fillRect(0, 0, w, h);
            g.setColor(fired ? 0x3cd066 : 0xf3a12b);
            g.fillRect(w / 8, h / 6, 3 * w / 4, h / 6);
            g.setColor(0x53b9d3);
            for (int i = 0; i < 6; i++) {
                int x = w / 8 + i * w / 8;
                int y = h / 2 + (i % 3) * h / 16;
                g.fillRect(x, y, w / 12, h / 8);
            }
            g.setColor(fired ? 0xd9f9bb : 0x70491b);
            g.fillRect(w / 8, 5 * h / 6, 3 * w / 4, h / 16);
        }

        protected void keyPressed(int key) {
            if (fired || getGameAction(key) != FIRE) return;
            fired = true;
            repaint();
            try {
                // One isolated, steady diagnostic tone, not music.
                Manager.playTone(69, 350, 70);
            } catch (Exception ignored) {
                // Video response remains independent; missing PCM fails
                // the audio gate externally rather than hiding the signal.
            }
        }
    }
}

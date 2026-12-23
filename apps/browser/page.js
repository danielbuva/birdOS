// SPDX-License-Identifier: GPL-2.0-or-later
// What the pad needs to know about a page. Runs in a world of its own, so the page can't see or
// change it, and does nothing until a button asks. Positions are screen pixels: the zoom is taken out here.
(() => {
    if (globalThis.bird) return;
    const TARGETS = 'a[href],button,input:not([type=hidden]),select,textarea,summary,label,iframe,area[href],' +
        '[onclick],[contenteditable=""],[contenteditable=true],[tabindex]:not([tabindex="-1"]),' +
        '[role=button],[role=link],[role=tab],[role=menuitem],[role=checkbox],[role=radio],[role=switch],[role=option]';
    const zoom = () => 720 / innerWidth;
    const off = el => el.disabled || el.getAttribute('aria-disabled') === 'true';

    // Sites also mark whole sections of a page so that a keyboard can scroll them. Those are no buttons.
    const REAL = 'a,button,input,select,textarea,summary,iframe,area,[contenteditable]';
    const section = el => !el.matches(REAL) && (el.offsetHeight > innerHeight / 2 && el.offsetWidth > innerWidth / 2 ||
        !el.matches('label,[role=button],[role=link],[role=option]') && el.querySelector(TARGETS) !== null);

    // The part of a target that is on screen and really gets the click: a link over two lines has two boxes.
    function* boxes(el) {
        let frame = el.getClientRects();
        // A link around a picture can have an empty box of its own.
        if (el.firstElementChild && ![...frame].some(r => r.width > 3 && r.height > 3))
            frame = el.firstElementChild.getClientRects();
        for (const r of frame) {
            const l = Math.max(r.left, 0), t = Math.max(r.top, 0);
            const right = Math.min(r.right, innerWidth), b = Math.min(r.bottom, innerHeight);
            if (right - l > 3 && b - t > 3) yield {el, l, t, r: right, b, x: (l + right) / 2, y: (t + b) / 2};
        }
    }
    function top(x, y) {
        let el = document.elementFromPoint(x, y);
        while (el && el.shadowRoot) {
            const inner = el.shadowRoot.elementFromPoint(x, y);
            if (!inner || inner === el) break;
            el = inner;
        }
        return el;
    }
    function hit(box) {
        const el = top(box.x, box.y);
        return el && (box.el === el || box.el.contains(el) || el.contains(box.el) && el.closest(TARGETS) === box.el ||
            box.el.getRootNode().host && box.el.getRootNode().host.contains(el));
    }
    function* all(root = document) {
        for (const el of root.querySelectorAll(TARGETS)) if (!off(el) && !section(el)) yield* boxes(el);
        for (const el of root.querySelectorAll('*')) if (el.shadowRoot) yield* all(el.shadowRoot);
    }
    const say = b => { const z = zoom(); return [b.x, b.y, b.l, b.t, b.r - b.l, b.b - b.t].map(v => Math.round(v * z)).join(' '); };

    globalThis.bird = {
        // The next target that way, or nothing: then the caller scrolls.
        next(dir, x, y, l, t, w, h) {
            const z = zoom();
            [x, y, l, t, w, h] = [x / z, y / z, l / z, t / z, w / z, h / z];
            const from = w ? {l, t, r: l + w, b: t + h} : {l: x, t: y, r: x, b: y};
            const found = [];
            for (const b of all()) {
                let along, aside;
                if (dir === 'down' || dir === 'up') {
                    along = dir === 'down' ? b.t - from.b : from.t - b.b;
                    aside = Math.max(0, b.l - from.r, from.l - b.r);
                    aside = aside * 2 + Math.abs(b.l - from.l) * .1;
                } else {
                    along = dir === 'right' ? b.l - from.r : from.l - b.r;
                    aside = Math.max(0, b.t - from.b, from.t - b.b) * 6;
                }
                if (along < -3 || dir !== 'down' && dir !== 'up' && aside > 90) continue;
                // A label's own box and the field in it are one target.
                if (Math.abs(b.x - x) < 2 && Math.abs(b.y - y) < 2) continue;
                found.push([Math.max(0, along) + aside, b]);
            }
            found.sort((a, b) => a[0] - b[0]);
            for (const [score, b] of found) if (hit(b)) {
                // Something far away with text in between: scroll first, so nothing is skipped unread.
                if ((dir === 'down' || dir === 'up') && score > innerHeight * .55) return '';
                return say(b);
            }
            return '';
        },
        // What A would press here, with a little help for a thumb. Empty when there is nothing near.
        near(x, y, reach) {
            const z = zoom(); x /= z; y /= z; reach /= z;
            const under = top(x, y), target = under && under.closest(TARGETS);
            if (target && !off(target) && !section(target))
                for (const b of boxes(target)) if (x >= b.l && x <= b.r && y >= b.t && y <= b.b) return say({...b, x, y});
            let best = null, least = reach;
            for (const b of all()) {
                const d = Math.hypot(Math.max(0, b.l - x, x - b.r), Math.max(0, b.t - y, y - b.b));
                if (d < least && hit(b)) { least = d; best = b; }
            }
            return best ? say(best) : '';
        },
        // What is under the cursor stays there while the text size changes.
        hold(x, y) {
            const z = zoom(), el = top(x / z, y / z);
            if (!el) return;
            const before = el.getBoundingClientRect(), part = before.height ? (y / z - before.top) / before.height : 0;
            addEventListener('resize', () => {
                const now = el.getBoundingClientRect();
                scrollBy({top: now.top + part * now.height - y / zoom(), behavior: 'instant'});
            }, {once: true});
        },
        // Is the field under the pointer the one with the focus?
        editing(x, y) {
            const el = document.activeElement, z = zoom();
            if (!el || !(el.isContentEditable || el.matches('textarea,input:not([type=button],[type=submit],[type=reset],[type=checkbox],[type=radio],[type=range],[type=file],[type=color],[type=image])')) ||
                el.readOnly) return '';
            const r = el.getBoundingClientRect();
            return x / z >= r.left && x / z <= r.right && y / z >= r.top && y / z <= r.bottom ? 'y' : '';
        },
        // The field that has the focus: what to call it, what is in it, and how it ends.
        field() {
            let el = document.activeElement;
            while (el && el.shadowRoot && el.shadowRoot.activeElement) el = el.shadowRoot.activeElement;
            if (el && el.tagName === 'IFRAME') return '';
            if (!el) return '';
            const label = el.labels && el.labels[0] && el.labels[0].innerText || el.getAttribute('aria-label') ||
                el.placeholder || el.name || '';
            const value = el.isContentEditable ? el.innerText : el.value || '';
            const form = el.form, texts = form ? [...form.elements].filter(e =>
                e.matches('input:not([type]),input[type=text],input[type=search],input[type=email],input[type=url],input[type=password],textarea') &&
                e.offsetWidth) : [];
            const go = el.tagName === 'INPUT' && (el.type === 'search' || el.getAttribute('role') === 'searchbox' ||
                el.enterKeyHint === 'search' || el.enterKeyHint === 'go' || texts.length === 1);
            // The answer replaces what is there.
            if (el.select) el.select();
            else if (el.isContentEditable) getSelection().selectAllChildren(el);
            return [go ? 'go' : 'stay', el.maxLength > 0 ? el.maxLength : 0, label.trim().replace(/\s+/g, ' ').slice(0, 60), value].join('\n');
        },
    };
})();

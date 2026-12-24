autowatch = 1;
inlets = 1;
outlets = 0;

mgraphics.init();
mgraphics.relative_coords = 0;
mgraphics.autofill = 0;

var BG        = [0.11, 0.11, 0.12, 1.0];
var HEADER_BG = [0.15, 0.15, 0.17, 1.0];
var BORDER    = [0.26, 0.26, 0.29, 1.0];
var TEXT_MAIN = [0.89, 0.89, 0.91, 1.0];
var TEXT_DIM  = [0.56, 0.56, 0.60, 1.0];

var PERSONA_COLORS = {
    "RUST":      [0.90, 0.44, 0.20, 1.0],
    "ZERO":      [0.32, 0.74, 0.88, 1.0],
    "DIALECTIC": [0.68, 0.50, 0.94, 1.0],
    "SYSTEM":    [0.55, 0.55, 0.58, 1.0]
};

var clashHeader = "IDLE — Master feed ready on UDP port 11005";
var clashActive = false;
var feedItems = []; // { kind: "arg"|"action", persona: "RUST", text: "..." }
var MAX_ITEMS = 16;

function personaColor(name) {
    var k = String(name || "SYSTEM").toUpperCase();
    return PERSONA_COLORS[k] || PERSONA_COLORS["SYSTEM"];
}

function clash_start(pA, moodA, pB, moodB, trigger) {
    var trig = trigger ? "  //  " + String(trigger) : "";
    clashHeader =
        String(pA || "").toUpperCase() + " (" + String(moodA || "") + ")" +
        "  vs  " +
        String(pB || "").toUpperCase() + " (" + String(moodB || "") + ")" +
        trig;
    clashActive = true;
    feedItems = [];
    mgraphics.redraw();
}

function clash_arg() {
    var args = arrayfromargs(arguments);
    if (args.length < 2) return;
    var persona = String(args[0]).toUpperCase();
    var text = args.slice(1).join(" ");
    feedItems.push({ kind: "arg", persona: persona, text: text });
    if (feedItems.length > MAX_ITEMS) feedItems.shift();
    mgraphics.redraw();
}

function clash_action() {
    var args = arrayfromargs(arguments);
    if (args.length < 2) return;
    var persona = String(args[0]).toUpperCase();
    var text = args.slice(1).join(" ");
    feedItems.push({ kind: "action", persona: persona, text: text });
    if (feedItems.length > MAX_ITEMS) feedItems.shift();
    mgraphics.redraw();
}

function clash_end() {
    clashActive = false;
    mgraphics.redraw();
}

function clear() {
    clashHeader = "IDLE — Master feed ready on UDP port 11005";
    clashActive = false;
    feedItems = [];
    mgraphics.redraw();
}

function wrapLines(text, maxWidth) {
    var words = String(text).split(/\s+/);
    var out = [];
    var line = "";
    for (var i = 0; i < words.length; i++) {
        var candidate = line.length ? line + " " + words[i] : words[i];
        if (mgraphics.text_measure(candidate)[0] > maxWidth && line.length > 0) {
            out.push(line);
            line = words[i];
        } else {
            line = candidate;
        }
    }
    if (line.length) out.push(line);
    return out;
}

function paint() {
    var w = box.rect[2] - box.rect[0];
    var h = box.rect[3] - box.rect[1];
    var headerH = 24;
    var pad = 8;

    // Main canvas
    mgraphics.set_source_rgba(BG);
    mgraphics.rectangle(0, 0, w, h);
    mgraphics.fill();

    // Header strip
    mgraphics.set_source_rgba(HEADER_BG);
    mgraphics.rectangle(0, 0, w, headerH);
    mgraphics.fill();

    // Live clash indicator
    mgraphics.set_source_rgba(clashActive ? [0.24, 0.86, 0.46, 1.0] : [0.42, 0.42, 0.46, 1.0]);
    mgraphics.ellipse(pad, 8, 8, 8);
    mgraphics.fill();

    mgraphics.select_font_face("Helvetica Neue");
    mgraphics.set_font_size(10.5);
    mgraphics.set_source_rgba(clashActive ? TEXT_MAIN : TEXT_DIM);
    mgraphics.move_to(pad + 14, 16);
    mgraphics.show_text(clashHeader);

    // Borders
    mgraphics.set_source_rgba(BORDER);
    mgraphics.set_line_width(1);
    mgraphics.move_to(0, headerH);
    mgraphics.line_to(w, headerH);
    mgraphics.stroke();
    mgraphics.rectangle(0.5, 0.5, w - 1, h - 1);
    mgraphics.stroke();

    // Bottom-up feed so latest arguments & split actions stay in view
    var y = h - pad;
    var badgeW = 72;
    var textX = pad + badgeW + 8;
    var maxW = Math.max(80, w - textX - pad);

    for (var i = feedItems.length - 1; i >= 0; i--) {
        var item = feedItems[i];
        var col = personaColor(item.persona);
        var isAction = (item.kind === "action");

        mgraphics.set_font_size(10);
        var lines = wrapLines(item.text, maxW);
        var lineH = 13;
        var rowH = Math.max(16, lines.length * lineH + 4);
        var top = y - rowH;

        if (top < headerH + 2) break;

        if (isAction) {
            mgraphics.set_source_rgba(col[0], col[1], col[2], 0.16);
            mgraphics.rectangle_rounded(pad - 2, top, w - pad * 2 + 4, rowH, 4, 4);
            mgraphics.fill();
        }

        mgraphics.set_source_rgba(col[0], col[1], col[2], isAction ? 0.92 : 0.24);
        mgraphics.rectangle_rounded(pad, top + 2, badgeW, 13, 3, 3);
        mgraphics.fill();

        mgraphics.set_font_size(8.8);
        mgraphics.set_source_rgba(isAction ? [0.08, 0.08, 0.09, 1.0] : col);
        mgraphics.move_to(pad + 4, top + 12);
        mgraphics.show_text(isAction ? "ACT:" + item.persona.slice(0, 5) : item.persona);

        mgraphics.set_font_size(10);
        mgraphics.set_source_rgba(isAction ? TEXT_MAIN : [0.81, 0.81, 0.85, 1.0]);
        for (var l = 0; l < lines.length; l++) {
            mgraphics.move_to(textX, top + 12 + l * lineH);
            mgraphics.show_text(lines[l]);
        }

        y = top - 4;
    }
}

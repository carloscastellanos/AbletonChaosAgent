autowatch = 1;
inlets = 1;
outlets = 1;

function list() {
    var args = arrayfromargs(arguments);
    if (args.length < 2) return;
    load_on_track(parseInt(args[0], 10), args.slice(1).join(" "));
}

function load_on_track(trackIdx, targetName) {
    var songView = new LiveAPI("live_set view");
    var trackPath = "live_set tracks " + trackIdx;
    var trackCheck = new LiveAPI(trackPath);
    if (!trackCheck || trackCheck.id === "0") {
        outlet(0, "error invalid track index " + trackIdx);
        return;
    }
    songView.set("selected_track", ["id", trackCheck.id]);

    var app = new LiveAPI("live_app");
    var browserId = app.get("browser");
    if (!browserId || browserId[0] !== "id") {
        outlet(0, "error browser unavailable");
        return;
    }

    var browser = new LiveAPI("id " + browserId[1]);
    var itemId = find_item_recursive(browser, "instruments", targetName.toLowerCase());
    if (!itemId) {
        itemId = find_item_recursive(browser, "midi_effects", targetName.toLowerCase());
    }
    if (!itemId) {
        itemId = find_item_recursive(browser, "audio_effects", targetName.toLowerCase());
    }

    if (itemId) {
        browser.call("load_item", "id", itemId);
        outlet(0, "loaded " + targetName + " on live_track " + (trackIdx + 1));
    } else {
        outlet(0, "not_found " + targetName);
    }
}

function find_item_recursive(browser, propName, needle) {
    var raw = browser.get(propName);
    if (!raw) return null;
    for (var i = 0; i < raw.length; i++) {
        if (raw[i] === "id" && i + 1 < raw.length) {
            var child = new LiveAPI("id " + raw[i + 1]);
            var name = (child.get("name") || "").toString().toLowerCase();
            var loadable = child.get("is_loadable");
            if (loadable && Number(loadable) === 1 && name === needle) {
                return raw[i + 1];
            }
            var nested = find_item_recursive(child, "children", needle);
            if (nested) return nested;
        }
    }
    return null;
}

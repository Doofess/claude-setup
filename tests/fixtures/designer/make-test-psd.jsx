#target photoshop
#include "../../../skills/designer-photoshop/scripts/lib.jsxinc"
// The throwaway document of the Photoshop tests: a layered 1600 x 1000 PSD on a transparent background, a panel at
// (100, 100) to (1500, 900), a blue block, an orange ellipse and a text layer. arguments[0] = the PSD to write.
var A = arguments;
runJob('', function () {
    var oldUnits = app.preferences.rulerUnits;
    app.preferences.rulerUnits = Units.PIXELS;
    try {
        // Transparent background, so the PNG export has real alpha.
        var doc = app.documents.add(1600, 1000, 72, 'designer-test', NewDocumentMode.RGB, DocumentFill.TRANSPARENT);
        function fillRect(name, x, y, w, h, r, g, b) {
            var lyr = doc.artLayers.add();
            lyr.name = name;
            doc.selection.select([[x, y], [x + w, y], [x + w, y + h], [x, y + h]]);
            var c = new SolidColor(); c.rgb.red = r; c.rgb.green = g; c.rgb.blue = b;
            doc.selection.fill(c);
            doc.selection.deselect();
            return lyr;
        }
        fillRect('Panel', 100, 100, 1400, 800, 240, 240, 236);
        fillRect('Blue block', 200, 250, 500, 400, 40, 90, 200);
        var circ = doc.artLayers.add(); circ.name = 'Orange ellipse';
        doc.selection.select(ellipsePts(900, 250, 450, 450));
        var c2 = new SolidColor(); c2.rgb.red = 235; c2.rgb.green = 120; c2.rgb.blue = 30;
        doc.selection.fill(c2); doc.selection.deselect();
        var t = doc.artLayers.add();
        t.kind = LayerKind.TEXT; t.name = 'Title';
        t.textItem.contents = 'Designer test';
        t.textItem.size = new UnitValue(96, 'px');
        t.textItem.position = [new UnitValue(200, 'px'), new UnitValue(200, 'px')];
        var tc = new SolidColor(); tc.rgb.red = 20; tc.rgb.green = 20; tc.rgb.blue = 20;
        t.textItem.color = tc;
        var f = new File(A[0]);
        var o = new PhotoshopSaveOptions(); o.layers = true; o.embedColorProfile = true;
        doc.saveAs(f, o, false, Extension.LOWERCASE);
        var n = doc.layers.length;
        doc.close(SaveOptions.DONOTSAVECHANGES);
        return { saved: f.fsName, layers: n };
    } finally {
        app.preferences.rulerUnits = oldUnits;
    }
});
// Polygon approximation of an ellipse (selection.select takes a point list).
function ellipsePts(x, y, w, h) {
    var pts = [], cx = x + w / 2, cy = y + h / 2;
    for (var i = 0; i < 72; i++) {
        var a = i / 72 * 2 * Math.PI;
        pts.push([cx + Math.cos(a) * w / 2, cy + Math.sin(a) * h / 2]);
    }
    return pts;
}

#target photoshop
#include "lib.jsxinc"
// Saves a small JPEG of a document from a merged duplicate, leaving the source untouched.
// arguments[0] = source, arguments[1] = output JPEG, arguments[2] = long edge px (default 800),
// arguments[3] = result JSON path ('' for none). photoshop.ps1 always passes all four: reading past the end throws.
var A = arguments; // captured at the top: inside a function, `arguments` is that function's own
runJob(A[3], function () {
    var oldUnits = app.preferences.rulerUnits;
    app.preferences.rulerUnits = Units.PIXELS;
    var src = null, dup = null, srcWasOpen = false;
    try {
        var srcFile = new File(A[0]);
        if (!srcFile.exists) throw new Error('Not found: ' + A[0]);
        // Reuse the document if the user already has it open; never close it then.
        for (var i = 0; i < app.documents.length; i++) {
            if (app.documents[i].fullName && app.documents[i].fullName.fsName == srcFile.fsName) { src = app.documents[i]; srcWasOpen = true; break; }
        }
        if (!src) src = app.open(srcFile);
        dup = src.duplicate(src.name.replace(/\.[^.]+$/, '') + '-preview', true); // merged copy
        if (!srcWasOpen) { src.close(SaveOptions.DONOTSAVECHANGES); src = null; }
        var longEdge = parseInt(A[2], 10) || 800;
        var w = dup.width.as('px'), h = dup.height.as('px');
        var s = longEdge / Math.max(w, h);
        if (s < 1) dup.resizeImage(new UnitValue(Math.round(w * s), 'px'), new UnitValue(Math.round(h * s), 'px'), null, ResampleMethod.BICUBICSHARPER);
        if (dup.mode != DocumentMode.RGB) dup.changeMode(ChangeMode.RGB);
        dup.flatten(); // JPEG has no alpha: transparency becomes the background colour (white by default)
        dup.bitsPerChannel = BitsPerChannelType.EIGHT;
        var jo = new JPEGSaveOptions(); jo.quality = 8; jo.embedColorProfile = true;
        var out = new File(A[1]);
        dup.saveAs(out, jo, true, Extension.LOWERCASE); // asCopy = true
        return { jpeg: out.fsName, width: dup.width.as('px'), height: dup.height.as('px') };
    } finally {
        if (dup) dup.close(SaveOptions.DONOTSAVECHANGES);
        if (src && !srcWasOpen) src.close(SaveOptions.DONOTSAVECHANGES);
        app.preferences.rulerUnits = oldUnits;
    }
});

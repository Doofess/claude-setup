#target photoshop
#include "lib.jsxinc"
// Exports PNG-24 with real alpha at each long-edge size through Save for Web, each from its own duplicate.
// arguments[0] = source, arguments[1] = output folder, arguments[2] = comma list of long-edge sizes ("1024,512,180"),
// arguments[3] = file base name ('' for the source's name), arguments[4] = result JSON path ('' for none).
// photoshop.ps1 always passes all five: reading past the end throws.
var A = arguments; // captured at the top: inside a function, `arguments` is that function's own
runJob(A[4], function () {
    var oldUnits = app.preferences.rulerUnits;
    app.preferences.rulerUnits = Units.PIXELS;
    var src = null, srcWasOpen = false, outFiles = [];
    try {
        var srcFile = new File(A[0]);
        if (!srcFile.exists) throw new Error('Not found: ' + A[0]);
        for (var i = 0; i < app.documents.length; i++) {
            if (app.documents[i].fullName && app.documents[i].fullName.fsName == srcFile.fsName) { src = app.documents[i]; srcWasOpen = true; break; }
        }
        if (!src) src = app.open(srcFile);
        var outDir = new Folder(A[1]);
        if (!outDir.exists) outDir.create();
        var base = A[3] || src.name.replace(/\.[^.]+$/, '');
        var sizes = String(A[2]).split(',');
        var opts = new ExportOptionsSaveForWeb();
        opts.format = SaveDocumentType.PNG;
        opts.PNG8 = false;          // PNG-24
        opts.transparency = true;
        opts.interlaced = false;
        opts.includeProfile = false;
        for (var k = 0; k < sizes.length; k++) {
            var px = parseInt(sizes[k], 10);
            if (!px) continue;
            var dup = src.duplicate(base + '-' + px, false); // keep layers; merged on export
            try {
                var w = dup.width.as('px'), h = dup.height.as('px');
                var s = px / Math.max(w, h);
                dup.resizeImage(new UnitValue(Math.round(w * s), 'px'), new UnitValue(Math.round(h * s), 'px'), null, ResampleMethod.BICUBIC);
                if (dup.mode != DocumentMode.RGB) dup.changeMode(ChangeMode.RGB);
                if (dup.bitsPerChannel != BitsPerChannelType.EIGHT) dup.bitsPerChannel = BitsPerChannelType.EIGHT;
                // Save for Web rewrites file names (a space became '-'), so export to a safe temp
                // name and rename to the exact name wanted.
                var want = base + '-' + px + '.png';
                var tmp = new File(outDir.fsName + '/sfw-tmp-' + px + '.png');
                if (tmp.exists) tmp.remove();
                dup.exportDocument(tmp, ExportType.SAVEFORWEB, opts);
                if (!tmp.exists) throw new Error('Save for Web wrote no file for ' + want);
                var f = new File(outDir.fsName + '/' + want);
                if (f.exists && !f.remove()) throw new Error('Cannot replace ' + f.fsName);
                if (!tmp.rename(want)) throw new Error('Rename failed: ' + want);
                outFiles.push({ file: f.fsName, width: dup.width.as('px'), height: dup.height.as('px') });
            } finally {
                dup.close(SaveOptions.DONOTSAVECHANGES);
            }
        }
        return { files: outFiles };
    } finally {
        if (src && !srcWasOpen) src.close(SaveOptions.DONOTSAVECHANGES);
        app.preferences.rulerUnits = oldUnits;
    }
});

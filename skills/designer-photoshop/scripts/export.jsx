#target photoshop
#include "lib.jsxinc"
// Exports PNG-24 with real alpha at each long-edge size through Save for Web, each from its own duplicate.
// arguments[0] = source, arguments[1] = output folder, arguments[2] = comma list of long-edge sizes ("1024,512,180"),
// arguments[3] = file base name ('' for the source's name), arguments[4] = result JSON path ('' for none).
// photoshop.ps1 always passes all five: reading past the end throws.
var A = arguments; // captured at the top: inside a function, `arguments` is that function's own
runJob(A[4], function () {
    return withSource(A[0], function (src) {
        var outDir = new Folder(A[1]);
        if (!outDir.exists) outDir.create();
        var base = A[3] || stem(src);
        var opts = new ExportOptionsSaveForWeb();
        opts.format = SaveDocumentType.PNG;
        opts.PNG8 = false;          // PNG-24
        opts.transparency = true;
        opts.interlaced = false;
        opts.includeProfile = false;
        var sizes = String(A[2]).split(','), outFiles = [];
        for (var k = 0; k < sizes.length; k++) {
            var px = parseInt(sizes[k], 10);
            if (!px) continue;
            outFiles.push(withDuplicate(src, base + '-' + px, false, function (dup) { // keep layers; merged on export
                var w = dup.width.as('px'), h = dup.height.as('px');
                var s = px / Math.max(w, h);
                dup.resizeImage(new UnitValue(Math.round(w * s), 'px'), new UnitValue(Math.round(h * s), 'px'), null, ResampleMethod.BICUBIC);
                if (dup.mode != DocumentMode.RGB) dup.changeMode(ChangeMode.RGB);
                if (dup.bitsPerChannel != BitsPerChannelType.EIGHT) dup.bitsPerChannel = BitsPerChannelType.EIGHT;
                // photoshop.ps1 refuses an export whose sfw-tmp-<px>.png is already there: keep the two names alike.
                var f = saveForWebAs(dup, outDir, base + '-' + px + '.png', opts, 'sfw-tmp-' + px + '.png');
                return { file: f.fsName, width: dup.width.as('px'), height: dup.height.as('px') };
            }));
        }
        return { files: outFiles };
    });
});

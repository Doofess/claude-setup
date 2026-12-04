#target photoshop
#include "lib.jsxinc"
// Saves a small JPEG of a document from a merged duplicate, leaving the source untouched.
// arguments[0] = source, arguments[1] = output JPEG, arguments[2] = long edge px (default 800),
// arguments[3] = result JSON path ('' for none). photoshop.ps1 always passes all four: reading past the end throws.
var A = arguments; // captured at the top: inside a function, `arguments` is that function's own
runJob(A[3], function () {
    return withSource(A[0], function (src) {
        return withDuplicate(src, stem(src) + '-preview', true, function (dup) {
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
        });
    });
});

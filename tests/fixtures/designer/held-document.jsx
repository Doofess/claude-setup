#target photoshop
#include "../../../plugins/designer/skills/photoshop/scripts/lib.jsxinc"
// A document held open with an unsaved change, as the user holds one, for the Photoshop tests. arguments[0] = open (open
// the PSD and add a layer), layers (the open document's layer count) or close (close it unsaved); arguments[1] = the PSD.
// Each returns the layer count; layers and close throw when the document is no longer open.
var A = arguments;
runJob('', function () {
    var file = new File(A[1]), doc = null;
    for (var i = 0; i < app.documents.length && !doc; i++) {
        if (app.documents[i].name == File.decode(file.name)) doc = app.documents[i];
    }
    if (A[0] == 'open') {
        if (doc) throw new Error('Already open: ' + file.fsName);
        doc = app.open(file);
        doc.artLayers.add().name = 'Unsaved change';
    }
    if (!doc) throw new Error('Not open: ' + file.fsName);
    var n = doc.layers.length;
    if (A[0] == 'close') doc.close(SaveOptions.DONOTSAVECHANGES);
    return n;
});

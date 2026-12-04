// Keeps Photoshop busy for arguments[0] ms, as a call that outlasts its timeout does.
$.sleep(parseInt(arguments[0], 10) || 10000);
'slept';

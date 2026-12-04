// optimize.py's svgo settings: svgo's defaults, keeping every id, so named groups, layers and the references to them
// survive. svgo 4's defaults already keep the viewBox.
export default {
  multipass: true,
  plugins: [{ name: "preset-default", params: { overrides: { cleanupIds: false } } }],
};

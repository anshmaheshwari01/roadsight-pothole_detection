// The Leaflet plugins look for a global L. Importing this file first guarantees it exists
// before they load (imports run in the order they are written).
import L from "leaflet";
import "./leafletGlobal.js";
import "leaflet.markercluster";
import "leaflet.heat";
export default L;

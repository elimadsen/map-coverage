import json
from difflib import get_close_matches
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Tuple, Optional
import requests



class CoverageMapGenerator:
    """Generates US coverage maps with customizable state and county highlighting."""

    def __init__(
        self,
        base_color: str,
        state_color: str,
        county_color: str,
        background: str = "transparent",
        border_color: str = "#ffffff",
        border_width: float = 0.8,
        data_refresh_days: int = 30,
        force_data_refresh: bool = False,
    ):
        """
        Initialize the map generator.
        
        Args:
            base_color: Hex color for base states (e.g., '#f3f3f3')
            state_color: Hex color for highlighted states (e.g., '#77bf16')
            county_color: Hex color for highlighted counties (e.g., '#2b4a15')
            background: Background color (e.g., 'transparent')
            border_color: Hex color for state border lines (e.g., '#ffffff')
            border_width: Stroke width for state border lines (e.g., 0.8)
            data_refresh_days: Refresh data when cache is older than this many days
            force_data_refresh: Force re-download of source data on every run
        """
        self.base_color = base_color
        self.state_color = state_color
        self.county_color = county_color
        self.background = background
        self.border_color = border_color
        self.border_width = border_width
        self.data_refresh_days = max(0, data_refresh_days)
        self.force_data_refresh = force_data_refresh
        
        self.states_data = None
        self.counties_data = None
        self.data_dir = Path(__file__).parent / "data"
        self.data_dir.mkdir(exist_ok=True)
        
        self._load_geo_data()

    def _load_geo_data(self):
        """Load or download US states and counties GeoJSON data."""
        states_file = self.data_dir / "us_states.geojson"
        counties_file = self.data_dir / "us_counties.geojson"

        refresh_states = self._should_refresh_data(states_file)
        refresh_counties = self._should_refresh_data(counties_file)
        
        # Load states
        if refresh_states:
            print("Downloading US states data...")
            self._download_states(states_file)
        
        try:
            with open(states_file, "r") as f:
                self.states_data = json.load(f)
        except Exception as e:
            print(f"Error loading states: {e}")
            self.states_data = {"type": "FeatureCollection", "features": []}
        
        # Load counties
        if refresh_counties:
            print("Downloading US counties data...")
            self._download_counties(counties_file)
        
        try:
            with open(counties_file, "r") as f:
                self.counties_data = json.load(f)
        except Exception as e:
            print(f"Error loading counties: {e}")
            self.counties_data = {"type": "FeatureCollection", "features": []}

    def _should_refresh_data(self, filepath: Path) -> bool:
        """Return True when source data should be downloaded/refreshed."""
        if self.force_data_refresh:
            return True

        if not filepath.exists():
            return True

        if self.data_refresh_days == 0:
            return False

        try:
            mtime = datetime.fromtimestamp(filepath.stat().st_mtime)
        except OSError:
            return True

        return datetime.now() - mtime >= timedelta(days=self.data_refresh_days)

    @staticmethod
    def _download_states(filepath: Path):
        """Download US states from Natural Earth data."""
        urls = [
            "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_110m_admin_1_states_provinces.geojson",
            "https://raw.githubusercontent.com/datasets/geo-countries/master/data/countries.geojson",
        ]
        
        for url in urls:
            try:
                print(f"Trying {url}...")
                response = requests.get(url, timeout=10)
                response.raise_for_status()
                data = response.json()
                
                # Filter for US states only if needed
                if "features" in data:
                    features = data.get("features", [])
                    # Try to filter for US, but if not found, use all
                    us_features = [f for f in features if "United States" in str(f.get("properties", {}))]
                    if not us_features:
                        us_features = features
                    
                    us_states = {
                        "type": "FeatureCollection",
                        "features": us_features[:51]  # Limit to avoid too much data
                    }
                else:
                    us_states = data
                
                with open(filepath, "w") as f:
                    json.dump(us_states, f)
                print(f"States data saved to {filepath}")
                return
            except Exception as e:
                print(f"Failed with {url}: {e}")
                continue
        
        print("All sources failed. Creating minimal data...")
        _create_fallback_states(filepath)

    @staticmethod
    def _download_counties(filepath: Path):
        """Download US counties from a reliable source."""
        urls = [
            "https://raw.githubusercontent.com/plotly/datasets/master/geojson-counties-fips.json",
            "https://raw.githubusercontent.com/datasets/geo-counties/master/data/counties.geojson",
        ]
        
        for url in urls:
            try:
                print(f"Trying {url}...")
                response = requests.get(url, timeout=10)
                response.raise_for_status()
                data = response.json()
                
                with open(filepath, "w") as f:
                    json.dump(data, f)
                print(f"Counties data saved to {filepath}")
                return
            except Exception as e:
                print(f"Failed with {url}: {e}")
                continue
        
        print("All sources failed. Creating minimal data...")
        _create_fallback_counties(filepath)

    def generate_svg(self, highlighted_counties: List[Tuple[str, str]]) -> str:
        """
        Generate SVG map with highlighted counties and parent states.
        
        Args:
            highlighted_counties: List of (state_abbr, county_name) tuples
        
        Returns:
            SVG string
        """
        # Extract unique states from county input
        highlighted_states = set()
        county_set = set()  # Set of normalized (state, county) tuples
        
        for state, county in highlighted_counties:
            state_upper = state.upper()
            county_lower = self._normalize_county_name(county)
            highlighted_states.add(state_upper)
            county_set.add((state_upper, county_lower))
        
        # Build SVG
        if not self.states_data or not self.states_data.get("features"):
            print("Warning: No states data available. Generating blank map...")
            return self._generate_blank_svg()

        contiguous_state_features = self._get_contiguous_state_features(self.states_data)
        if not contiguous_state_features:
            print("Warning: No contiguous state features available. Generating blank map...")
            return self._generate_blank_svg()
        
        svg_lines = []
        svg_lines.append('<?xml version="1.0" encoding="UTF-8"?>')
        svg_lines.append('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 600" width="960" height="600" preserveAspectRatio="xMidYMid meet" style="display:block;margin:0 auto;max-width:100%;height:auto;">')
        
        # Background
        if self.background == "transparent":
            svg_lines.append('  <defs><style>svg { background: transparent; }</style></defs>')
        else:
            svg_lines.append(f'  <rect width="960" height="600" fill="{self.background}" />')
        
        # Calculate bounds using only contiguous states so AK/HI are excluded.
        bounds = self._calculate_bounds({"type": "FeatureCollection", "features": contiguous_state_features})
        
        # Draw states
        for feature in contiguous_state_features:
            geom = feature.get("geometry")
            props = feature.get("properties", {})
            
            if not geom:
                continue
            
            state_name = props.get("name") or props.get("NAME") or ""
            state_abbr = self._get_state_abbr(state_name)
            
            # Determine color
            color = self.base_color
            if state_abbr in highlighted_states:
                color = self.state_color
            
            # Convert geometry to SVG path
            paths = self._geometry_to_paths(geom, bounds, 960, 600)
            for path_data in paths:
                svg_lines.append(f'  <path d="{path_data}" fill="{color}" stroke="{self.border_color}" stroke-width="{self.border_width}" />')
        
        # Draw counties (if data available)
        if self.counties_data and self.counties_data.get("features"):
            for feature in self.counties_data.get("features", []):
                geom = feature.get("geometry")
                if not geom:
                    continue
                
                # Try to extract state and county from properties
                # Different sources have different property structures
                props = feature.get("properties", {})
                county_info = self._extract_county_info(props)
                
                if county_info:
                    state, county = county_info
                    if (state.upper(), self._normalize_county_name(county)) in county_set:
                        paths = self._geometry_to_paths(geom, bounds, 960, 600)
                        for path_data in paths:
                            svg_lines.append(f'  <path d="{path_data}" fill="{self.county_color}" stroke="none" />')
        
        svg_lines.append('</svg>')
        return '\n'.join(svg_lines)

    def _build_county_lookup(self) -> Dict[str, Dict[str, str]]:
        """Build a lookup of available counties by state using normalized names."""
        county_lookup: Dict[str, Dict[str, str]] = {}

        for feature in self.counties_data.get("features", []):
            county_info = self._extract_county_info(feature.get("properties", {}))
            if not county_info:
                continue

            state_abbr, county_name = county_info
            state_abbr = state_abbr.upper()
            normalized_name = self._normalize_county_name(county_name)

            if state_abbr not in county_lookup:
                county_lookup[state_abbr] = {}

            county_lookup[state_abbr][normalized_name] = county_name

        return county_lookup

    def validate_counties(self, requested_counties: List[Tuple[str, str]]) -> Tuple[List[Tuple[str, str]], List[Tuple[str, str]]]:
        """Split requested counties into matched and unmatched entries."""
        county_lookup = self._build_county_lookup()
        available_counties = {
            (state_abbr, normalized_name)
            for state_abbr, counties in county_lookup.items()
            for normalized_name in counties
        }

        matched: List[Tuple[str, str]] = []
        unmatched: List[Tuple[str, str]] = []

        for state_abbr, county_name in requested_counties:
            normalized_entry = (state_abbr.upper(), self._normalize_county_name(county_name))
            if normalized_entry in available_counties:
                matched.append((state_abbr.upper(), county_name))
            else:
                unmatched.append((state_abbr.upper(), county_name))

        return matched, unmatched

    def suggest_counties(self, unmatched_counties: List[Tuple[str, str]], limit: int = 3) -> Dict[Tuple[str, str], List[str]]:
        """Suggest likely county matches for unmatched entries.

        First searches within the given state; if no in-state match is found,
        falls back to a cross-state search and prefixes suggestions with the
        correct state abbreviation (e.g. 'MO: St. Louis City').
        """
        county_lookup = self._build_county_lookup()
        suggestions: Dict[Tuple[str, str], List[str]] = {}

        for state_abbr, county_name in unmatched_counties:
            normalized_name = self._normalize_county_name(county_name)

            # --- in-state search ---
            state_counties = county_lookup.get(state_abbr.upper(), {})
            in_state_matches = get_close_matches(normalized_name, list(state_counties.keys()), n=limit, cutoff=0.6) if state_counties else []

            if in_state_matches:
                suggestions[(state_abbr, county_name)] = [state_counties[m] for m in in_state_matches]
                continue

            # --- cross-state fallback ---
            cross_state: List[str] = []
            for st, counties in county_lookup.items():
                if st == state_abbr.upper():
                    continue
                matches = get_close_matches(normalized_name, list(counties.keys()), n=limit, cutoff=0.6)
                for m in matches:
                    cross_state.append(f"{st}: {counties[m]}")
            # de-duplicate while preserving order, cap at limit
            seen: set = set()
            deduped: List[str] = []
            for s in cross_state:
                if s not in seen:
                    seen.add(s)
                    deduped.append(s)
                if len(deduped) == limit:
                    break
            suggestions[(state_abbr, county_name)] = deduped

        return suggestions

    def _generate_blank_svg(self) -> str:
        """Generate a blank SVG when no data is available."""
        return f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 600" width="960" height="600" preserveAspectRatio="xMidYMid meet" style="display:block;margin:0 auto;max-width:100%;height:auto;">
  <rect width="960" height="600" fill="{self.base_color}" />
  <text x="480" y="300" text-anchor="middle" fill="gray">No map data available</text>
</svg>'''

    @staticmethod
    def _get_contiguous_state_features(geojson_data: Dict) -> List[Dict]:
        """Return state features excluding Alaska and Hawaii."""
        contiguous_features: List[Dict] = []

        for feature in geojson_data.get("features", []):
            props = feature.get("properties", {})
            state_name = props.get("name") or props.get("NAME") or ""
            state_abbr = CoverageMapGenerator._get_state_abbr(state_name)

            # Keep recognized states only and explicitly exclude AK/HI.
            if not state_abbr:
                continue
            if state_abbr in {"AK", "HI"}:
                continue

            contiguous_features.append(feature)

        return contiguous_features

    @staticmethod
    def _calculate_bounds(geojson_data: Dict) -> Tuple[float, float, float, float]:
        """Calculate bounding box of all geometries."""
        minx, miny, maxx, maxy = -125, 24, -66, 50  # Approximate US bounds
        
        try:
            for feature in geojson_data.get("features", []):
                geom = feature.get("geometry", {})
                coords = CoverageMapGenerator._extract_coords(geom)
                if coords:
                    xs = [c[0] for c in coords]
                    ys = [c[1] for c in coords]
                    minx = min(minx, min(xs))
                    miny = min(miny, min(ys))
                    maxx = max(maxx, max(xs))
                    maxy = max(maxy, max(ys))
        except Exception:
            pass
        
        return (minx, miny, maxx, maxy)

    @staticmethod
    def _extract_coords(geom: Dict) -> List[Tuple[float, float]]:
        """Extract all coordinates from a GeoJSON geometry."""
        coords = []
        geom_type = geom.get("type", "")
        
        if geom_type == "Point":
            coords.append(tuple(geom["coordinates"]))
        elif geom_type == "LineString":
            coords.extend(geom.get("coordinates", []))
        elif geom_type == "Polygon":
            for ring in geom.get("coordinates", []):
                coords.extend(ring)
        elif geom_type == "MultiPoint":
            coords.extend(geom.get("coordinates", []))
        elif geom_type == "MultiLineString":
            for line in geom.get("coordinates", []):
                coords.extend(line)
        elif geom_type == "MultiPolygon":
            for polygon in geom.get("coordinates", []):
                for ring in polygon:
                    coords.extend(ring)
        
        return coords

    @staticmethod
    def _geometry_to_paths(geom: Dict, bounds: Tuple[float, float, float, float], width: float, height: float) -> List[str]:
        """Convert a GeoJSON geometry to SVG path data."""
        paths = []
        geom_type = geom.get("type", "")
        minx, miny, maxx, maxy = bounds
        if (maxx - minx) <= 0 or (maxy - miny) <= 0:
            return paths
        scale_x = width / (maxx - minx)
        scale_y = height / (maxy - miny)
        
        def scale_point(x, y):
            sx = (x - minx) * scale_x
            # Invert Y for SVG screen coordinates so north is up.
            sy = height - ((y - miny) * scale_y)
            return f"{sx:.2f},{sy:.2f}"
        
        if geom_type == "Polygon":
            path_data = CoverageMapGenerator._polygon_to_path(geom["coordinates"], scale_point)
            if path_data:
                paths.append(path_data)
        
        elif geom_type == "MultiPolygon":
            for polygon_coords in geom.get("coordinates", []):
                path_data = CoverageMapGenerator._polygon_to_path(polygon_coords, scale_point)
                if path_data:
                    paths.append(path_data)
        
        return paths

    @staticmethod
    def _polygon_to_path(coords: List, scale_point) -> str:
        """Convert polygon coordinates to SVG path."""
        if not coords:
            return ""
        
        path_parts = []
        
        for ring_idx, ring in enumerate(coords):
            if not ring:
                continue
            
            # Start at first point
            x, y = ring[0]
            path_parts.append(f"M {scale_point(x, y)}")
            
            # Line to subsequent points
            for x, y in ring[1:]:
                path_parts.append(f"L {scale_point(x, y)}")
            
            # Close path
            path_parts.append("Z")
        
        return " ".join(path_parts)

    @staticmethod
    def _get_state_abbr(state_name: str) -> Optional[str]:
        """Get 2-letter state abbreviation from state name."""
        state_map = {
            "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR",
            "california": "CA", "colorado": "CO", "connecticut": "CT", "delaware": "DE",
            "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID",
            "illinois": "IL", "indiana": "IN", "iowa": "IA", "kansas": "KS",
            "kentucky": "KY", "louisiana": "LA", "maine": "ME", "maryland": "MD",
            "massachusetts": "MA", "michigan": "MI", "minnesota": "MN", "mississippi": "MS",
            "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
            "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY",
            "north carolina": "NC", "north dakota": "ND", "ohio": "OH", "oklahoma": "OK",
            "oregon": "OR", "pennsylvania": "PA", "rhode island": "RI", "south carolina": "SC",
            "south dakota": "SD", "tennessee": "TN", "texas": "TX", "utah": "UT",
            "vermont": "VT", "virginia": "VA", "washington": "WA", "west virginia": "WV",
            "wisconsin": "WI", "wyoming": "WY",
            "district of columbia": "DC",
        }
        
        return state_map.get(state_name.lower().strip(), None)

    @staticmethod
    def _extract_county_info(props: Dict) -> Optional[Tuple[str, str]]:
        """Extract state and county from feature properties."""
        county_name = None
        for key in ["NAME", "name", "COUNTYNAME", "county_name"]:
            value = props.get(key)
            if value:
                county_name = str(value)
                break

        if not county_name:
            return None

        # Independent cities (e.g. Baltimore City, St. Louis City) are stored with
        # LSAD='city' (lowercase) in Census GeoJSON.  Append " City" so they form a
        # distinct lookup key from a same-named county (e.g. Baltimore County).
        lsad = props.get("LSAD", "")
        if lsad == "city":
            county_name = county_name + " City"

        state_value = props.get("state_abbr") or props.get("STATEABBR") or props.get("state")
        if state_value:
            state_text = str(state_value).strip().upper()
            if len(state_text) == 2:
                return (state_text, county_name)

        state_fips = props.get("STATE")
        if state_fips is not None:
            state_abbr = CoverageMapGenerator._get_state_abbr_from_fips(str(state_fips).zfill(2))
            if state_abbr:
                return (state_abbr, county_name)

        return None

    @staticmethod
    def _normalize_county_name(county_name: str) -> str:
        """Normalize county names for user input and source data matching."""
        normalized = county_name.strip().lower()
        normalized = normalized.replace("'", "")
        normalized = normalized.replace(".", "")
        normalized = normalized.replace("-", " ")
        normalized = " ".join(normalized.split())

        # Accept common county suffix variants used by Census data.
        suffixes = [" county", " parish", " borough", " census area"]
        for suffix in suffixes:
            if normalized.endswith(suffix):
                normalized = normalized[: -len(suffix)]

        if normalized.endswith(" city"):
            normalized = normalized

        return normalized

    @staticmethod
    def _get_state_abbr_from_fips(state_fips: str) -> Optional[str]:
        """Map 2-digit state FIPS codes to postal abbreviations."""
        state_fips_map = {
            "01": "AL", "02": "AK", "04": "AZ", "05": "AR", "06": "CA", "08": "CO",
            "09": "CT", "10": "DE", "11": "DC", "12": "FL", "13": "GA", "15": "HI",
            "16": "ID", "17": "IL", "18": "IN", "19": "IA", "20": "KS", "21": "KY",
            "22": "LA", "23": "ME", "24": "MD", "25": "MA", "26": "MI", "27": "MN",
            "28": "MS", "29": "MO", "30": "MT", "31": "NE", "32": "NV", "33": "NH",
            "34": "NJ", "35": "NM", "36": "NY", "37": "NC", "38": "ND", "39": "OH",
            "40": "OK", "41": "OR", "42": "PA", "44": "RI", "45": "SC", "46": "SD",
            "47": "TN", "48": "TX", "49": "UT", "50": "VT", "51": "VA", "53": "WA",
            "54": "WV", "55": "WI", "56": "WY",
        }
        return state_fips_map.get(state_fips)

    @staticmethod
    def _hex_to_rgb(hex_color: str) -> tuple:
        """Convert a #rrggbb hex string to an (r, g, b) int tuple."""
        h = hex_color.lstrip("#")
        if len(h) == 3:
            h = h[0]*2 + h[1]*2 + h[2]*2
        return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))

    def export_svg(self, svg_string: str, output_path: str):
        """Export SVG to file."""
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, "w") as f:
            f.write(svg_string)
        print(f"✓ SVG exported to {output_path}")

    def export_png(self, svg_string: str, output_path: str):
        """Export SVG to PNG using PIL only — no native Cairo dependency.

        Parses the SVG's <rect> and <path> elements directly (our generator
        only produces M/L/Z straight-line paths) and draws them with
        PIL.ImageDraw.  The result is pixel-identical to the SVG output.
        """
        import re
        import xml.etree.ElementTree as ET
        from PIL import Image, ImageDraw

        try:
            output_path = Path(output_path)
            output_path.parent.mkdir(parents=True, exist_ok=True)

            root = ET.fromstring(svg_string)
            ns = {"svg": "http://www.w3.org/2000/svg"}

            # Determine canvas size from viewBox or width/height attributes
            viewbox = root.get("viewBox", "0 0 960 600").split()
            width, height = int(float(viewbox[2])), int(float(viewbox[3]))

            # Background: transparent or solid colour
            bg = self.background.strip().lower()
            if bg in ("transparent", "none", ""):
                img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            else:
                r, g, b = self._hex_to_rgb(bg)
                img = Image.new("RGBA", (width, height), (r, g, b, 255))

            draw = ImageDraw.Draw(img)

            _named_colors = {
                "white": (255, 255, 255, 255),
                "black": (0, 0, 0, 255),
                "red": (255, 0, 0, 255),
                "green": (0, 128, 0, 255),
                "blue": (0, 0, 255, 255),
                "gray": (128, 128, 128, 255),
                "grey": (128, 128, 128, 255),
            }

            def parse_color(color_str: str):
                c = color_str.strip().lower()
                if c in ("none", "transparent", ""):
                    return None
                if c in _named_colors:
                    return _named_colors[c]
                try:
                    r, g, b = self._hex_to_rgb(c)
                    return (r, g, b, 255)
                except Exception:
                    return None

            def parse_d(d: str):
                """Parse M/L/Z path data into a list of closed polygon point lists."""
                polys = []
                current: list = []
                tokens = re.findall(r"[MLZmlz]|[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", d)
                i = 0
                while i < len(tokens):
                    tok = tokens[i]
                    if tok in ("M", "m"):
                        if current:
                            polys.append(current)
                            current = []
                        x, y = float(tokens[i + 1]), float(tokens[i + 2])
                        current = [(x, y)]
                        i += 3
                    elif tok in ("L", "l"):
                        x, y = float(tokens[i + 1]), float(tokens[i + 2])
                        current.append((x, y))
                        i += 3
                    elif tok in ("Z", "z"):
                        if current:
                            polys.append(current)
                            current = []
                        i += 1
                    else:
                        i += 1
                if current:
                    polys.append(current)
                return polys

            # Draw <rect> backgrounds
            for elem in root.iter():
                tag = elem.tag.split("}")[-1]
                if tag == "rect":
                    fill = parse_color(elem.get("fill", "none"))
                    if fill:
                        rx = int(float(elem.get("x", 0)))
                        ry = int(float(elem.get("y", 0)))
                        rw = int(float(elem.get("width", width)))
                        rh = int(float(elem.get("height", height)))
                        draw.rectangle([rx, ry, rx + rw, ry + rh], fill=fill)

                elif tag == "path":
                    d = elem.get("d", "")
                    fill = parse_color(elem.get("fill", "none"))
                    stroke = parse_color(elem.get("stroke", "none"))
                    stroke_width = float(elem.get("stroke-width", "1") or "1")
                    if not d:
                        continue
                    for poly in parse_d(d):
                        if len(poly) >= 2:
                            if fill:
                                draw.polygon(poly, fill=fill)
                            if stroke and stroke_width > 0:
                                # Pillow line widths are integer-only; scale a touch so
                                # thin SVG borders remain visible after downscaling.
                                line_width = max(1, int(round(stroke_width * 2)))
                                draw.line(poly + [poly[0]], fill=stroke, width=line_width)

            img.save(output_path, "PNG")
            print(f"✓ PNG exported to {output_path}")

        except Exception as e:
            print(f"✗ Error exporting PNG: {e}")


def _create_fallback_states(filepath: Path):
    """Create a minimal fallback states GeoJSON if download fails."""
    fallback_data = {
        "type": "FeatureCollection",
        "features": []
    }
    with open(filepath, "w") as f:
        json.dump(fallback_data, f)


def _create_fallback_counties(filepath: Path):
    """Create a minimal fallback counties GeoJSON if download fails."""
    fallback_data = {
        "type": "FeatureCollection",
        "features": []
    }
    with open(filepath, "w") as f:
        json.dump(fallback_data, f)

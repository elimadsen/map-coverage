import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from difflib import get_close_matches
from html import escape
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests
from PIL import Image, ImageDraw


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
        interactive_hover_scale: float = 1.035,
        interactive_animation_ms: int = 240,
        interactive_blur_px: float = 2.5,
        interactive_label_min_area: float = 350.0,
        data_refresh_days: int = 30,
        force_data_refresh: bool = False,
    ):
        self.base_color = base_color
        self.state_color = state_color
        self.county_color = county_color
        self.background = background
        self.border_color = border_color
        self.border_width = border_width
        self.interactive_hover_scale = interactive_hover_scale
        self.interactive_animation_ms = interactive_animation_ms
        self.interactive_blur_px = interactive_blur_px
        self.interactive_label_min_area = interactive_label_min_area
        self.data_refresh_days = max(0, data_refresh_days)
        self.force_data_refresh = force_data_refresh

        self.states_data = None
        self.counties_data = None
        self.data_dir = Path(__file__).parent / "data"
        self.data_dir.mkdir(exist_ok=True)

        self._load_geo_data()

    def _load_geo_data(self):
        states_file = self.data_dir / "us_states.geojson"
        counties_file = self.data_dir / "us_counties.geojson"

        if self._should_refresh_data(states_file):
            print("Downloading US states data...")
            self._download_states(states_file)
        try:
            with open(states_file, "r", encoding="utf-8") as f:
                self.states_data = json.load(f)
        except Exception as exc:
            print(f"Error loading states: {exc}")
            self.states_data = {"type": "FeatureCollection", "features": []}

        if self._should_refresh_data(counties_file):
            print("Downloading US counties data...")
            self._download_counties(counties_file)
        try:
            with open(counties_file, "r", encoding="utf-8") as f:
                self.counties_data = json.load(f)
        except Exception as exc:
            print(f"Error loading counties: {exc}")
            self.counties_data = {"type": "FeatureCollection", "features": []}

    def _should_refresh_data(self, filepath: Path) -> bool:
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
                features = data.get("features", [])
                us_features = [feature for feature in features if "United States" in str(feature.get("properties", {}))]
                if not us_features:
                    us_features = features
                with open(filepath, "w", encoding="utf-8") as f:
                    json.dump({"type": "FeatureCollection", "features": us_features[:51]}, f)
                print(f"States data saved to {filepath}")
                return
            except Exception as exc:
                print(f"Failed with {url}: {exc}")
        print("All sources failed. Creating minimal data...")
        _create_fallback_states(filepath)

    @staticmethod
    def _download_counties(filepath: Path):
        urls = [
            "https://raw.githubusercontent.com/plotly/datasets/master/geojson-counties-fips.json",
            "https://raw.githubusercontent.com/datasets/geo-counties/master/data/counties.geojson",
        ]
        for url in urls:
            try:
                print(f"Trying {url}...")
                response = requests.get(url, timeout=10)
                response.raise_for_status()
                with open(filepath, "w", encoding="utf-8") as f:
                    json.dump(response.json(), f)
                print(f"Counties data saved to {filepath}")
                return
            except Exception as exc:
                print(f"Failed with {url}: {exc}")
        print("All sources failed. Creating minimal data...")
        _create_fallback_counties(filepath)

    def generate_svg(self, highlighted_counties: List[Tuple[str, str]]) -> str:
        highlighted_states = set()
        county_set = set()
        for state, county in highlighted_counties:
            state_upper = state.upper()
            highlighted_states.add(state_upper)
            county_set.add((state_upper, self._normalize_county_name(county)))

        if not self.states_data or not self.states_data.get("features"):
            print("Warning: No states data available. Generating blank map...")
            return self._generate_blank_svg()

        contiguous_state_features = self._get_contiguous_state_features(self.states_data)
        if not contiguous_state_features:
            print("Warning: No contiguous state features available. Generating blank map...")
            return self._generate_blank_svg()

        bounds = self._calculate_bounds({"type": "FeatureCollection", "features": contiguous_state_features})
        svg_lines = []
        svg_lines.append('<?xml version="1.0" encoding="UTF-8"?>')
        svg_lines.append('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 600" width="960" height="600" preserveAspectRatio="xMidYMid meet" style="display:block;margin:0 auto;max-width:100%;height:auto;">')
        if self.background == "transparent":
            svg_lines.append('  <defs><style>svg { background: transparent; }</style></defs>')
        else:
            svg_lines.append(f'  <rect width="960" height="600" fill="{self.background}" />')

        for feature in contiguous_state_features:
            geom = feature.get("geometry")
            props = feature.get("properties", {})
            if not geom:
                continue
            state_name = props.get("name") or props.get("NAME") or ""
            state_abbr = self._get_state_abbr(state_name)
            color = self.state_color if state_abbr in highlighted_states else self.base_color
            for path_data in self._geometry_to_paths(geom, bounds, 960, 600):
                svg_lines.append(f'  <path d="{path_data}" fill="{color}" stroke="{self.border_color}" stroke-width="{self.border_width}" />')

        if self.counties_data and self.counties_data.get("features"):
            for feature in self.counties_data.get("features", []):
                geom = feature.get("geometry")
                if not geom:
                    continue
                county_info = self._extract_county_info(feature.get("properties", {}))
                if not county_info:
                    continue
                state, county = county_info
                if (state.upper(), self._normalize_county_name(county)) in county_set:
                    for path_data in self._geometry_to_paths(geom, bounds, 960, 600):
                        svg_lines.append(f'  <path d="{path_data}" fill="{self.county_color}" stroke="none" />')

        svg_lines.append("</svg>")
        return "\n".join(svg_lines)

    def _build_county_lookup(self) -> Dict[str, Dict[str, str]]:
        county_lookup: Dict[str, Dict[str, str]] = {}
        for feature in self.counties_data.get("features", []):
            county_info = self._extract_county_info(feature.get("properties", {}))
            if not county_info:
                continue
            state_abbr, county_name = county_info
            state_abbr = state_abbr.upper()
            county_lookup.setdefault(state_abbr, {})[self._normalize_county_name(county_name)] = county_name
        return county_lookup

    def validate_counties(self, requested_counties: List[Tuple[str, str]]) -> Tuple[List[Tuple[str, str]], List[Tuple[str, str]]]:
        county_lookup = self._build_county_lookup()
        available_counties = {(state_abbr, normalized_name) for state_abbr, counties in county_lookup.items() for normalized_name in counties}
        matched = []
        unmatched = []
        for state_abbr, county_name in requested_counties:
            normalized_entry = (state_abbr.upper(), self._normalize_county_name(county_name))
            if normalized_entry in available_counties:
                matched.append((state_abbr.upper(), county_name))
            else:
                unmatched.append((state_abbr.upper(), county_name))
        return matched, unmatched

    def suggest_counties(self, unmatched_counties: List[Tuple[str, str]], limit: int = 3) -> Dict[Tuple[str, str], List[str]]:
        county_lookup = self._build_county_lookup()
        suggestions: Dict[Tuple[str, str], List[str]] = {}
        for state_abbr, county_name in unmatched_counties:
            normalized_name = self._normalize_county_name(county_name)
            state_counties = county_lookup.get(state_abbr.upper(), {})
            in_state_matches = get_close_matches(normalized_name, list(state_counties.keys()), n=limit, cutoff=0.6) if state_counties else []
            if in_state_matches:
                suggestions[(state_abbr, county_name)] = [state_counties[m] for m in in_state_matches]
                continue
            cross_state = []
            for st, counties in county_lookup.items():
                if st == state_abbr.upper():
                    continue
                for match in get_close_matches(normalized_name, list(counties.keys()), n=limit, cutoff=0.6):
                    cross_state.append(f"{st}: {counties[match]}")
            deduped = []
            seen = set()
            for suggestion in cross_state:
                if suggestion in seen:
                    continue
                seen.add(suggestion)
                deduped.append(suggestion)
                if len(deduped) == limit:
                    break
            suggestions[(state_abbr, county_name)] = deduped
        return suggestions

    def _generate_blank_svg(self) -> str:
        return f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 600" width="960" height="600" preserveAspectRatio="xMidYMid meet" style="display:block;margin:0 auto;max-width:100%;height:auto;">
  <rect width="960" height="600" fill="{self.base_color}" />
  <text x="480" y="300" text-anchor="middle" fill="gray">No map data available</text>
</svg>'''

    @staticmethod
    def _get_contiguous_state_features(geojson_data: Dict) -> List[Dict]:
        contiguous_features = []
        for feature in geojson_data.get("features", []):
            props = feature.get("properties", {})
            state_name = props.get("name") or props.get("NAME") or ""
            state_abbr = CoverageMapGenerator._get_state_abbr(state_name)
            if not state_abbr or state_abbr in {"AK", "HI"}:
                continue
            contiguous_features.append(feature)
        return contiguous_features

    @staticmethod
    def _calculate_bounds(geojson_data: Dict) -> Tuple[float, float, float, float]:
        minx, miny, maxx, maxy = -125, 24, -66, 50
        try:
            for feature in geojson_data.get("features", []):
                coords = CoverageMapGenerator._extract_coords(feature.get("geometry", {}))
                if not coords:
                    continue
                xs = [coord[0] for coord in coords]
                ys = [coord[1] for coord in coords]
                minx = min(minx, min(xs))
                miny = min(miny, min(ys))
                maxx = max(maxx, max(xs))
                maxy = max(maxy, max(ys))
        except Exception:
            pass
        return (minx, miny, maxx, maxy)

    @staticmethod
    def _extract_coords(geom: Dict) -> List[Tuple[float, float]]:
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
        paths = []
        geom_type = geom.get("type", "")
        minx, miny, maxx, maxy = bounds
        if (maxx - minx) <= 0 or (maxy - miny) <= 0:
            return paths
        scale_x = width / (maxx - minx)
        scale_y = height / (maxy - miny)

        def scale_point(x, y):
            return f"{(x - minx) * scale_x:.2f},{height - ((y - miny) * scale_y):.2f}"

        if geom_type == "Polygon":
            path_data = CoverageMapGenerator._polygon_to_path(geom.get("coordinates", []), scale_point)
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
        if not coords:
            return ""
        path_parts = []
        for ring in coords:
            if not ring:
                continue
            x0, y0 = ring[0]
            path_parts.append(f"M {scale_point(x0, y0)}")
            for x, y in ring[1:]:
                path_parts.append(f"L {scale_point(x, y)}")
            path_parts.append("Z")
        return " ".join(path_parts)

    @staticmethod
    def _get_state_abbr(state_name: str) -> Optional[str]:
        state_map = {
            "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA", "colorado": "CO",
            "connecticut": "CT", "delaware": "DE", "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID",
            "illinois": "IL", "indiana": "IN", "iowa": "IA", "kansas": "KS", "kentucky": "KY", "louisiana": "LA",
            "maine": "ME", "maryland": "MD", "massachusetts": "MA", "michigan": "MI", "minnesota": "MN", "mississippi": "MS",
            "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV", "new hampshire": "NH", "new jersey": "NJ",
            "new mexico": "NM", "new york": "NY", "north carolina": "NC", "north dakota": "ND", "ohio": "OH", "oklahoma": "OK",
            "oregon": "OR", "pennsylvania": "PA", "rhode island": "RI", "south carolina": "SC", "south dakota": "SD", "tennessee": "TN",
            "texas": "TX", "utah": "UT", "vermont": "VT", "virginia": "VA", "washington": "WA", "west virginia": "WV",
            "wisconsin": "WI", "wyoming": "WY", "district of columbia": "DC",
        }
        return state_map.get(state_name.lower().strip())

    @staticmethod
    def _extract_county_info(props: Dict) -> Optional[Tuple[str, str]]:
        county_name = None
        for key in ["NAME", "name", "COUNTYNAME", "county_name"]:
            value = props.get(key)
            if value:
                county_name = str(value)
                break
        if not county_name:
            return None
        if props.get("LSAD", "") == "city":
            county_name += " City"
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
        normalized = county_name.strip().lower().replace("'", "").replace(".", "").replace("-", " ")
        normalized = " ".join(normalized.split())
        for suffix in [" county", " parish", " borough", " census area"]:
            if normalized.endswith(suffix):
                normalized = normalized[: -len(suffix)]
        return normalized

    @staticmethod
    def _get_state_abbr_from_fips(state_fips: str) -> Optional[str]:
        state_fips_map = {
            "01": "AL", "02": "AK", "04": "AZ", "05": "AR", "06": "CA", "08": "CO", "09": "CT", "10": "DE",
            "11": "DC", "12": "FL", "13": "GA", "15": "HI", "16": "ID", "17": "IL", "18": "IN", "19": "IA",
            "20": "KS", "21": "KY", "22": "LA", "23": "ME", "24": "MD", "25": "MA", "26": "MI", "27": "MN",
            "28": "MS", "29": "MO", "30": "MT", "31": "NE", "32": "NV", "33": "NH", "34": "NJ", "35": "NM",
            "36": "NY", "37": "NC", "38": "ND", "39": "OH", "40": "OK", "41": "OR", "42": "PA", "44": "RI",
            "45": "SC", "46": "SD", "47": "TN", "48": "TX", "49": "UT", "50": "VT", "51": "VA", "53": "WA",
            "54": "WV", "55": "WI", "56": "WY",
        }
        return state_fips_map.get(state_fips)

    @staticmethod
    def _hex_to_rgb(hex_color: str) -> tuple:
        h = hex_color.lstrip("#")
        if len(h) == 3:
            h = h[0] * 2 + h[1] * 2 + h[2] * 2
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))

    @staticmethod
    def _hex_to_rgba(hex_color: str, alpha: float) -> str:
        red, green, blue = CoverageMapGenerator._hex_to_rgb(hex_color)
        return f"rgba({red}, {green}, {blue}, {alpha})"

    def export_svg(self, svg_string: str, output_path: str):
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(svg_string)
        print(f"✓ SVG exported to {output_path}")

    def export_interactive_html(self, highlighted_counties: List[Tuple[str, str]], output_path: str):
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        highlighted_states = set()
        county_set = set()
        for state, county in highlighted_counties:
            state_upper = state.upper()
            highlighted_states.add(state_upper)
            county_set.add((state_upper, self._normalize_county_name(county)))

        contiguous_state_features = self._get_contiguous_state_features(self.states_data or {})
        if not contiguous_state_features:
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(self._build_blank_interactive_html())
            print(f"✓ Interactive HTML exported to {output_path}")
            return

        bounds = self._calculate_bounds({"type": "FeatureCollection", "features": contiguous_state_features})
        state_defs = []
        state_details: Dict[str, Dict] = {}
        valid_states = set()

        for feature in contiguous_state_features:
            geom = feature.get("geometry")
            props = feature.get("properties", {})
            if not geom:
                continue
            state_name = props.get("name") or props.get("NAME") or ""
            state_abbr = self._get_state_abbr(state_name)
            if not state_abbr:
                continue
            polygons = self._geometry_to_projected_polygons(geom, bounds, 960, 600)
            if not polygons:
                continue
            valid_states.add(state_abbr)
            state_defs.append({"abbr": state_abbr, "name": state_name, "path": self._projected_polygons_to_path(polygons), "highlighted": state_abbr in highlighted_states})
            state_details[state_abbr] = {"name": state_name, "covered": [], "uncovered": [], "total": 0}

        county_defs_by_state = {abbr: [] for abbr in valid_states}
        if self.counties_data and self.counties_data.get("features"):
            for feature in self.counties_data.get("features", []):
                geom = feature.get("geometry")
                if not geom:
                    continue
                county_info = self._extract_county_info(feature.get("properties", {}))
                if not county_info:
                    continue
                state_abbr, county_name = county_info
                state_abbr = state_abbr.upper()
                if state_abbr not in valid_states:
                    continue
                polygons = self._geometry_to_projected_polygons(geom, bounds, 960, 600)
                if not polygons:
                    continue
                bbox = self._polygons_bbox(polygons)
                covered = (state_abbr, self._normalize_county_name(county_name)) in county_set
                county_defs_by_state[state_abbr].append({"name": county_name, "covered": covered, "path": self._projected_polygons_to_path(polygons), "bbox": bbox})
                state_details[state_abbr]["total"] += 1
                if covered:
                    state_details[state_abbr]["covered"].append(county_name)
                else:
                    state_details[state_abbr]["uncovered"].append(county_name)

        for detail in state_details.values():
            detail["covered"].sort()
            detail["uncovered"].sort()
            covered_total = len(detail["covered"])
            total = detail["total"]
            detail["covered_count"] = covered_total
            detail["uncovered_count"] = max(0, total - covered_total)

        map_markup = self._build_interactive_svg_markup(state_defs, county_defs_by_state)
        html_content = self._build_interactive_html_document(map_markup, state_details)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(html_content)
        print(f"✓ Interactive HTML exported to {output_path}")

    def _build_blank_interactive_html(self) -> str:
        return """<!DOCTYPE html>
<html lang=\"en\"><head><meta charset=\"UTF-8\" /><meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\" /><title>Interactive Coverage Map</title></head>
<body style=\"margin:0;font-family:Arial,Helvetica,sans-serif;background:#f7f7f7;color:#222;display:grid;place-items:center;min-height:100vh;text-align:center;padding:32px;\"><div><h1>Interactive Coverage Map</h1><p>No map data is currently available.</p></div></body></html>"""

    def _build_interactive_svg_markup(self, state_defs: List[Dict], county_defs_by_state: Dict[str, List[Dict]]) -> str:
        svg_lines = []
        svg_lines.append('<svg class="coverage-map" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 600" width="960" height="600" preserveAspectRatio="xMidYMid meet">')
        if self.background == "transparent":
            svg_lines.append('  <defs><style>.coverage-map { background: transparent; }</style></defs>')
        else:
            svg_lines.append(f'  <rect width="960" height="600" fill="{self.background}" />')
        for state_def in state_defs:
            state_abbr = state_def["abbr"]
            state_name = escape(state_def["name"])
            state_fill = self.state_color if state_def["highlighted"] else self.base_color
            svg_lines.append(f'  <g class="state-shell" data-state="{state_abbr}" data-name="{state_name}">')
            svg_lines.append(f'    <g class="state-group" tabindex="0" role="button" aria-label="{state_name}">')
            svg_lines.append(f'      <title>{state_name}</title>')
            svg_lines.append(f'      <path d="{state_def["path"]}" fill="{state_fill}" stroke="{self.border_color}" stroke-width="{self.border_width}" />')
            svg_lines.append('    </g>')
            svg_lines.append(f'    <g class="county-state-group" data-state="{state_abbr}">')
            for county in county_defs_by_state.get(state_abbr, []):
                county_name = escape(county["name"])
                county_class = "county-path is-covered" if county["covered"] else "county-path is-uncovered"
                svg_lines.append(f'      <path class="{county_class}" data-county="{county_name}" d="{county["path"]}"><title>{county_name}</title></path>')
            svg_lines.append('    </g>')
            svg_lines.append('  </g>')
        svg_lines.append('</svg>')
        return "\n".join(svg_lines)

    def _build_interactive_html_document(self, map_markup: str, state_details: Dict[str, Dict]) -> str:
        details_json = json.dumps(state_details)
        county_color_rgba = self._hex_to_rgba(self.county_color, 0.14)
        return f"""<!DOCTYPE html>
<html lang=\"en\">
<head>
<meta charset=\"UTF-8\" />
<meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\" />
<title>Interactive Coverage Map</title>
<style>
:root {{ --county-color:{self.county_color}; --border-color:{self.border_color}; --county-muted:{county_color_rgba}; --hover-scale:{self.interactive_hover_scale}; --anim-ms:{self.interactive_animation_ms}ms; --blur-px:{self.interactive_blur_px}px; --panel-bg:rgba(255,255,255,0.92); --text-color:#1e1e1e; --muted-text:#5f6b66; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; font-family:Arial,Helvetica,sans-serif; color:var(--text-color); background:transparent; }}
.interactive-map-layout {{ display:grid; grid-template-columns:minmax(0,1.8fr) minmax(260px,0.9fr); gap:18px; align-items:start; max-width:1280px; margin:0 auto; }}
.map-stage {{ position:relative; }} .map-frame {{ position:relative; overflow:hidden; border-radius:18px; }} .coverage-map {{ display:block; width:100%; height:auto; margin:0 auto; }}
.state-shell, .state-group, .county-state-group {{ transition:transform var(--anim-ms) ease, opacity var(--anim-ms) ease, filter var(--anim-ms) ease; }}
.state-group {{ cursor:pointer; transform-box:fill-box; transform-origin:center; outline:none; }} .state-group.is-hovered {{ transform:scale(var(--hover-scale)); }}
.interactive-map-layout.is-focused .state-shell:not(.is-selected) {{ opacity:0.22; filter:blur(var(--blur-px)); }} .interactive-map-layout.is-focused .state-shell.is-selected {{ opacity:1; filter:none; }}
.county-state-group {{ pointer-events:none; }} .county-path {{ opacity:0; stroke:var(--border-color); stroke-opacity:0.28; stroke-width:0.45; transition:opacity var(--anim-ms) ease, fill var(--anim-ms) ease; }} .county-path.is-covered {{ opacity:1; fill:var(--county-color); }} .interactive-map-layout.is-focused .state-shell.is-selected .county-state-group {{ pointer-events:auto; }} .interactive-map-layout.is-focused .state-shell.is-selected .county-path.is-uncovered {{ opacity:1; fill:var(--county-muted); }}
.state-group:focus-visible path {{ stroke-width:{max(self.border_width, 1.2)}; }}
.map-tooltip {{ position:absolute; z-index:4; pointer-events:none; opacity:0; transform:translate(-50%,-120%); background:rgba(17,24,20,0.92); color:white; padding:6px 10px; border-radius:999px; font-size:12px; white-space:nowrap; transition:opacity 120ms ease; }}
.details-panel {{ background:var(--panel-bg); border:1px solid rgba(24,44,24,0.08); border-radius:18px; padding:18px 18px 16px; min-height:240px; }} .details-kicker {{ margin:0 0 6px; text-transform:uppercase; letter-spacing:0.08em; font-size:11px; color:var(--muted-text); }} .details-title {{ margin:0; font-size:28px; line-height:1.1; }} .details-summary {{ margin:12px 0 0; display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:10px; }} .stat-card {{ border-radius:14px; background:rgba(115,191,22,0.10); padding:10px 12px; }} .stat-card strong {{ display:block; font-size:22px; line-height:1; margin-bottom:4px; }} .stat-card span {{ display:block; font-size:11px; color:var(--muted-text); text-transform:uppercase; letter-spacing:0.06em; }} .details-list-title {{ margin:18px 0 10px; font-size:13px; text-transform:uppercase; letter-spacing:0.06em; color:var(--muted-text); }} .covered-list {{ margin:0; padding:0; list-style:none; columns:2; column-gap:16px; }} .covered-list li {{ break-inside:avoid; margin:0 0 8px; padding-left:12px; position:relative; font-size:14px; }} .covered-list li::before {{ content:''; position:absolute; left:0; top:0.52em; width:6px; height:6px; border-radius:999px; background:var(--county-color); transform:translateY(-50%); }} .details-empty {{ margin-top:14px; color:var(--muted-text); font-size:14px; line-height:1.5; }}
@media (max-width:900px) {{ .interactive-map-layout {{ grid-template-columns:1fr; }} .covered-list {{ columns:1; }} }}
</style>
</head>
<body>
<div class=\"interactive-map-layout\" id=\"interactiveMap\"><div class=\"map-stage\"><div class=\"map-frame\">{map_markup}<div class=\"map-tooltip\" id=\"mapTooltip\"></div></div></div><aside class=\"details-panel\" id=\"detailsPanel\"><h1 class=\"details-title\">Coverage Explorer</h1><p class=\"details-empty\">Click on a state to focus it and review county coverage details.</p></aside></div>
<script>
const stateDetails = {details_json};
const layout = document.getElementById('interactiveMap');
const svg = layout.querySelector('svg');
const tooltip = document.getElementById('mapTooltip');
const panel = document.getElementById('detailsPanel');
const stateShells = Array.from(layout.querySelectorAll('.state-shell'));
let selectedState = null;
function renderPanel(stateAbbr) {{ if (!stateAbbr || !stateDetails[stateAbbr]) {{ panel.innerHTML = '<h1 class="details-title">Coverage Explorer</h1><p class="details-empty">Click on a state to focus it and review county coverage details.</p>'; return; }} const detail = stateDetails[stateAbbr]; const listMarkup = detail.covered.length ? `<ul class="covered-list">${{detail.covered.map((name) => `<li>${{name}}</li>`).join('')}}</ul>` : '<p class="details-empty">No counties are currently marked as covered in this state.</p>'; panel.innerHTML = `<p class="details-kicker">Coverage Explorer</p><h1 class="details-title">${{detail.name}}</h1><div class="details-summary"><div class="stat-card"><strong>${{detail.covered_count}}</strong><span>Covered</span></div><div class="stat-card"><strong>${{detail.uncovered_count}}</strong><span>Uncovered</span></div></div><p class="details-list-title">Covered counties</p>${{listMarkup}}`; }}
function hideTooltip() {{ tooltip.style.opacity = '0'; }}
function showTooltip(text, event) {{ const rect = layout.querySelector('.map-frame').getBoundingClientRect(); tooltip.textContent = text; tooltip.style.left = `${{event.clientX - rect.left}}px`; tooltip.style.top = `${{event.clientY - rect.top}}px`; tooltip.style.opacity = '1'; }}
function clearFocus() {{ selectedState = null; layout.classList.remove('is-focused'); stateShells.forEach((shell) => {{ shell.classList.remove('is-selected'); shell.removeAttribute('transform'); }}); renderPanel(null); }}
function focusState(shell) {{ const stateAbbr = shell.dataset.state; const stateGroup = shell.querySelector('.state-group'); const bbox = stateGroup.getBBox(); const padding = 36; const scaleX = (960 - padding * 2) / Math.max(bbox.width, 1); const scaleY = (600 - padding * 2) / Math.max(bbox.height, 1); const scale = Math.max(1, Math.min(scaleX, scaleY)); const centerX = bbox.x + bbox.width / 2; const centerY = bbox.y + bbox.height / 2; selectedState = stateAbbr; layout.classList.add('is-focused'); stateShells.forEach((item) => {{ const isSelected = item === shell; item.classList.toggle('is-selected', isSelected); if (isSelected) {{ item.setAttribute('transform', `translate(480 300) scale(${{scale}}) translate(${{-centerX}} ${{-centerY}})`); item.parentNode.appendChild(item); }} else {{ item.removeAttribute('transform'); }} }}); renderPanel(stateAbbr); }}
stateShells.forEach((shell) => {{ const stateGroup = shell.querySelector('.state-group'); const stateName = shell.dataset.name; stateGroup.addEventListener('mouseenter', (event) => {{ stateGroup.classList.add('is-hovered'); showTooltip(stateName, event); }}); stateGroup.addEventListener('mousemove', (event) => showTooltip(stateName, event)); stateGroup.addEventListener('mouseleave', () => {{ stateGroup.classList.remove('is-hovered'); hideTooltip(); }}); stateGroup.addEventListener('click', (event) => {{ event.stopPropagation(); if (selectedState === shell.dataset.state) clearFocus(); else focusState(shell); }}); stateGroup.addEventListener('keydown', (event) => {{ if (event.key === 'Enter' || event.key === ' ') {{ event.preventDefault(); if (selectedState === shell.dataset.state) clearFocus(); else focusState(shell); }} }}); }});
Array.from(layout.querySelectorAll('.county-path')).forEach((countyPath) => {{ countyPath.addEventListener('mouseenter', (event) => showTooltip(countyPath.dataset.county, event)); countyPath.addEventListener('mousemove', (event) => showTooltip(countyPath.dataset.county, event)); countyPath.addEventListener('mouseleave', hideTooltip); }});
svg.addEventListener('click', (event) => {{ if (!event.target.closest('.state-group')) clearFocus(); }});
</script>
</body>
</html>"""

    @staticmethod
    def _geometry_to_projected_polygons(geom: Dict, bounds: Tuple[float, float, float, float], width: float, height: float) -> List[List[List[Tuple[float, float]]]]:
        polygons = []
        geom_type = geom.get("type", "")
        minx, miny, maxx, maxy = bounds
        if (maxx - minx) <= 0 or (maxy - miny) <= 0:
            return polygons
        scale_x = width / (maxx - minx)
        scale_y = height / (maxy - miny)

        def project_point(x, y):
            return ((x - minx) * scale_x, height - ((y - miny) * scale_y))

        if geom_type == "Polygon":
            polygon = CoverageMapGenerator._project_polygon_rings(geom.get("coordinates", []), project_point)
            if polygon:
                polygons.append(polygon)
        elif geom_type == "MultiPolygon":
            for polygon_coords in geom.get("coordinates", []):
                polygon = CoverageMapGenerator._project_polygon_rings(polygon_coords, project_point)
                if polygon:
                    polygons.append(polygon)
        return polygons

    @staticmethod
    def _project_polygon_rings(coords: List, project_point) -> List[List[Tuple[float, float]]]:
        projected_rings = []
        for ring in coords:
            if not ring:
                continue
            projected_ring = [project_point(x, y) for x, y in ring]
            if projected_ring:
                projected_rings.append(projected_ring)
        return projected_rings

    @staticmethod
    def _projected_polygons_to_path(polygons: List[List[List[Tuple[float, float]]]]) -> str:
        path_parts = []
        for polygon in polygons:
            for ring in polygon:
                if not ring:
                    continue
                x0, y0 = ring[0]
                path_parts.append(f"M {x0:.2f},{y0:.2f}")
                for x, y in ring[1:]:
                    path_parts.append(f"L {x:.2f},{y:.2f}")
                path_parts.append("Z")
        return " ".join(path_parts)

    @staticmethod
    def _polygons_bbox(polygons: List[List[List[Tuple[float, float]]]]) -> Tuple[float, float, float, float]:
        xs = []
        ys = []
        for polygon in polygons:
            for ring in polygon:
                for x, y in ring:
                    xs.append(x)
                    ys.append(y)
        if not xs or not ys:
            return (0.0, 0.0, 0.0, 0.0)
        return (min(xs), min(ys), max(xs), max(ys))

    def _select_interactive_labels(self, county_defs: List[Dict]) -> Dict[str, Dict[str, float]]:
        placed_boxes = []
        labels: Dict[str, Dict[str, float]] = {}
        sortable = sorted(county_defs, key=lambda item: ((item["bbox"][2] - item["bbox"][0]) * (item["bbox"][3] - item["bbox"][1])), reverse=True)
        for county in sortable:
            if not county.get("covered"):
                continue
            minx, miny, maxx, maxy = county["bbox"]
            area = max(0.0, (maxx - minx) * (maxy - miny))
            if area < self.interactive_label_min_area:
                continue
            center_x = (minx + maxx) / 2
            center_y = (miny + maxy) / 2
            text = county["name"]
            half_width = min(72.0, max(16.0, len(text) * 2.9))
            half_height = 7.0
            label_box = (center_x - half_width, center_y - half_height, center_x + half_width, center_y + half_height)
            if any(self._boxes_intersect(label_box, existing) for existing in placed_boxes):
                continue
            placed_boxes.append(label_box)
            labels[county["name"]] = {"x": center_x, "y": center_y, "text": text}
        return labels

    @staticmethod
    def _boxes_intersect(box_a: Tuple[float, float, float, float], box_b: Tuple[float, float, float, float]) -> bool:
        return not (box_a[2] < box_b[0] or box_a[0] > box_b[2] or box_a[3] < box_b[1] or box_a[1] > box_b[3])

    def export_png(self, svg_string: str, output_path: str):
        try:
            output_path = Path(output_path)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            root = ET.fromstring(svg_string)
            viewbox = root.get("viewBox", "0 0 960 600").split()
            width, height = int(float(viewbox[2])), int(float(viewbox[3]))
            bg = self.background.strip().lower()
            if bg in ("transparent", "none", ""):
                img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            else:
                red, green, blue = self._hex_to_rgb(bg)
                img = Image.new("RGBA", (width, height), (red, green, blue, 255))
            draw = ImageDraw.Draw(img)
            named_colors = {"white": (255, 255, 255, 255), "black": (0, 0, 0, 255), "red": (255, 0, 0, 255), "green": (0, 128, 0, 255), "blue": (0, 0, 255, 255), "gray": (128, 128, 128, 255), "grey": (128, 128, 128, 255)}

            def parse_color(color_str: str):
                color = color_str.strip().lower()
                if color in ("none", "transparent", ""):
                    return None
                if color in named_colors:
                    return named_colors[color]
                try:
                    red, green, blue = self._hex_to_rgb(color)
                    return (red, green, blue, 255)
                except Exception:
                    return None

            def parse_d(path_data: str):
                polygons = []
                current = []
                tokens = re.findall(r"[MLZmlz]|[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", path_data)
                index = 0
                while index < len(tokens):
                    token = tokens[index]
                    if token in ("M", "m"):
                        if current:
                            polygons.append(current)
                            current = []
                        x, y = float(tokens[index + 1]), float(tokens[index + 2])
                        current = [(x, y)]
                        index += 3
                    elif token in ("L", "l"):
                        x, y = float(tokens[index + 1]), float(tokens[index + 2])
                        current.append((x, y))
                        index += 3
                    elif token in ("Z", "z"):
                        if current:
                            polygons.append(current)
                            current = []
                        index += 1
                    else:
                        index += 1
                if current:
                    polygons.append(current)
                return polygons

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
                    path_data = elem.get("d", "")
                    fill = parse_color(elem.get("fill", "none"))
                    stroke = parse_color(elem.get("stroke", "none"))
                    stroke_width = float(elem.get("stroke-width", "1") or "1")
                    if not path_data:
                        continue
                    for polygon in parse_d(path_data):
                        if len(polygon) < 2:
                            continue
                        if fill:
                            draw.polygon(polygon, fill=fill)
                        if stroke and stroke_width > 0:
                            line_width = max(1, int(round(stroke_width * 2)))
                            draw.line(polygon + [polygon[0]], fill=stroke, width=line_width)
            img.save(output_path, "PNG")
            print(f"✓ PNG exported to {output_path}")
        except Exception as exc:
            print(f"✗ Error exporting PNG: {exc}")


def _create_fallback_states(filepath: Path):
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": []}, f)


def _create_fallback_counties(filepath: Path):
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": []}, f)

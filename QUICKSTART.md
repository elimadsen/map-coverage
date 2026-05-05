# Quick Start Guide

## Installation

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Run the generator:**
   ```bash
   python main.py
   ```

## Usage

Follow the interactive prompts:

1. **Enter counties to highlight:**
   - Format: `ST: county_1, county_2; ST: county_1, county_2`
   - Paste multiple lines from a spreadsheet
   - Example:
     `TX: Dallas, Denton, Johnson, Parker, Tarrant`
     `MD: Calvert, Charles, Prince George's, St. Mary's; VA: Arlington, King George`
   - Press Enter on a blank line to finish
   - Press Enter immediately to skip and generate base map only

2. **Choose output filename:**
   - Default: `coverage_map`
   - Your map will be saved as `coverage_map.svg`

3. **Optional PNG export:**
   - Choose whether to also save as PNG
   - (Requires cairosvg for best results)

## Output

Files are saved to the `output/` directory:
- `coverage_map.svg` — Scalable vector map (recommended for editing/resizing)
- `coverage_map.png` — Raster image (optional)

## Customizing Colors

Edit `.env` to change colors:

```env
BASE_COLOR=#f3f3f3           # Light gray for base states
STATE_HIGHLIGHT=#77bf16     # Light green for states with counties
COUNTY_HIGHLIGHT=#2b4a15    # Dark green for highlighted counties
BACKGROUND_COLOR=transparent # Transparent background
```

Use 6-digit hex color codes.

## Examples

**Example 1: Florida's Miami-Dade County**
```
FL: Miami-Dade
```
Result: Florida highlighted in light green, Miami-Dade in dark green

**Example 2: Multi-state coverage**
```
CA: Los Angeles, San Diego
TX: Harris, Dallas
```
Result: California and Texas highlighted in light green, specified counties in dark green

**Example 3: Base map only**
```
Enter counties: [press Enter]
```
Result: All states in light gray

## Files

- `main.py` — Entry point, handles user interaction and orchestration
- `map_generator.py` — Core SVG generation logic
- `cli.py` — Interactive input handling
- `.env` — Your configuration (colors, settings)
- `.env.example` — Template configuration
- `data/` — GeoJSON data (auto-downloaded on first run)
- `output/` — Generated maps

## Troubleshooting

**GeoJSON data not downloading?**
- Check internet connection
- Fallback data will be created automatically (though it won't have state/county boundaries)

**PNG export fails?**
- This is optional. SVG export always works.
- For PNG, install cairosvg: `pip install cairosvg`

**Map looks wrong?**
- Verify state/county names in your input
- Check that state abbreviations are correct (e.g., CA, TX, FL)

## Next Steps

- Run: `python main.py`
- Input test counties
- Open the SVG in a web browser to view
- Modify colors in `.env` and regenerate to customize appearance

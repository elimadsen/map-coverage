# US Coverage Map Generator

A command-line tool to generate customizable SVG, PNG, and interactive HTML maps of the contiguous United States with highlighted states and counties.

Coded with vibes.

## Features

- **Interactive CLI** — Easy-to-use input prompts
- **County-driven highlighting** — Paste spreadsheet-style county lists and states are automatically highlighted
- **Three-tier coloring**:
  - Base states
  - States with counties
  - Individual counties
- **Transparent background** — Perfect for embedding in presentations or documents
- **SVG + PNG export** — Generate both vector and raster formats
- **Optional interactive HTML export** — Hover, click, and drill into county coverage by state
- **Configurable colors and borders** — Customize via `.env` file

## Installation

### Prerequisites
- Python 3.8+
- pip

### Setup

1. Clone or download this project:
   ```bash
   cd map-coverage
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Configure colors (optional):
   ```bash
   cp .env.example .env
   # Edit .env to customize colors if desired
   ```

## Usage

Run the generator:

```bash
python main.py
```

You'll be prompted to:

1. **Paste counties to highlight** in spreadsheet-style format:
   ```
   TX: Dallas, Denton, Johnson, Parker, Tarrant
   MD: Baltimore, Cecil, Harford
   MD: Calvert, Charles, Prince George's, St. Mary's; VA: Arlington, King George
   ```
   - Use 2-letter state abbreviations (CA, TX, FL, etc.)
   - Use full county names as they appear in US Census data
   - Use commas between counties for one state
   - Use semicolons to put multiple states on the same line
   - Paste multiple lines, then press Enter on a blank line to finish
   - Duplicate counties are ignored automatically
   - Press Enter immediately to skip (generates base map only)

2. **Confirm PNG export** (optional):
   ```
   Export as PNG as well? (y/n):
   ```

3. **Confirm interactive HTML export** (optional):
   ```
   Export interactive HTML as well? (y/n):
   ```

4. **Specify output filename** (default: `coverage_map`):
   ```
   Enter output filename (default: coverage_map):
   ```

### Example Workflow

```
python main.py

US Coverage Map Generator
============================================================

Paste counties to highlight in spreadsheet-style format.
...
Paste county lines: TX: Dallas, Denton, Johnson, Parker, Tarrant
... MD: Baltimore, Cecil, Harford
... MD: Calvert, Charles, Prince George's, St. Mary's; VA: Arlington, King George
... 

✓ Parsed 14 unique counties:
   TX: Dallas
   TX: Denton
   ...

Generating SVG map...
Export as PNG as well? (y/n): y
Export interactive HTML as well? (y/n): y
Enter output filename (default: coverage_map): my_coverage

✓ Done! Files saved to output/
```

Output files:
- `output/my_coverage.svg` — Vector map (scalable, small file size)
- `output/my_coverage.png` — Raster map (fixed resolution, embeddable)
- `output/my_coverage.interactive.html` — Standalone interactive map with hover/click state drill-down

## Configuration

Edit `.env` to customize colors:

```env
# Map Colors Configuration
BASE_COLOR=#ffffff
STATE_HIGHLIGHT=#000000
COUNTY_HIGHLIGHT=#ff6d01
BACKGROUND_COLOR=transparent
BORDER_COLOR=#ffffff
BORDER_WIDTH=0.8

# Interactive export tuning
INTERACTIVE_HOVER_SCALE=1.035
INTERACTIVE_ANIMATION_MS=240
INTERACTIVE_BLUR_PX=2.5
INTERACTIVE_LABEL_MIN_AREA=350

# Data refresh settings
DATA_REFRESH_DAYS=30
FORCE_DATA_REFRESH=false
```

### Color Format
Use 6-digit hex color codes (e.g., `#ff0000` for red). `transparent` is also supported for the background.

## Data Sources

The tool automatically downloads US geographic data on first run:
- **States**: Natural Earth 110m Admin 1 States
- **Counties**: US Census Bureau County FIPS codes and boundaries

Data is cached in the `data/` directory for faster subsequent runs.

Refresh behavior:
- `DATA_REFRESH_DAYS=30` means the tool re-downloads source files when cache is older than 30 days.
- `FORCE_DATA_REFRESH=true` forces a fresh download on every run.
- `DATA_REFRESH_DAYS=0` disables age-based refresh and only refreshes when files are missing (unless forced).

## Troubleshooting

### PNG export issues
PNG export uses Pillow only and does not require Cairo or CairoSVG. If PNG output fails, reinstall dependencies with:
```bash
pip install -r requirements.txt
```

### County not found error
Ensure you're using the exact county name as it appears in US Census data. County names are case-insensitive. For example:
- ✓ `FL: Miami-Dade`
- ✓ `MD: Prince George's, St. Mary's; VA: Arlington`
- ✗ `Florida: Miami-Dade` (state must be 2-letter abbreviation)

### Map appears blank
Ensure your `.env` file exists and contains valid color codes. Re-run and check the printed configuration:
```
Base color: #f3f3f3
State highlight: #999999
County highlight: #1b1b1b
Background: transparent
```

## Example Use Cases

1. **Regional service coverage**: Highlight counties you serve
2. **Distribution network**: Show warehouse and distribution counties
3. **Insurance coverage**: Display which states/counties are covered
4. **Real estate portfolio**: Visualize property locations by county

## License

MIT
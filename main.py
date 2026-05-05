#!/usr/bin/env python3
"""
Main entry point for the US Coverage Map Generator.

Usage:
    python main.py
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

from map_generator import CoverageMapGenerator
from cli import get_county_input, confirm_export_png, confirm_export_interactive, get_output_filename


def _env_to_bool(value: str) -> bool:
    """Convert common env-var truthy values to bool."""
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


def main():
    """Main entry point."""
    # Load environment variables from .env file
    env_file = Path(__file__).parent / ".env"
    if not env_file.exists():
        print("Error: .env file not found. Please copy .env.example to .env and configure colors.")
        sys.exit(1)
    
    load_dotenv(env_file)
    
    # Get colors from environment variables
    base_color = os.getenv("BASE_COLOR", "#f3f3f3")
    state_color = os.getenv("STATE_HIGHLIGHT", "#77bf16")
    county_color = os.getenv("COUNTY_HIGHLIGHT", "#2b4a15")
    background_color = os.getenv("BACKGROUND_COLOR", "transparent")
    border_color = os.getenv("BORDER_COLOR", "#ffffff")
    border_width = float(os.getenv("BORDER_WIDTH", "0.8"))
    interactive_hover_scale = float(os.getenv("INTERACTIVE_HOVER_SCALE", "1.035"))
    interactive_animation_ms = int(os.getenv("INTERACTIVE_ANIMATION_MS", "240"))
    interactive_blur_px = float(os.getenv("INTERACTIVE_BLUR_PX", "2.5"))
    interactive_label_min_area = float(os.getenv("INTERACTIVE_LABEL_MIN_AREA", "350"))
    data_refresh_days = int(os.getenv("DATA_REFRESH_DAYS", "30"))
    force_data_refresh = _env_to_bool(os.getenv("FORCE_DATA_REFRESH", "false"))
    
    print("\nLoading configuration...")
    print(f"  Base color: {base_color}")
    print(f"  State highlight: {state_color}")
    print(f"  County highlight: {county_color}")
    print(f"  Background: {background_color}")
    print(f"  Border color: {border_color}")
    print(f"  Border width: {border_width}")
    print(f"  Interactive hover scale: {interactive_hover_scale}")
    print(f"  Interactive animation ms: {interactive_animation_ms}")
    print(f"  Interactive blur px: {interactive_blur_px}")
    print(f"  Interactive label min area: {interactive_label_min_area}")
    print(f"  Data refresh days: {data_refresh_days}")
    print(f"  Force data refresh: {force_data_refresh}")
    
    # Initialize map generator
    print("\nInitializing map generator...")
    generator = CoverageMapGenerator(
        base_color,
        state_color,
        county_color,
        background_color,
        border_color=border_color,
        border_width=border_width,
        interactive_hover_scale=interactive_hover_scale,
        interactive_animation_ms=interactive_animation_ms,
        interactive_blur_px=interactive_blur_px,
        interactive_label_min_area=interactive_label_min_area,
        data_refresh_days=data_refresh_days,
        force_data_refresh=force_data_refresh,
    )
    
    # Get user input
    counties = get_county_input()

    matched_counties = counties
    if counties:
        matched_counties, unmatched_counties = generator.validate_counties(counties)
        if unmatched_counties:
            suggestions = generator.suggest_counties(unmatched_counties)
            print("\n✗ The following items could not be mapped and will be skipped:")
            for state_abbr, county_name in unmatched_counties:
                county_suggestions = suggestions.get((state_abbr, county_name), [])
                if county_suggestions:
                    suggestion_text = ", ".join(county_suggestions)
                    print(f"  {state_abbr}: {county_name} (did you mean: {suggestion_text}?)")
                else:
                    print(f"  {state_abbr}: {county_name}")

        if matched_counties:
            print(f"\n✓ {len(matched_counties)} counties will be rendered on the map.")
        else:
            print("\n⚠ No provided counties could be mapped. Generating base map only.")
    
    # Generate map
    print("\nGenerating SVG map...")
    svg_content = generator.generate_svg(matched_counties)
    
    # Get output filename
    output_filename = get_output_filename()
    output_dir = Path(__file__).parent / "output"
    output_dir.mkdir(exist_ok=True)
    
    # Export SVG
    svg_path = output_dir / f"{output_filename}.svg"
    generator.export_svg(svg_content, str(svg_path))
    
    # Ask about PNG export
    if confirm_export_png():
        png_path = output_dir / f"{output_filename}.png"
        generator.export_png(svg_content, str(png_path))

    if confirm_export_interactive():
        interactive_path = output_dir / f"{output_filename}.interactive.html"
        generator.export_interactive_html(matched_counties, str(interactive_path))
    
    print(f"\n✓ Done! Files saved to {output_dir}")
    print("\nYou can now update the counties in your next run to modify the coverage map.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nCancelled by user.")
        sys.exit(0)
    except Exception as e:
        print(f"\n✗ Error: {e}")
        sys.exit(1)

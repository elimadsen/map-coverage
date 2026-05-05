from typing import List, Tuple


def parse_county_input(input_string: str) -> List[Tuple[str, str]]:
    """
    Parse county input in pasted spreadsheet format.
    
    Args:
        input_string: Multiline text containing one or more state groups in the form
            "TX: Dallas, Denton; OK: Tulsa, Canadian"
    
    Returns:
        List of unique (state_abbr, county_name) tuples in input order
    
    Raises:
        ValueError: If input format is invalid
    """
    if not input_string.strip():
        return []

    counties: List[Tuple[str, str]] = []
    seen = set()

    for raw_line in input_string.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        state_groups = [segment.strip() for segment in line.split(";") if segment.strip()]
        for group in state_groups:
            if ":" not in group:
                raise ValueError(
                    f"Invalid format: '{group}'. Expected STATE: county_1, county_2 format"
                )

            state, county_blob = group.split(":", 1)
            state = state.strip().upper()
            county_blob = county_blob.strip()

            if not state or not county_blob:
                raise ValueError(f"Invalid format: '{group}'. State and county list cannot be empty")

            if len(state) != 2:
                raise ValueError(
                    f"Invalid state abbreviation: '{state}'. Use 2-letter abbreviation (e.g., FL, CA)"
                )

            county_names = [county.strip() for county in county_blob.split(",") if county.strip()]
            if not county_names:
                raise ValueError(f"Invalid format: '{group}'. Provide at least one county")

            for county in county_names:
                entry = (state, county)
                if entry in seen:
                    continue
                seen.add(entry)
                counties.append(entry)

    return counties


def get_county_input() -> List[Tuple[str, str]]:
    """
    Interactively prompt user for county input.
    
    Returns:
        List of (state_abbr, county_name) tuples
    """
    print("\n" + "=" * 60)
    print("US Coverage Map Generator")
    print("=" * 60)
    print("\nPaste counties to highlight in spreadsheet-style format.")
    print("Each line can contain one or more state groups.")
    print("Use commas between counties and semicolons between states on the same line.")
    print("\nExamples:")
    print("  TX: Dallas, Denton, Johnson, Parker, Tarrant")
    print("  MD: Calvert, Charles, Prince George's, St. Mary's; VA: Arlington, King George")
    print("  FL: Hernando, Hillsborough, Manatee, Pasco, Pinellas")
    print("\nPaste your lines, then press Enter on a blank line to finish.")
    print("Press Enter immediately to skip highlighting (base map only).\n")
    
    while True:
        try:
            lines = []
            prompt = "Paste county lines: "

            while True:
                current_line = input(prompt)
                if not current_line.strip():
                    break
                lines.append(current_line)
                prompt = "... "

            user_input = "\n".join(lines).strip()
            counties = parse_county_input(user_input)

            if counties:
                print(f"\n✓ Parsed {len(counties)} unique counties:")
                for state, county in counties:
                    print(f"  {state}: {county}")

            return counties
        except ValueError as e:
            print(f"\n✗ Error: {e}")
            print("Please try again.\n")


def confirm_export_png() -> bool:
    """
    Ask user if they want to export PNG as well.
    
    Returns:
        True if user wants PNG export, False otherwise
    """
    while True:
        response = input("\nExport as PNG as well? (y/n): ").strip().lower()
        if response in ("y", "yes"):
            return True
        elif response in ("n", "no"):
            return False
        else:
            print("Please enter 'y' or 'n'")


def confirm_export_interactive() -> bool:
    """Ask user if they want to export an interactive HTML map as well."""
    while True:
        response = input("\nExport interactive HTML as well? (y/n): ").strip().lower()
        if response in ("y", "yes"):
            return True
        elif response in ("n", "no"):
            return False
        else:
            print("Please enter 'y' or 'n'")


def get_output_filename() -> str:
    """
    Prompt user for output filename (without extension).
    
    Returns:
        Filename without extension
    """
    default_name = "coverage_map"
    filename = input(f"\nEnter output filename (default: {default_name}): ").strip()
    return filename if filename else default_name

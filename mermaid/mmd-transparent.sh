#!/bin/bash

# mmd-transparent.sh
# Render a Mermaid diagram to a light and a dark SVG (transparent background) for
# the README, which switches between them with <picture> / prefers-color-scheme.
#
# Usage:   ./mmd-transparent.sh input_file.mmd output_basename
# Example: ./mmd-transparent.sh diagram.mmd diagram
#          -> diagram-light.svg, diagram-dark.svg
#
# Labels are plain SVG text (htmlLabels: false in config.json) so the files are
# valid standalone SVG that renders inside <img>.

if [ $# -lt 2 ]; then
    echo "Usage: $0 input_file.mmd output_basename"
    exit 1
fi

INPUT_FILE=$1
OUTPUT_BASE=$2

for theme in default dark; do
    suffix=$([ "$theme" = "default" ] && echo light || echo dark)
    out="${OUTPUT_BASE}-${suffix}.svg"
    echo "Generating $out from $INPUT_FILE (theme: $theme)..."
    mmdc -i "$INPUT_FILE" -o "$out" -t "$theme" -b transparent \
        -c config.json -p puppeteer-config.json
done

echo "Done"

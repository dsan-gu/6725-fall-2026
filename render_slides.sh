#!/bin/bash

# Array of week files with their descriptive names
week_files=(
  "week-01-genai-foundations-and-coding-assistants"
  "week-02-inference"
  "week-03-rag-and-intro-to-agents"
  "week-04-advanced-rag"
  "week-05-introduction-to-agents"
  "week-06-mcp-and-a2a"
  "week-07-evals-and-observability"
  "week-08-agent-evals-in-practice"
  "week-09-agent-deployment"
  "week-10-a2a-and-agent-primitives"
  "week-11-identity-policy-guardrails"
  "week-12-tokenomics-semantic-layer"
  "week-13-finetuning-and-responsible-ai"
)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUTPUT_DIR="${SCRIPT_DIR}/docs/assets/html"

# Locate quarto: use QUARTO_BIN if set, then PATH, then known install locations
QUARTO_BIN="${QUARTO_BIN:-}"
if [ -z "$QUARTO_BIN" ]; then
  if command -v quarto >/dev/null 2>&1; then
    QUARTO_BIN="quarto"
  else
    for candidate in "$HOME/opt/bin/quarto" "/usr/local/bin/quarto" "/opt/homebrew/bin/quarto" "/Applications/quarto/bin/quarto"; do
      if [ -x "$candidate" ]; then
        QUARTO_BIN="$candidate"
        break
      fi
    done
  fi
fi

if [ -z "$QUARTO_BIN" ]; then
  echo "Error: quarto not found. Install it (https://quarto.org/docs/download/) or set QUARTO_BIN to its path."
  exit 1
fi

echo "Using quarto: $QUARTO_BIN"

for week_file in "${week_files[@]}"; do
  input_file="${SCRIPT_DIR}/docs/lectures/slides/${week_file}.qmd"
  if [ -f "$input_file" ]; then
    # Extract week number for output filename (remove leading zero for single digits)
    week_num=$(echo "$week_file" | sed -E 's/^week-0?([0-9]+).*/\1/')
    output_file="week${week_num}.html"

    echo "Rendering ${week_file}..."
    # Render to the slides directory first
    cd "${SCRIPT_DIR}/docs/lectures/slides"
    "$QUARTO_BIN" render "${week_file}.qmd" --output "$output_file" -M embed-resources=true

    # Move to the assets/html directory
    if [ -f "$output_file" ]; then
      mv "$output_file" "${OUTPUT_DIR}/${output_file}"
      echo "  -> Moved to ${OUTPUT_DIR}/${output_file}"
    fi

    cd "${SCRIPT_DIR}"

    # Clean up any stray HTML file in repo root
    if [ -f "${SCRIPT_DIR}/${output_file}" ]; then
      rm "${SCRIPT_DIR}/${output_file}"
    fi
  else
    echo "Warning: ${input_file} does not exist, skipping..."
  fi
done

echo "Slide rendering complete!"

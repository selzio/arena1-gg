# ARENA1: preserve the stagger across wall repeats

The original wall has five courses (A/B/A/B/A). Repeating the whole texture puts two A courses together, forming crosses along the horizontal repeat boundary. The site now repeats a four-course SVG viewport (A/B/A/B), using the original image bytes and the original CSS scale. The wall lighting, dust and footer are unchanged.

Deploy with `python3 apply.py <arena-static-root> <viewer-index.html> <arena-site-light-v5.css> <arena1-wall-running-bond-v1.svg>`. Add `--rollback` to restore the previous lighting stylesheet links.

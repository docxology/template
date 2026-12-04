% AutoResearch exemplar preamble.

```latex
\usepackage{geometry}
\geometry{margin=0.25in,includefoot}
\usepackage{graphicx}
\usepackage{xcolor}

% Render the pending-pairing cross with an installed glyph.
\usepackage{newunicodechar,pifont}
\newunicodechar{✗}{\ding{55}}

% Preserve word and line boundaries in the descriptive PDF.
\AtBeginDocument{%
  \spaceskip=3.6pt plus 1.5pt\relax
  \hyphenpenalty=10000\relax
}
```

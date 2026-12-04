<!--
Preamble / front-matter notes for the descriptive manuscript.

This manuscript documents the layout ENGINE. It is rendered by the repository's
Stage-03 infrastructure manuscript renderer into output/pdf/. It is intentionally
separate from the newspaper artifact (output/pdf/the-triplicate.pdf), which is
produced by the Stage-02 scripts. Section files are numbered and concatenated in
lexicographic order: 00_abstract → 01_introduction → 02..04 → 99_references.
-->

```latex
% Preserve word boundaries in the descriptive manuscript PDF.
\AtBeginDocument{%
  \spaceskip=3.6pt plus 1.5pt\relax
  \hyphenpenalty=10000\relax
}
```

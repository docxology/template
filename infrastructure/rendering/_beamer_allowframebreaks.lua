-- _beamer_allowframebreaks.lua
--
-- Pandoc Lua filter applied during Beamer rendering. It tags every
-- heading through h4 with the
-- ``allowframebreaks`` class, which Pandoc's Beamer writer turns into
-- ``\begin{frame}[allowframebreaks]``. Without this, a long section
-- whose markdown source has no h2 sub-breaks gets wrapped in a single
-- frame, produces an overfull vbox in xelatex, and the driver returns
-- code 256 — leaving a 15-byte PDF stub on disk.
--
-- The filter is intentionally tiny and stateless so it can be applied
-- to any Beamer build without coordination with the source markdown. The
-- renderer chooses slide-level 2--4 from the source; tagging through h4
-- keeps whichever heading is producing frames breakable.

function Header(elem)
  if elem.level <= 4 then
    table.insert(elem.classes, 'allowframebreaks')
  end
  return elem
end

-- Long flat tables cannot break inside Beamer's alignment boxes. Paginate
-- whole rows before serialization, repeating the complete header. Unknown
-- spans, multiple bodies, intermediate heads, and footers retain their input.
local function plain_inlines(inlines)
  for _, inline in ipairs(inlines) do
    if inline.t == 'Emph' or inline.t == 'Strong' or inline.t == 'Link'
        or inline.t == 'Span' or inline.t == 'Strikeout' or inline.t == 'Underline'
        or inline.t == 'SmallCaps' or inline.t == 'Superscript' or inline.t == 'Subscript'
        or inline.t == 'Quoted' then
      if inline.attr and inline.attr.identifier ~= '' then return false end
      if not plain_inlines(inline.content) then return false end
    elseif inline.t == 'Cite' or inline.t == 'Math' then
      -- Citations and math are bounded atomic table content after citeproc.
    elseif inline.t == 'RawInline' then
      -- Pandoc citeproc may emit bounded HTML/LaTeX link fragments.
    elseif inline.t ~= 'Str' and inline.t ~= 'Space' and inline.t ~= 'SoftBreak'
        and inline.t ~= 'LineBreak' and inline.t ~= 'Code' then
      return false
    elseif inline.attr and inline.attr.identifier ~= '' then
      return false
    end
  end
  return true
end

local function flat_rows(rows, columns)
  for _, row in ipairs(rows) do
    if #row.cells ~= columns or row.attr.identifier ~= '' then return false end
    for _, cell in ipairs(row.cells) do
      if cell.row_span ~= 1 or cell.col_span ~= 1
          or cell.attr.identifier ~= '' then return false end
      for _, block in ipairs(cell.contents) do
        if (block.t ~= 'Plain' and block.t ~= 'Para')
            or not plain_inlines(block.content) then return false end
      end
    end
  end
  return true
end

local function evidence_marker(inline)
  -- This writer variable is set only by the independent marked-source job.
  -- Neither ordinary RawInline TeX nor authored metadata enables the mode.
  return tostring(PANDOC_WRITER_OPTIONS.variables['template-native-markers']) == 'mcid'
      and inline.format == 'tex' and (inline.text == '\\special{pdf:code EMC}'
      or inline.text:match('^\\special{pdf:code /Span <</MCID %d+>> BDC}$'))
end

local function inline_chars(inlines)
  local n = 0
  for _, inline in ipairs(inlines) do
    if inline.t == 'Str' or inline.t == 'Code' or inline.t == 'Math' then
      n = n + #inline.text
    elseif inline.t == 'Space' or inline.t == 'SoftBreak' or inline.t == 'LineBreak' then
      n = n + 1
    elseif inline.t == 'Cite' then
      n = n + 18
    elseif inline.t == 'RawInline' then
      if not evidence_marker(inline) then n = n + 10 end
    elseif inline.t == 'Math' then
      n = n + 8
    elseif inline.t == 'Emph' or inline.t == 'Strong' or inline.t == 'Link'
        or inline.t == 'Span' or inline.t == 'Strikeout' or inline.t == 'Underline'
        or inline.t == 'SmallCaps' or inline.t == 'Superscript' or inline.t == 'Subscript'
        or inline.t == 'Quoted' then
      n = n + inline_chars(inline.content)
    end
  end
  return n
end

local function row_weight(row, colspecs)
  local max_lines = 1
  for index, cell in ipairs(row.cells) do
    local col_width = 0.25
    if colspecs[index] and colspecs[index][2] and colspecs[index][2] > 0 then
      col_width = colspecs[index][2]
    end
    local chars_per_line = math.max(12, math.floor(col_width * 95))
    local chars = 0
    for _, block in ipairs(cell.contents) do
      if block.content then
        chars = chars + inline_chars(block.content)
      end
    end
    local lines = math.max(1, math.ceil(chars / chars_per_line))
    if lines > max_lines then max_lines = lines end
  end
  return max_lines
end

local function paginate_table(elem)
  local max_rows = 8
  local max_weight = 12
  if #elem.colspecs == 0 or #elem.bodies ~= 1 or #elem.foot.rows ~= 0 then return nil end
  local body = elem.bodies[1]
  if #body.head ~= 0 or #body.body <= 1 or body.row_head_columns ~= 0
      or body.attr.identifier ~= '' or elem.head.attr.identifier ~= ''
      or elem.foot.attr.identifier ~= '' then return nil end
  if not flat_rows(elem.head.rows, #elem.colspecs)
      or not flat_rows(body.body, #elem.colspecs) then return nil end
  local total_weight = 0
  for _, row in ipairs(body.body) do
    total_weight = total_weight + row_weight(row, elem.colspecs)
  end
  if #body.body <= max_rows and total_weight <= max_weight then return nil end
  local blocks = pandoc.List()
  local chunk = pandoc.List()
  local chunk_weight = 0
  local part_index = 1
  for _, row in ipairs(body.body) do
    local w = row_weight(row, elem.colspecs)
    if #chunk > 0 and (#chunk >= max_rows or chunk_weight + w > max_weight) then
      if part_index > 1 then blocks:insert(pandoc.RawBlock('latex', '\\framebreak')) end
      local part = elem:clone()
      part.bodies[1].body = chunk
      if part_index > 1 then
        part.identifier = ''
        part.caption = pandoc.Caption()
      end
      blocks:insert(part)
      part_index = part_index + 1
      chunk = pandoc.List()
      chunk_weight = 0
    end
    chunk:insert(row:clone())
    chunk_weight = chunk_weight + w
  end
  if #chunk > 0 then
    if part_index > 1 then blocks:insert(pandoc.RawBlock('latex', '\\framebreak')) end
    local part = elem:clone()
    part.bodies[1].body = chunk
    if part_index > 1 then
      part.identifier = ''
      part.caption = pandoc.Caption()
    end
    blocks:insert(part)
  end
  return blocks
end

function Pandoc(doc)
  if FORMAT ~= 'beamer' then return nil end
  local blocks = pandoc.List()
  for _, block in ipairs(doc.blocks) do
    local parts = block.t == 'Table' and paginate_table(block) or nil
    if parts then blocks:extend(parts) else blocks:insert(block) end
  end
  doc.blocks = blocks
  return doc
end

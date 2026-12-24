-- Preserve the declared cross-format roles of raw source in native Office books.
-- Unknown raw forms remain untouched and therefore remain an acceptance obligation.
local target = nil

local function equation(raw)
  local body = raw:match('^%s*\\begin{equation}%s*(.-)%s*\\end{equation}%s*$')
  if not body then return nil end
  local label = body:match('^\\label{([%w:_%-]+)}%s*')
  if not label then return nil end
  body = body:gsub('^\\label{[%w:_%-]+}%s*', '', 1)
  if body:find('\\label', 1, true) or body:find('\\begin{equation}', 1, true) then return nil end
  -- Reading the standard equation syntax preserves the identifier contract of
  -- pandoc-crossref, rather than inventing an unrelated numbering scheme.
  return pandoc.read('$$\n' .. body .. '\n$$ {#' .. label .. '}\n', 'markdown').blocks
end

local function pagebreak()
  if target == 'docx' then
    return pandoc.RawBlock('openxml', '<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
  end
  return pandoc.RawBlock('html', '<div class="template-office-pagebreak" style="break-after: page; page-break-after: always;"></div>')
end

local begin_compact = '\\thispagestyle{empty}\n\\setlength{\\parskip}{0pt}\n\\setlength{\\itemsep}{0pt}\n\\begin{samepage}\n\\scriptsize'
local end_begin = '% transmission-end-bookend\n\\clearpage\n' .. begin_compact

-- A generated separator immediately before the end bookend and its opening
-- \clearpage request one shared native break. Preserve any other raw input.
local function shares_end_break(block, following)
  return block.format == 'latex' and block.text == '% transmission-end-page-break\n\\newpage'
    and following and following.t == 'RawBlock' and following.format == 'latex' and following.text == end_begin
end

local function header(raw)
  local command, title, suffix = raw:match('^%s*\\([%a]+)%*{([^{}]+)}(.-)%s*$')
  local levels = {section=1, subsection=2, subsubsection=3}
  if not command or not levels[command] then return nil end
  local label = suffix:match('^\\label{([%w:_%-]+)}$')
  if suffix ~= '' and not label then return nil end
  return pandoc.Header(levels[command], pandoc.Inlines{pandoc.Str(title)}, pandoc.Attr(label or '', {'unnumbered'}))
end

local function comment_description(raw)
  raw = raw:match('^%s*(.-)%s*$')
  local body = raw:match('^<!%-%-(.-)%-%-!?>$')
  -- Both HTML terminators end the comment. A later closing marker cannot
  -- turn intervening visible source into an image alternative.
  if not body or body:find('%-%-!?>') then return nil end
  return body:match('^%s*alt:%s*(.-)%s*$')
end

local function alt_comment(block)
  if block and block.t == 'RawBlock' and block.format == 'html' then
    local description = comment_description(block.text)
    if description then return description:gsub('%s+', ' ') end
  end
end

local function standalone_image(block)
  if block and block.t == 'Figure' then
    if #block.content ~= 1 then return nil end
    block = block.content[1]
  end
  if not block or (block.t ~= 'Plain' and block.t ~= 'Para') or #block.content ~= 1 then
    return nil
  end
  local image = block.content[1]
  if image.t == 'Image' then return image end
end

local function authored_alternative(image, block)
  local alt = image.attributes['alt']
  if alt and alt:match('%S') then return alt end
  -- The Markdown reader moves an explicit alt attribute into Image.caption
  -- when it creates an implicit Figure, while retaining the visible caption.
  if block and block.t == 'Figure' then
    local description = pandoc.utils.stringify(image.caption)
    local caption = pandoc.utils.stringify(block.caption.long)
    if description:match('%S') and description ~= caption then return description end
  end
end

local function trailing_alternatives(blocks)
  local trailing, consumed = {}, {}
  for index, block in ipairs(blocks) do
    local description = alt_comment(block)
    local previous = description and standalone_image(blocks[index - 1])
    if previous then
      local previous_has_prefix = alt_comment(blocks[index - 2]) and not consumed[index - 2]
      local following = standalone_image(blocks[index + 1])
      local following_needs_prefix = authored_alternative(previous, blocks[index - 1])
        and following and not authored_alternative(following, blocks[index + 1])
      if not previous_has_prefix and not following_needs_prefix then
        trailing[index - 1], consumed[index] = description, true
      end
    end
  end
  return trailing, consumed
end

local function move_inline_mermaid_label(admitted_targets)
  return function(div)
    if #div.content ~= 1 or not div.identifier:match('^fig:.+') or div.classes:includes('subfigures') then return nil end
    local figure = div.content[1]
    if figure.t ~= 'Figure' or figure.identifier ~= '' or #figure.content ~= 1 then return nil end
    local body = figure.content[1]
    if body.t ~= 'Plain' or #body.content ~= 1 then return nil end
    local image = body.content[1]
    if image.t ~= 'Image' or image.attributes['data-template-max-height'] ~= '4.2in' then return nil end
    if not admitted_targets[image.src] then
      local ordinal, fingerprint = image.src:match('^%.%./figures/mermaid_inline/inline_mermaid_(%d+)_([0-9a-f]+)%.png$')
      if not ordinal or #ordinal < 4 or #fingerprint ~= 12 then return nil end
    end

    -- Crossref numbers the Figure, while the surrounding Div retains its context.
    figure.identifier = div.identifier
    div.identifier = ''
    return div
  end
end

function Pandoc(doc)
  target = FORMAT
  if target == 'json' then target = pandoc.utils.stringify(doc.meta['office-native-target'] or '') end
  if target ~= 'docx' and target ~= 'epub' and target ~= 'epub3' then return doc end
  if target == 'epub3' then target = 'epub' end
  local result = pandoc.List()
  local compact = nil
  local alternative = nil
  local retained_alternatives = doc.meta['template-office-source-alternatives']
  local raw_admitted = doc.meta['office-admitted-mermaid-targets']
  doc.meta['office-admitted-mermaid-targets'] = nil
  local admitted_targets = {}
  if not retained_alternatives and #PANDOC_STATE.input_files > 0 and raw_admitted ~= nil then
    local primary_input = PANDOC_STATE.input_files[1] or ''
    if primary_input:match('%.json$') and pandoc.utils.type(raw_admitted) == 'List' then
      for _, item in ipairs(raw_admitted) do
        admitted_targets[pandoc.utils.stringify(item)] = true
      end
    elseif FORMAT == 'json' then
      local decoded = pandoc.json.decode(pandoc.utils.stringify(raw_admitted))
      if type(decoded) == 'table' then
        for _, item in ipairs(decoded) do
          if type(item) == 'string' then admitted_targets[item] = true end
        end
      end
    end
  end
  if not retained_alternatives then doc = doc:walk({Div=move_inline_mermaid_label(admitted_targets)}) end
  local source_alternatives = pandoc.List()
  local trailing, consumed = {}, {}
  if not retained_alternatives then trailing, consumed = trailing_alternatives(doc.blocks) end
  local image_index = 0
  doc.meta['template-office-source-alternatives'] = nil
  local function append(block)
    if compact then compact:insert(block) else result:insert(block) end
  end
  for index, block in ipairs(doc.blocks) do
    if not retained_alternatives and not consumed[index] then
      local description = alt_comment(block)
      if description then
        if alternative then error('native Office source alt has no following image') end
        alternative = description
      end
    end
    local standalone = not retained_alternatives and standalone_image(block)
    local authored = standalone and authored_alternative(standalone, block)
    block = block:walk({Image=function(image)
      image_index = image_index + 1
      if retained_alternatives then
        if not retained_alternatives[image_index] then error('native Office source image order changed during filters') end
        local description = pandoc.utils.stringify(retained_alternatives[image_index])
        if description ~= '' then
          image.attributes['alt'] = description
          -- Pandoc's DOCX writer derives docPr.descr from Image.caption, even
          -- when an alt attribute exists. Figure.caption retains the original
          -- visible caption independently, so this restores the actual image
          -- alternative without replacing the displayed figure caption.
          image.caption = pandoc.Inlines{pandoc.Str(description)}
        end
        alternative = nil
      else
        local description = authored or authored_alternative(image) or trailing[index] or alternative
        if description then image.attributes['alt'] = description end
        alternative = nil
      end
      source_alternatives:insert(pandoc.MetaString(image.attributes['alt'] or ''))
      return image
    end})
    if block.t == 'RawBlock' and (block.format == 'latex' or block.format == 'tex') then
      local raw = block.text:gsub('%s+$', '')
      if raw == begin_compact or raw == end_begin then
        if compact then error('nested native Office samepage group is unsupported') end
        if raw == end_begin then result:insert(pagebreak()) end
        compact = pandoc.List()
      elseif raw == '\\end{samepage}' or raw == '\\end{samepage}\n\\newpage' then
        if not compact then error('native Office samepage end has no beginning') end
        -- Ordered key/value pairs keep the serialized attribute order
        -- deterministic across Lua hash seeds, Pandoc runs and versions.
        local attr = pandoc.Attr('', {'template-transmission'}, {
          {'style', 'break-inside: avoid; page-break-inside: avoid; font-size: 70%; margin: 0;'},
          {'custom-style', 'TemplateTransmission'},
        })
        result:insert(pandoc.Div(compact, attr))
        compact = nil
        if raw:find('\\newpage', 1, true) then result:insert(pagebreak()) end
      elseif raw == '\\newpage' or raw == '\\clearpage' then append(pagebreak())
      elseif not retained_alternatives and not compact and shares_end_break(block, doc.blocks[index + 1]) then
        -- The immediately following compact opener emits the shared page break.
      else
        local h = header(raw)
        local e = equation(raw)
        if h then append(h) elseif e then for _, child in ipairs(e) do append(child) end else append(block) end
      end
    elseif block.t == 'Para' or block.t == 'Plain' then
      local pending = pandoc.Inlines{}
      local function flush()
        if #pending > 0 then
          append(block.t == 'Para' and pandoc.Para(pending) or pandoc.Plain(pending))
          pending = pandoc.Inlines{}
        end
      end
      for _, inline in ipairs(block.content) do
        local e = nil
        if inline.t == 'RawInline' and (inline.format == 'tex' or inline.format == 'latex') then
          e = equation(inline.text)
        end
        if e then
          flush()
          for _, child in ipairs(e) do append(child) end
        else pending:insert(inline) end
      end
      flush()
    else append(block) end
  end
  if compact then error('native Office samepage group has no ending') end
  if alternative then error('native Office source alt has no following image') end
  if retained_alternatives then
    if #retained_alternatives ~= image_index then error('native Office source image count changed during filters') end
  else
    -- Crossref can rebuild Figure nodes and discard Image alt attributes and
    -- raw HTML comments for DOCX. Carry the exact ordered descriptions through
    -- that filter, restore them in the final pass, then remove this metadata.
    doc.meta['template-office-source-alternatives'] = pandoc.MetaList(source_alternatives)
  end
  doc.blocks = result
  return doc
end

return {{Pandoc=Pandoc}}

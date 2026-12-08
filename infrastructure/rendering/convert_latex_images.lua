-- Pandoc Lua filter to convert LaTeX \includegraphics commands to HTML img tags
-- This filter handles the conversion of LaTeX image commands that pandoc doesn't automatically convert

-- Helper function to extract caption text from Para content
local function is_latex(element)
  return element.format == "tex" or element.format == "latex"
end

local function extract_text_from_inlines(inlines, include_latex)
  local text_parts = {}
  for _, inline in ipairs(inlines) do
    if inline.t == "Str" then
      table.insert(text_parts, inline.text)
    elseif inline.t == "Space" then
      table.insert(text_parts, " ")
    elseif inline.t == "Math" then
      -- Preserve math as LaTeX for MathJax
      table.insert(text_parts, "\\(" .. inline.text .. "\\)")
    elseif inline.t == "RawInline" and (inline.format == "html" or (include_latex and is_latex(inline))) then
      table.insert(text_parts, inline.text)
    end
  end
  return table.concat(text_parts)
end

local function clean_caption_text(text)
  text = text:gsub("\\eqref{[^}]+}", "(Equation)")
  text = text:gsub("\\ref{[^}]+}", "(Ref)")
  return text
end

local function extract_braced_command_content(content, command_name)
  local prefix = "\\" .. command_name .. "{"
  local start_pos = content:find(prefix, 1, true)
  if not start_pos then
    return nil
  end

  local content_start = start_pos + #prefix
  local depth = 1

  for idx = content_start, #content do
    local ch = content:sub(idx, idx)
    if ch == "{" then
      depth = depth + 1
    elseif ch == "}" then
      depth = depth - 1
      if depth == 0 then
        return content:sub(content_start, idx - 1)
      end
    end
  end

  return nil
end

local function extract_caption_from_raw(content)
  local caption_text = extract_braced_command_content(content, "caption")
  if caption_text then
    return clean_caption_text(caption_text)
  end
  return ""
end

local function textwidth_to_percent(width_match)
  if width_match:match("\\textwidth") then
    local frac = width_match:match("^([%d.]+)\\textwidth$")
    if frac then
      local n = tonumber(frac)
      if n then
        local pct = n * 100
        local nearest_int = math.floor(pct + 0.5)
        if math.abs(pct - nearest_int) < 1e-9 then
          return string.format("%d%%", nearest_int)
        end
        return string.format("%s%%", tostring(pct))
      end
    end
    return "100%"
  end

  return width_match
end

local function latex_image(content, inline)
  local options, filename = content:match("\\includegraphics%s*%[([^%]]*)%]%s*{([^}]+)}")
  filename = filename or content:match("\\includegraphics%s*{([^}]+)}")
  if not filename then
    return nil
  end

  local width_option = options and options:match("width=([^,]+)")
  local width = width_option and textwidth_to_percent(width_option) or "100%"
  local path = filename:gsub("^%.%./output/figures/", "../figures/")
  path = path:gsub("^output/figures/", "../figures/")
  path = path:gsub("^figures/", "../figures/")
  local alt = path:gsub("%.%w+$", "")
  local class = inline and ' class="figure"' or ''
  return string.format('<img src="%s" alt="%s" style="max-width: %s; height: auto;"%s>', path, alt, width, class)
end

local seen_figure_ids = {}
local label_command = "\\label%f[^%a@]"

local function in_figure_environment(content)
  return content:find("\\begin%s*{figure%*?}") ~= nil
end

local function has_figure_metadata(content)
  return content:find("\\caption%f[^%a@]") or content:find(label_command) or in_figure_environment(content)
end

local function latex_figure(content, image)
  local _, label_count = content:gsub(label_command, "")
  if label_count > 1 then
    error("Multiple authored labels in one LaTeX figure")
  end

  local id = ''
  local label = content:match(label_command .. "%s*{(fig:[A-Za-z0-9_.:%-]+)}")
  if label and not _G.template_no_crossref then
    if seen_figure_ids[label] then
      error("Duplicate authored LaTeX figure label: " .. label)
    end
    seen_figure_ids[label] = true
    id = string.format(' id="%s"', label)
  end

  local caption = extract_caption_from_raw(content)
  local caption_html = caption ~= "" and string.format('<figcaption>%s</figcaption>', caption) or ''
  return string.format('<figure%s class="figure">%s%s</figure>', id, image, caption_html)
end

-- Group figures while their raw inline commands are still available. A complete
-- inline figure also becomes its own block so it cannot nest inside an HTML p.
local function convert_figure_paragraph(element)
  local content = extract_text_from_inlines(element.content, true)
  local figure_begin = "\\begin%s*{figure%*?}"
  local _, figure_count = content:gsub(figure_begin, "")
  if figure_count == 1 and content:find("^%s*" .. figure_begin) and content:find("\\end%s*{figure%*?}%s*$") then
    for _, inline in ipairs(element.content) do
      if inline.t == "RawInline" and inline.format == "html" and inline.text:match("^<img%s") then
        return pandoc.RawBlock("html", latex_figure(content, inline.text))
      end
    end
    local image = latex_image(content, true)
    if image then
      return pandoc.RawBlock("html", latex_figure(content, image))
    end
    return element
  end

  local blocks = pandoc.List()
  local inlines = pandoc.List()
  local function finish_paragraph()
    if #inlines > 0 and inlines[#inlines].t == "Space" then
      inlines:remove()
    end
    if #inlines > 0 then
      blocks:insert(pandoc.Para(inlines))
    end
    inlines = pandoc.List()
  end
  for _, inline in ipairs(element.content) do
    local image = inline.t == "RawInline" and is_latex(inline) and has_figure_metadata(inline.text)
      and latex_image(inline.text, true)
    if image then
      finish_paragraph()
      blocks:insert(pandoc.RawBlock("html", latex_figure(inline.text, image)))
    elseif inline.t ~= "Space" or #inlines > 0 then
      inlines:insert(inline)
    end
  end
  if #blocks > 0 then
    finish_paragraph()
    return blocks
  end
  return element
end

local function clean_orphan_figure_commands(el)
  local para_content = extract_text_from_inlines(el.content)

  -- Check for standalone LaTeX commands that should be stripped
  local has_figure_commands = para_content:match("\\centering") or
                              para_content:match("\\caption{") or
                              para_content:match("\\label{fig:") or
                              para_content:match("\\end{figure}")

  if has_figure_commands then
    -- This is likely orphaned figure content, strip the LaTeX commands
    local new_content = {}
    local skip_next_space = false

    for _, inline in ipairs(el.content) do
      if inline.t == "RawInline" and inline.format == "html" then
        -- Keep HTML (like converted img tags)
        table.insert(new_content, inline)
        skip_next_space = false
      elseif inline.t == "Str" then
        local text = inline.text
        -- Strip out LaTeX figure commands
        text = text:gsub("\\begin{figure}%[[^%]]*%]", "")
        text = text:gsub("\\begin{figure}", "")
        text = text:gsub("\\end{figure}", "")
        text = text:gsub("\\centering", "")
        text = text:gsub("\\label{[^}]+}", "")

        -- Handle partial caption (might split across Str elements)
        if text:match("\\caption{") then
          skip_next_space = true
          -- Don't include caption start
        elseif text:match("^}") and skip_next_space then
          -- End of caption
          skip_next_space = false
        elseif not skip_next_space and text:match("%S") then
          table.insert(new_content, pandoc.Str(text))
        end
      elseif inline.t == "Space" and not skip_next_space then
        table.insert(new_content, inline)
      end
    end

    if #new_content > 0 then
      return pandoc.Para(new_content)
    end
    return {}
  end

  return el
end

local function convert_raw_inline(element)
  if not is_latex(element) then
    return element
  end
  local content = element.text
  local image = latex_image(content, true)
  if image then
    return pandoc.RawInline("html", has_figure_metadata(content) and latex_figure(content, image) or image)
  end
  return element
end

local function convert_raw_block(element)
  if not is_latex(element) then
    return element
  end
  local content = element.text
  local image = latex_image(content, false)
  if not image then
    return element
  end
  if has_figure_metadata(content) then
    return pandoc.RawBlock("html", latex_figure(content, image))
  end
  return pandoc.RawBlock("html", string.format('<div class="figure">%s</div>', image))
end

return {
  { Para = convert_figure_paragraph },
  { RawInline = convert_raw_inline, RawBlock = convert_raw_block, Para = clean_orphan_figure_commands },
}

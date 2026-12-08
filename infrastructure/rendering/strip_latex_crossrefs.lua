-- Remove authored cross-reference labels when pandoc-crossref is unavailable.
-- The image converter still renders figures, but must not expose unresolved
-- sec:/fig:/tbl:/eq:/lst: fragments as HTML anchors.

_G.template_no_crossref = true

local label_pattern = "\\label%s*{(sec|fig|tbl|eq|lst):[%w_.:%-]+}"

local function strip_labels(text)
  return text:gsub(label_pattern, "")
end

function Pandoc(doc)
  return doc:walk({
    RawInline = function(inline)
      if inline.format == "tex" or inline.format == "latex" then
        inline.text = strip_labels(inline.text)
      end
      return inline
    end,
    RawBlock = function(block)
      if block.format == "tex" or block.format == "latex" then
        block.text = strip_labels(block.text)
      elseif block.format == "html" then
        block.text = block.text:gsub('(<figure) id="fig:[%w_.:%-]+"', "%1")
      end
      return block
    end,
  })
end

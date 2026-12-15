# tokweb — webpage HTML -> clean markdown

Agents fetch pages and then pay tokens for nav, scripts, styles
and markup soup. `tokweb` strips it to the content. Written in
Tok (`web.tok`), tenth tok-tool. It does not fetch URLs — the
agent fetches, tokweb strips (stdin or file), so no network code
and no surprises.

```sh
curl -s https://example.com/article | tokweb
tokweb page.html [--no-header] [--json]
```

## What it does

- Drops `script/style/head/nav/header/footer/aside/form/svg/
  iframe/noscript/button/select/textarea` and HTML comments.
- Keeps headings (`#`…`######`), paragraphs, links
  (`[text](href)`), lists (`- item`), `pre` code fences, inline
  `code`, **bold**, *italic*, blockquotes, image alt text
  (`[img: alt]`), table cells pipe-joined per row.
- Decodes entities (`&amp; &lt; &gt; &quot; &apos; &nbsp;`
  `&#NN;`), collapses whitespace outside `pre`, at most one
  blank line between blocks.
- Header reports the saving: `# tokweb: BYTES -> BYTES,
  tokens~ BEFORE -> AFTER (saved N%)` (lexical token estimate,
  same estimator family as tokpack). `--json` returns the same
  numbers plus the markdown as a field.

## Measured (honest)

- Synthetic article page (60-item nav, 300 CSS rules, 2,000-term
  script, 40 paragraphs): 24,348 -> 3,126 bytes, tokens~
  9,813 -> 523, **saved 94%**.
- Small hand-written page with header/footer/script:
  tokens~ 148 -> 27, **saved 81%**.
- App-shell pages (JS-rendered, content not in HTML) collapse to
  almost nothing — that is the truth about the HTML, not a bug;
  tokweb is not a browser and runs no JavaScript.

Limits: no JS/layout, tables flatten, nested links and badly
malformed HTML get best-effort recovery, ordered lists render
as `-` items, entities beyond the common set pass through.

## Credit

Webpage->markdown as a token saver, from the r/AI_Agents thread
["Best tools to save on token cost / usage in 2026?"](https://www.reddit.com/r/AI_Agents/s/WfEQnntexh)
(u/cactus12333 / the Web Speed idea; their ~90% claim, our
measured numbers above). Same thread as tokloop's stopping rule.

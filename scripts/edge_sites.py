"""Small sites that pin contract corners the oracle's own corpus does not reach.

`edge_sites()` maps a site name to its files, relative to `content/`. Every
site builds with EDGE_LAYOUT. Many are invalid on purpose: the runner compares
the oracle's diagnostics, not an expectation written here.
"""

EDGE_LAYOUT = (b"<html><head><title>{{title}}</title></head><body>{{nav}}"
               b"<main>{{content}}</main>{{toc}}</body></html>\n")
TITLE = "---\ntitle: T\n---\n"
ASIDE = '\n\n<Aside kind="tip">\nnote\n</Aside>\n\n'

COMPONENTS = """# Hi

A
<Aside>
x **b**
</Aside>
tail

<Aside type="danger" id="a-1">

- l
- m

</Aside>\x20\x20
<Aside kind = "info"></Aside>

  </Aside>

<Details summary="S <&> 'q'" id="d" open="true">
## In

| a | b |
|---|---|
| 1 | 2 |
</Details>
`<Aside>` ``<Foo`>``

```
<Aside kind="bad">
```
~~~
<Foo>
~~~
"""

COMPONENT_ERRORS = {
    "bad-kind": '<Aside kind="x">\na\n</Aside>\n',
    "duplicate-attribute": '<Aside kind="tip" kind="tip">\na\n</Aside>',
    "unknown-attribute": '<Aside foo="1">\n</Aside>',
    "unquoted-attribute": "<Aside kind=tip>\n</Aside>",
    "unterminated-attribute": '<Aside kind="tip>\n</Aside>',
    "bad-id": '<Aside id="-a">\n</Aside>',
    "missing-summary": "<Details>\n</Details>",
    "empty-summary": '<Details summary="">\n</Details>',
    "bad-open": '<Details summary="a" open="yes">\n</Details>',
    "unclosed-aside": "<Aside>\nno close\n",
    "unclosed-details": '<Details summary="q">\nno close\n',
    "nested": "<Aside>\n<Aside>\n</Aside>\n</Aside>\n",
    "cross-nested": "<Aside>\n</Details>\n</Aside>\n",
    "unregistered": 'text <Figure src="a"> x\n\n  <Foo\n<Bar_x/>\n<Baz.q>\n',
    "unclosed-code": "a `unclosed <Foo>\n```\n<Bar>\n```\n<Zed>",
    "code-across-tag": '<Details summary="a`b"> `x\n</Details>\n`',
    "stray-close": "</Aside>\n\n<Aside >\n mid </Aside>\n\t</Aside>\r\nx\n",
}

FOOTNOTES = [
    "A[^1]." + ASIDE + "[^1]: body **x**\n",
    "[^1]: body\n" + ASIDE + "A[^1].\n",
    "P." + ASIDE + "[^1]: orphan\n",
    "A[^1] [^2] `[^3]`\n" + ASIDE + "[^1]: one\n    more\n\n[^2]: two [^3]\n[^3]: three\n\nend\n\n\n",
    "A[^1]\n\n[^2]: moved\n\n\n" + ASIDE + "\n\n\nB[^2][^2]\n\n[^1]: also\n" + ASIDE + "C[^1]\n",
    "<Aside>\nin[^1]\n</Aside>\n\n[^1]: x\n",
    "A[^n]" + ASIDE + "```\n[^n]: no\n```\n[^n]: yes\n  cont\n\tcont2\n~~~\nx\n~~~\n",
    "one[^b] two[^a] one[^b]\n\n[^a]: A see[^c]\n[^b]: B\n\n    - li\n\n[^c]: C [^b]\n[^zz]: unused\n",
]

IMAGES = {
    "missing": "![a](x.png)",
    "absolute": "![a](/x.png)",
    "parent": "![a](../x.png)",
    "drive": "![a](C:x)",
    "missing-in-tree": "![a](p.assets/no.png)",
    "empty-segment": "![a](p.assets//a.png)",
    "backslash": "![a](a\\b)",
    "data-svg": "![a](data:image/svg+xml,x)",
    "titled": 'l1\n\nx ![a](q/x.png "t")',
    "angle-space": "![a](<a b.png>)",
    "bare-space": "![a](p.assets/a b.png)",
    "empty": "![a]()",
    "unclosed": "![a](x.png",
    "in-link": "[![a](x.png)](y)",
    "in-aside": "<Aside>\n![a](x.png)\n</Aside>",
    "in-include": "{{include i.txt}}",
}

LINK_PAGE = """# Page

## Part

[missing](nope.html) [ok](b.html) [part](b.html#part) [gone](b.html#gone) [self](#part) [lost](#lost)
[query](b.html?x=1#part) [folder](sub/) [dot](./b.html) [up](../../out.html) [root](/b.html) [bare](?q)
[mail](mailto:a@b.c) [proto](//e.com/x) [empty]() [double](%252e%252e/%252e%252e/x.html) [bad](b%zz.html)
[back](sub\\\\deep.html) [encoded](b.html#%70art) [bad-fragment](b.html#%zz) [markdown](b.html.md)
[asset](a.assets/f.txt) [asset-hash](a.assets/f.txt#x) [dots](sub/..) [amp](b.html?a&b#x&amp;y)

<a href="nope2.html" href="b.html" src='gone.png'>x</a> <a href=b.html#part>u</a> <a href>v</a>
<p id="x&amp;y">p</p> <p id="dup">1</p> <p id="dup">2</p> <p id="">3</p> <A HREF="NOPE.html">z</A>

<pre><a href="in-pre.html" id="in-pre">x</a></pre>

<script>
var a = '<a href="in-script.html">';
</script>

<!-- <a href="in-comment.html"> -->

<a href="b.html#x&amp;y">y</a> <a href="#in-pre">p</a> <a href="&#104;ttps://e.com/">entity</a>
<img src="i&amp;j.png"> <a href="%2e%2e/x">enc</a> <a href="%ZZ">bad</a> <a href="a.html#">hash</a>
"""

# Links the audit does not follow but the publication proof still reports.
PROOF_PAGE = """# Page

## Part

`x` <code><a href="nope.html">a</a> <a href="../../up.html">b</a> <a id="in-code" href="b.html#gone">c</a>
<a href="b%zz.html">d</a></code> [bad-fragment](b.html#%zz) [ok](b.html#part) [query](b.html?%q) [self](#part) [lost](#lost)
[encoded](b.html#%70art) [entity](b.html#x&amp;y) <a href="b.html#x&#38;y">e</a> <a href="#in-code">f</a>

<p id="dup">1</p> <p id="a&amp;b">2</p> <p id="a&b">3</p> <a href="#a&amp;b" id="part">4</a>

<code><a href="gone.md#x">m</a> <img src="gone.png" id="dup"> <a href="b.html#a" href="nope3.html">z</a></code>
"""

BASES = {
    "external": '<base href="https://e.com/">',
    "folder": '<base href="/sub/">',
    "page": '<base href="sub/deep.html">',
    "escaping": '<base href="../../../x/">',
    "empty": '<base href="">',
    "twice": '<base target="_top"><base href="sub/"><base href="https://e.com/">',
    "after-links": '<a href="gone.html" id="early">x</a><base href="https://e.com/"><a href="gone2.html">',
}

MALFORMED_HTML = {
    "attribute": 'text\n\n<div title="open\n',
    "comment": "text\n\n<!-- open\n",
    "tag": "text\n\n<div open\n",
    "raw-text": "text\n\n<script>\nopen\n",
    "pre": "text\n\n<pre>\nopen\n",
    "heading-in-pre": "<pre>\n<h2 id=\"q\">Q</h2>\n</pre>\n\n## R\n",
}

LINK_LAYOUT = (b'<html><head>BASE<title>{{title}}</title></head><body id="dup"><a href="theme-gone.html">t</a>\n'
               b"<main data-boris-search-root>{{content}}</main>\n"
               b'<a href="../up.html" id="x">u</a><i id="x"></i></body></html>\n')

DOC_LINKS = ("[a](guide.md) [b](guide.md#top) [c](guides/install.md) [d](missing.md) [e](/guide.md) "
             "[f](guide.md?x=1) [g](GUIDE.md) [h](guide.mdx) [i](../guide.md) [j](https://e.com/guide.md)\n")


DOC_LINK_FORMS = r"""[a](guide.md) [b](nested/install.md#x) [c](./guide.md?q=1) [d](/nested/index.md) [e](<guide.md>) [f](guide.md "t") ![i](https://e.com/x.md)
[g](../guide.md) [h](https://x.com/guide.md) [j](//guide.md) [k](a%2e%2e/guide.md) [m](missing.md) [n](x.mdx) [o](renamed.md) [p](<renamed.md>)
[multi
line](guide.md) [`[[x]]`](guide.md) [ref][r] <guide.md> `[c](guide.md)`

[r]: guide.md

    [code](guide.md)

```
[code](guide.md)
```

<Aside>
[z](guide.md) in aside[^q]
</Aside>

[^q]: note [y](nested/install.md)

- [li](guide.md)

> [q](guide.md)

| [t](guide.md) |
|---|
| [u](guide.md) |

{{include inc.txt}} [post](guide.md)
[la {{include tiny.txt}} bel](guide.md)
"""


def edge_layouts():
    """Layouts for the sites that need something other than EDGE_LAYOUT."""
    layouts = {"links-marked-root": LINK_LAYOUT.replace(b"BASE", b"")}
    layouts["proof-links-marked-root"] = (
        b'<html><body><i id="dup"></i><i id="t"></i><code><a href="theme-gone.html">t</a></code>'
        b'<main data-boris-search-root>{{content}}</main><i id="t"></i></body></html>\n')
    for name, base in BASES.items():
        layouts["links-base-" + name] = LINK_LAYOUT.replace(b"BASE", base.encode())
    for name in MALFORMED_HTML:
        layouts["html-malformed-" + name] = b"<main data-boris-search-root>{{content}}</main>\n"
    layouts["search-two-roots"] = b"<main data-boris-search-root>{{content}}</main><main data-boris-search-root></main>\n"
    return layouts


def edge_sites():
    sites = {"components": {"index.md": TITLE + COMPONENTS}}
    for name, body in COMPONENT_ERRORS.items():
        other = "# B\n<Nope>\n" if name == "unregistered" else "# B\n"
        sites["component-" + name] = {"index.md": TITLE + "\n" + body, "b.md": other}
    sites["component-in-include"] = {"index.md": "# A\n\n{{include p.inc}}\n", "p.inc": "x\n<Foo>\n"}
    sites["component-in-harvest"] = {"index.md": "# A\n\n[[b#q]]\n",
                                     "b.md": "# Q\n\n{{include p.inc}}\n", "p.inc": "x\n<Foo>\n"}
    sites["component-heading"] = {
        "index.md": "[[b#in]] [[b#raw]]\n",
        "b.md": '# B\n<Aside>\n## In\n<h2 id="raw">r</h2>\n</Aside>\n'}
    for name in ("a", "z"):
        sites["fragment-before-image-" + name] = {
            name + ".md": "![x](nope.png)\n", "index.md": "[[b#zz]]\n", "b.md": "# B\n"}
    for index, body in enumerate(FOOTNOTES):
        sites["footnotes-%d" % index] = {"index.md": TITLE + body}
    sites["images"] = {
        "p.md": TITLE + '![a](p.assets/a.png) ![b](./p.assets/s/b.png "t") ![c](<p.assets/a.png>)\n\n'
                "    ![no](zzz.png)\n\n- x\n\n    ![d](p.assets/a.png)\n\n"
                "`![q](zz)` ![h](https://e.com/a.png) ![d](data:image/png;base64,AA) ![r][r]\n\n"
                "[r]: p.assets/a.png\n",
        "p.assets/a.png": "x", "p.assets/s/b.png": "y", "index.md": "# I\n",
        "sub/q.md": "![a](q.assets/z.png)", "sub/q.assets/z.png": "z"}
    for name, body in IMAGES.items():
        sites["image-" + name] = {"p.md": TITLE + body + "\n", "p.assets/a.png": "x",
                                  "index.md": "# I\n", "i.txt": "a\n\n![z](w.png)\n"}
    sites["asset-bad-name"] = {"index.md": "# Hi\n", "index.assets/a\nb.png": "x"}
    sites["asset-page-suffix"] = {"index.md": "# Hi\n", "index.assets/p.HTML": "x", "index.assets/p.md": "# P\n"}
    sites["asset-renamed-page"] = {"index.md": "# Hi\n", "index.assets/.x": "x", "stray.png": "x",
                                   "foo.md": "---\nid: other\n---\n# o\n", "foo.assets/n/z.txt": "z"}
    sites["asset-not-a-directory"] = {"index.md": "# Hi\n", "index.assets": "x"}
    sites["asset-unsafe-svg"] = {"index.md": "# Hi\n", "index.assets/a.svg": "<svg onload=\"x\"/>\n"}
    targets = {"b.md": "# B\n\n## Part\n", "sub/index.md": "# S\n", "sub/deep.md": "# D\n\n[b](../b.html)\n"}
    for name in ["links", "links-marked-root"] + ["links-base-" + base for base in BASES]:
        sites[name] = {"a.md": LINK_PAGE, "a.assets/f.txt": "f", **targets}
    for name in ("proof-links", "proof-links-marked-root"):
        sites[name] = {"a.md": PROOF_PAGE, "a.assets/f.txt": "f", **targets}
    sites["links-fragments-only"] = {"a.md": "# A\n\n[x](#no) [y](b.html#no) [z](b.html)\n", **targets}
    for name, body in MALFORMED_HTML.items():
        sites["html-malformed-" + name] = {"index.md": "# I\n\n" + body, "b.md": "# B\n\n[i](index.html#x)\n"}
    sites["search-two-roots"] = {"index.md": "# A\n"}
    sites["doc-links"] = {"index.md": TITLE + DOC_LINKS, "guide.md": "# G\n", "guides/install.md": "# I\n"}
    targets = {"guide.md": "# G\n", "nested/install.md": "# I\n", "nested/index.md": "# NI\n", "x.mdx": "# X\n",
               "renamed.md": "---\nid: other/na(me\n---\nr\n"}
    sites["doc-link-forms"] = {"index.md": TITLE + DOC_LINK_FORMS, "inc.txt": "[inc](guide.md)", "tiny.txt": "tiny",
                               **targets}
    sites["doc-links-nested"] = {"nested/page.md": "[u](../guide.md) [i](install.md) [w](/guide.md) [[guide]]\n",
                                 "nested/install.md": "# N\n", "guide.md": "# G\n", "index.md": "# I\n"}
    return {name: [(path, text.encode()) for path, text in files.items()]
            for name, files in sites.items()}

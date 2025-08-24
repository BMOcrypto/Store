#!/usr/bin/env python3
import os, csv, re, json, sys, datetime, pathlib, html, yaml

def render(tpl, ctx):
    out = []
    tokens = re.split(r"(\{\%.*?\%\}|\{\{.*?\}\})", tpl, flags=re.S)
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok.startswith("{%"):
            stmt = tok[2:-2].strip()
            if stmt.startswith("for "):
                _, var, _, expr = stmt.split(None, 3)
                j = i+1; block = []; depth = 1
                while j < len(tokens):
                    t = tokens[j]
                    if t.startswith("{%"):
                        s = t[2:-2].strip()
                        if s.startswith("for "): depth += 1
                        if s == "endfor": depth -= 1
                        if depth == 0: break
                    block.append(t); j += 1
                seq = eval_expr(expr, ctx)
                for val in seq:
                    ctx[var] = val
                    out.append(render("".join(block), ctx.copy()))
                i = j
            elif stmt == "endfor":
                pass
        elif tok.startswith("{{"):
            expr = tok[2:-2].strip()
            val = eval_expr(expr, ctx)
            out.append(str(val))
        else:
            out.append(tok)
        i += 1
    return "".join(out)

def eval_expr(expr, ctx):
    if expr in ctx: return ctx[expr]
    if expr.endswith("|safe"): expr = expr[:-5]
    # dotted path
    cur = ctx
    for part in expr.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return ""
    return cur

def md_to_html(md):
    lines = md.splitlines()
    html_lines = []
    in_ul = False
    in_code = False
    for line in lines:
        if line.startswith("```"):
            in_code = not in_code
            html_lines.append("<pre><code>" if in_code else "</code></pre>")
            continue
        if in_code:
            html_lines.append(html.escape(line)); continue
        if line.startswith("## "): html_lines.append(f"<h2>{html.escape(line[3:])}</h2>"); continue
        if line.startswith("# "): html_lines.append(f"<h1>{html.escape(line[2:])}</h1>"); continue
        if line.startswith("- "):
            if not in_ul: html_lines.append("<ul>"); in_ul=True
            html_lines.append(f"<li>{html.escape(line[2:])}</li>"); continue
        else:
            if in_ul: html_lines.append("</ul>"); in_ul=False
        if line.strip() == "": html_lines.append("")
        else: html_lines.append(f"<p>{html.escape(line)}</p>")
    if in_ul: html_lines.append("</ul>")
    return "\n".join(html_lines)

def load_yaml(path):
    with open(path, "r") as f:
        import yaml as _yaml
        return _yaml.safe_load(f)

def read_csv(path):
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        r = csv.DictReader(f)
        for row in r:
            rows.append(row)
    return rows

def slugify(s):
    import re as _re
    return _re.sub(r'[^a-z0-9]+','-', s.lower()).strip('-')

def now_date():
    return datetime.date.today()

def parse_date(s):
    return datetime.datetime.strptime(s, "%Y-%m-%d").date()

def load_template(name):
    with open(os.path.join("templates", name), "r", encoding="utf-8") as f:
        return f.read()

def write_out(path, content):
    path = os.path.join("out", path.lstrip("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)

def rfc822(dt):
    return datetime.datetime(dt.year, dt.month, dt.day).strftime("%a, %d %b %Y 00:00:00 +0000")

def main():
    site = load_yaml("data/store.yml")
    products = read_csv("data/products.csv")
    posts = read_csv("data/posts.csv")
    today = now_date()

    pub_products = []
    for p in products:
        p["slug"] = slugify(p.get("sku","") + "-" + p.get("title",""))
        p["tags"] = [t.strip() for t in (p.get("tags","").split(",")) if t.strip()]
        try:
            p["price"] = "{:.2f}".format(float(p.get("price","0")))
        except Exception:
            p["price"] = "0.00"
        pd = parse_date(p.get("publish_date","1970-01-01"))
        if p.get("status","active") == "active" and pd <= today:
            pub_products.append(p)

    pub_posts = []
    for a in posts:
        if not a.get("slug"): a["slug"] = slugify(a.get("title",""))
        a["tags"] = [t.strip() for t in (a.get("tags","").split(",")) if t.strip()]
        ad = parse_date(a.get("publish_date","1970-01-01"))
        if a.get("status","active") == "active" and ad <= today:
            a["date"] = str(ad)
            a["rfc822"] = rfc822(ad)
            a["body_html"] = md_to_html(a.get("body_markdown",""))
            pub_posts.append(a)

    jsonld = json.dumps({
        "@context": "https://schema.org",
        "@type": "Store",
        "name": site["site_name"],
        "url": site["site_url"],
        "description": site["description"]
    })

    base = load_template("base.html")
    ctx = {"site": site, "year": datetime.date.today().year, "jsonld": jsonld}

    index_tpl = load_template("index.html")
    home_html = render(base, {
        **ctx,
        "page_title": "Home",
        "meta_description": site["description"],
        "canonical": site["site_url"],
        "content": render(index_tpl, {"site": site, "products": pub_products[:12], "posts": pub_posts[:6]})
    })
    write_out("index.html", home_html)

    prod_index_tpl = load_template("products_index.html")
    prod_index_html = render(base, {
        **ctx,
        "page_title": "Products",
        "meta_description": "Browse products",
        "canonical": f"{site['site_url']}/products/index.html",
        "content": render(prod_index_tpl, {"site": site, "products": pub_products})
    })
    write_out("products/index.html", prod_index_html)

    prod_tpl = load_template("product.html")
    for p in pub_products:
        page = render(base, {
            **ctx,
            "page_title": p["title"],
            "meta_description": p["description"],
            "canonical": f"{site['site_url']}/products/{p['slug']}.html",
            "content": render(prod_tpl, {"site": site, "product": p})
        })
        write_out(f"products/{p['slug']}.html", page)

    blog_index_tpl = load_template("blog_index.html")
    blog_index_html = render(base, {
        **ctx,
        "page_title": "Blog",
        "meta_description": "News and updates",
        "canonical": f"{site['site_url']}/blog/index.html",
        "content": render(blog_index_tpl, {"site": site, "posts": pub_posts})
    })
    write_out("blog/index.html", blog_index_html)

    post_tpl = load_template("post.html")
    for a in pub_posts:
        page = render(base, {
            **ctx,
            "page_title": a["title"],
            "meta_description": a["summary"],
            "canonical": f"{site['site_url']}/blog/{a['slug']}.html",
            "content": render(post_tpl, {"site": site, "post": a})
        })
        write_out(f"blog/{a['slug']}.html", page)

    rss_tpl = load_template("rss.xml")
    rss_out = render(rss_tpl, {"site": site, "posts": pub_posts})
    write_out("rss.xml", rss_out)

    urls = [f"{site['site_url']}/", f"{site['site_url']}/products/index.html", f"{site['site_url']}/blog/index.html"]
    urls += [f"{site['site_url']}/products/{p['slug']}.html" for p in pub_products]
    urls += [f"{site['site_url']}/blog/{a['slug']}.html" for a in pub_posts]
    sm_tpl = load_template("sitemap.xml")
    sm_out = render(sm_tpl, {"urls": urls})
    write_out("sitemap.xml", sm_out)

    print("Build complete. See /out.")

if __name__ == "__main__":
    try:
        import yaml  # ensure pyyaml present in CI
    except Exception:
        print("Please: pip install pyyaml")
    main()

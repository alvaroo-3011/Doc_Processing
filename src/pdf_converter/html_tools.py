"""Inert, portable HTML only. PDF text and upstream markup are untrusted data."""

import re


ALLOWED = {"p", "br", "b", "strong", "i", "em", "u", "sub", "sup", "s", "code",
           "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "blockquote",
           "table", "thead", "tbody", "tfoot", "tr", "th", "td", "a", "span"}


def soup(html):
    from bs4 import BeautifulSoup
    return BeautifulSoup(html or "", "html.parser")


def clean_html(html: str) -> str:
    parsed = soup(html)
    from bs4 import Comment
    for comment in parsed.find_all(string=lambda value: isinstance(value, Comment)):
        comment.extract()
    for tag in list(parsed.find_all(True)):
        if tag.parent is None:
            continue
        if tag.name in ("script", "style", "iframe", "object", "embed", "content-ref"):
            tag.decompose()
        elif tag.name not in ALLOWED:
            tag.unwrap()
        else:
            attrs = {}
            anchor = str(tag.get("id", ""))
            if re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,199}", anchor):
                attrs["id"] = anchor
            if tag.name in ("td", "th"):
                for key in ("rowspan", "colspan"):
                    if re.fullmatch(r"[1-9]\d{0,3}", str(tag.get(key, ""))):
                        attrs[key] = tag[key]
            if tag.name == "a":
                href = str(tag.get("href", ""))
                if re.match(r"^(?:https?://|mailto:|#[A-Za-z0-9_-]+$)", href, re.I):
                    attrs["href"] = href
            tag.attrs = attrs
    return str(parsed)


def text_of(html: str) -> str:
    return soup(html).get_text(" ", strip=True)


def compact(text: str) -> str:
    return " ".join(text.split())


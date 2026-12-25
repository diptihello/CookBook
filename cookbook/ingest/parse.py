from __future__ import annotations

import html
import json
import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from cookbook.models import Recipe

_LD_JSON = re.compile(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.S | re.I)
_DURATION = re.compile(r"^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?)?$")


def parse_recipe(page_html: str, url: str) -> Recipe | None:
    """Build a Recipe from the page's schema.org JSON-LD, or None if unusable."""
    node = _find_recipe_node(page_html)
    if node is None:
        return None
    title = _clean(node.get("name"))
    ingredients = [t for t in (_clean(i) for i in _as_list(node.get("recipeIngredient"))) if t]
    steps = _flatten_steps(node.get("recipeInstructions"))
    if not title or not ingredients or not steps:
        return None

    servings = _servings(node.get("recipeYield"))
    return Recipe(
        id=_slug(url),
        title=title,
        source_url=url,
        servings=servings,
        preconditions=_preconditions(node, servings),
        ingredients=ingredients,
        steps=steps,
        tips=[],
    )


def _find_recipe_node(page_html: str) -> dict | None:
    for raw in _LD_JSON.findall(page_html):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        for node in _walk(data):
            kind = node.get("@type")
            kinds = kind if isinstance(kind, list) else [kind]
            if "Recipe" in kinds:
                return node
    return None


def _walk(data):
    if isinstance(data, list):
        for item in data:
            yield from _walk(item)
    elif isinstance(data, dict):
        yield data
        if "@graph" in data:
            yield from _walk(data["@graph"])


def _as_list(value) -> list:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _clean(value) -> str:
    if not isinstance(value, str):
        return ""
    text = html.unescape(value)
    if "<" in text:
        text = BeautifulSoup(text, "html.parser").get_text(" ")
    return re.sub(r"\s+", " ", text).strip()


def _flatten_steps(instructions) -> list[str]:
    steps: list[str] = []
    for item in _as_list(instructions):
        if isinstance(item, str):
            text = _clean(item)
            if text:
                steps.append(text)
        elif isinstance(item, dict):
            if "itemListElement" in item:
                steps.extend(_flatten_steps(item["itemListElement"]))
            else:
                text = _clean(item.get("text") or item.get("name"))
                if text:
                    steps.append(text)
    return steps


def _servings(value) -> str | None:
    for item in _as_list(value):
        text = _clean(str(item))
        if text:
            return text
    return None


def _duration_text(iso) -> str | None:
    if not isinstance(iso, str):
        return None
    match = _DURATION.match(iso.strip())
    if not match:
        return None
    days, hours, minutes = (int(g) if g else 0 for g in match.groups())
    hours += days * 24
    parts = []
    if hours:
        parts.append(f"{hours} hour" + ("s" if hours != 1 else ""))
    if minutes:
        parts.append(f"{minutes} minute" + ("s" if minutes != 1 else ""))
    return " ".join(parts) or None


def _preconditions(node: dict, servings: str | None) -> list[str]:
    lines = []
    for label, key in (("Prep time", "prepTime"), ("Cook time", "cookTime"), ("Total time", "totalTime")):
        text = _duration_text(node.get(key))
        if text:
            lines.append(f"{label}: {text}")
    if servings:
        lines.append(f"Serves: {servings}")
    tools = []
    for tool in _as_list(node.get("tool")):
        name = _clean(tool.get("name") if isinstance(tool, dict) else tool)
        if name:
            tools.append(name)
    if tools:
        lines.append("Tools: " + ", ".join(tools))
    return lines


def _slug(url: str) -> str:
    path = urlparse(url).path.strip("/")
    return re.sub(r"[^a-z0-9]+", "-", path.lower()).strip("-") or "recipe"


def recipe_id_for_url(url: str) -> str:
    """The id a recipe gets from its page URL (used to link targets to stored recipes)."""
    return _slug(url)

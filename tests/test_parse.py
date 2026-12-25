import json
from pathlib import Path

import pytest

from cookbook.ingest.parse import parse_recipe

FIXTURES = Path(__file__).parent / "fixtures"
CASES = [
    ("indianhealthyrecipes_jeera_rice.html", "https://www.indianhealthyrecipes.com/jeera-rice-recipe/"),
    ("madhura_aloo_paratha.html", "https://madhurasrecipe.com/breads/aloo-paratha"),
    ("vegrecipes_arhar_dal.html", "https://www.vegrecipesofindia.com/arhar-dal-fry-recipe/"),
]


def _page(recipe_ld: dict | list) -> str:
    return (
        '<html><head><script type="application/ld+json">'
        + json.dumps(recipe_ld)
        + "</script></head><body></body></html>"
    )


@pytest.mark.parametrize("fixture,url", CASES)
def test_parse_each_fixture_has_ingredients_and_steps(fixture, url):
    html = (FIXTURES / fixture).read_text(encoding="utf-8")
    recipe = parse_recipe(html, url)
    assert recipe is not None
    assert recipe.title
    assert len(recipe.ingredients) > 0
    assert len(recipe.steps) > 0
    assert recipe.source_url == url
    assert recipe.preconditions  # all three pages give times
    assert all("�" not in t for t in recipe.ingredients + recipe.steps)


def test_parse_page_without_recipe_returns_none():
    assert parse_recipe("<html><body><p>No recipe here</p></body></html>", "https://x/y") is None


def test_parse_recipe_with_no_steps_returns_none():
    ld = {"@type": "Recipe", "name": "X", "recipeIngredient": ["a"], "recipeInstructions": []}
    assert parse_recipe(_page(ld), "https://x/y") is None


def test_parse_handles_howto_steps_and_graph_wrapper():
    ld = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "WebSite", "name": "Site"},
            {
                "@type": ["Recipe"],
                "name": "Test &amp; Dish",
                "recipeIngredient": ["1 cup rice", "2 cups water"],
                "recipeInstructions": [
                    {
                        "@type": "HowToSection",
                        "name": "Preparation",
                        "itemListElement": [{"@type": "HowToStep", "text": "Rinse the rice."}],
                    },
                    {"@type": "HowToStep", "text": "Boil <b>the</b> rice."},
                    "Serve hot.",
                ],
            },
        ],
    }
    recipe = parse_recipe(_page(ld), "https://example.com/some/dish/")
    assert recipe is not None
    assert recipe.title == "Test & Dish"
    assert recipe.steps == ["Rinse the rice.", "Boil the rice.", "Serve hot."]
    assert recipe.id == "some-dish"


def test_parse_builds_preconditions_from_times_servings_and_tools():
    ld = {
        "@type": "Recipe",
        "name": "Dal",
        "prepTime": "PT10M",
        "cookTime": "PT1H30M",
        "totalTime": "PT1H40M",
        "recipeYield": ["4", "4 servings"],
        "tool": [{"@type": "HowToTool", "name": "Pressure cooker"}],
        "recipeIngredient": ["1 cup dal"],
        "recipeInstructions": ["Cook it."],
    }
    recipe = parse_recipe(_page(ld), "https://x/dal")
    assert recipe.preconditions == [
        "Prep time: 10 minutes",
        "Cook time: 1 hour 30 minutes",
        "Total time: 1 hour 40 minutes",
        "Serves: 4",
        "Tools: Pressure cooker",
    ]
    assert recipe.servings == "4"


def test_parse_page_with_no_times_has_empty_preconditions():
    ld = {"@type": "Recipe", "name": "X", "recipeIngredient": ["a"], "recipeInstructions": ["b"]}
    assert parse_recipe(_page(ld), "https://x/y").preconditions == []

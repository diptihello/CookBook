from __future__ import annotations

from dataclasses import dataclass, field

APPROVED_HOSTS = {
    "madhurasrecipe.com",
    "www.indianhealthyrecipes.com",
    "www.vegrecipesofindia.com",
}


@dataclass
class TargetRecipe:
    name: str
    url: str
    aliases: list[str] = field(default_factory=list)
    # Lines copied by hand from the page's own text (for example "Soak the dal for 30 minutes").
    # Never invented.
    extra_preconditions: list[str] = field(default_factory=list)


TARGET_RECIPES: list[TargetRecipe] = [
    TargetRecipe("Rice", "https://www.indianhealthyrecipes.com/basmati-rice/", ["plain rice", "steamed rice", "basmati rice"]),
    TargetRecipe("Tur Dal Fry", "https://www.vegrecipesofindia.com/arhar-dal-fry-recipe/", ["tur dal", "toor dal", "arhar dal"]),
    TargetRecipe("Paneer Paratha", "https://www.vegrecipesofindia.com/paneer-paratha-punjabi-paneer-paratha/", ["stuffed paneer paratha"]),
    TargetRecipe("Aloo Sabji", "https://madhurasrecipe.com/veg/dry-aloo-sabzi", ["aloo sabzi", "potato sabji", "dry aloo sabzi"]),
    TargetRecipe("Bhindi Sabji", "https://madhurasrecipe.com/veg-sabzi/bhindi-fry", ["bhindi fry", "bhindi", "okra", "ladies finger", "bhendi"]),
    TargetRecipe("Gajar Halwa", "https://www.indianhealthyrecipes.com/carrot-halwa-recipe-gajar-ka-halwa-recipe/", ["gajjar halwa", "carrot halwa", "gajar ka halwa", "gajar ka halva", "gajar halva"]),
    TargetRecipe("Shankarpali", "https://madhurasrecipe.com/snacks/shankarpali", ["shankar pali", "shankarpali", "shankarpale", "shakkar para", "shakarpara", "shakar para"]),
    TargetRecipe("Aloo Paratha", "https://madhurasrecipe.com/breads/aloo-paratha", ["potato paratha"],
                 extra_preconditions=["Boil and mash 2 potatoes before you start (the ingredient list says \"2 Potatoes boiled and mashed\")."]),
    TargetRecipe("Dal Tadka", "https://www.indianhealthyrecipes.com/dal-tadka/", ["tadka dal", "dal tadka fry", "dal tarka", "tarka dal"]),
    TargetRecipe("Jeera Rice", "https://www.indianhealthyrecipes.com/jeera-rice-recipe/", ["cumin rice", "jira rice", "zeera rice", "jeera chawal"],
                 extra_preconditions=["Rinse rice thrice and soak it in 3 cups water for 20 mins. Later drain to a colander."]),
]

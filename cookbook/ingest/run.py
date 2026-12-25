from __future__ import annotations

import argparse
import logging
import sys

from cookbook.config import DATA_DIR
from cookbook.ingest.chunk import chunk_recipe
from cookbook.ingest.fetch import PoliteFetcher
from cookbook.ingest.parse import parse_recipe
from cookbook.ingest.store import RecipeStore
from cookbook.ingest.targets import TARGET_RECIPES

log = logging.getLogger("ingest")


def ingest(store: RecipeStore, fetcher: PoliteFetcher) -> tuple[list[str], list[tuple[str, str]]]:
    stored: list[str] = []
    failed: list[tuple[str, str]] = []
    for target in TARGET_RECIPES:
        page = fetcher.get(target.url)
        if page is None:
            failed.append((target.name, "could not fetch (blocked or error)"))
            continue
        recipe = parse_recipe(page, target.url)
        if recipe is None:
            failed.append((target.name, "no usable recipe found on page"))
            continue
        if len(recipe.steps) < 3 or len(recipe.ingredients) < 3:
            log.warning("%s looks thin (%d ingredients, %d steps): check it by hand", target.name, len(recipe.ingredients), len(recipe.steps))
        recipe.preconditions.extend(target.extra_preconditions)
        store.add(recipe, chunk_recipe(recipe))
        stored.append(target.name)
    return stored, failed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch and store the target recipes.")
    parser.add_argument("--data-dir", default=DATA_DIR)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    store = RecipeStore(args.data_dir)
    stored, failed = ingest(store, PoliteFetcher())
    print(f"Stored {len(stored)} of {len(TARGET_RECIPES)} recipes: {', '.join(stored)}")
    for name, reason in failed:
        print(f"FAILED {name}: {reason}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())

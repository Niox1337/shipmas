"""Offline checks for the data layer. Run with: uv run python -m unittest discover -s tests"""

import asyncio
import os
import unittest
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

from blind_bite import bot, places
from blind_bite.dishes import ALIASES, CUISINES, canonical
from blind_bite.recommend import allowed, choose, new_prefs
from blind_bite.understand import ALLERGENS

UTC = ZoneInfo("UTC")
LONDON = (51.5074, -0.1278)
ANIMAL_ALLERGENS = {"dairy", "egg", "fish", "shellfish"}


def at(hour: int, minute: int = 0) -> datetime:
    """A winter Friday in London, where local time equals UTC."""
    return datetime(2026, 12, 18, hour, minute, tzinfo=UTC)


def place(name="Test Place", cuisines=("turkish",), walk=5.0, open_=True, halal=None) -> dict:
    return {
        "name": name,
        "cuisines": list(cuisines),
        "lat": 51.51,
        "lon": -0.12,
        "walk_minutes": walk,
        "address": "1 Test Road, W1",
        "open": open_,
        "halal": halal,
    }


class DishData(unittest.TestCase):
    def test_every_dish_is_consistent(self):
        seen = {}
        for cuisine, dishes in CUISINES.items():
            for dish in dishes:
                with self.subTest(dish=dish.name):
                    self.assertLessEqual(dish.allergens, ALLERGENS)
                    self.assertIn(dish.price, (1, 2, 3))
                    self.assertNotIn(dish.name, seen, f"also in {seen.get(dish.name)}")
                    seen[dish.name] = cuisine
                    if "vegan" in dish.diet:
                        self.assertIn("vegetarian", dish.diet)
                        self.assertFalse(dish.allergens & ANIMAL_ALLERGENS)
                    if "vegetarian" in dish.diet:
                        self.assertFalse(dish.allergens & {"fish", "shellfish"})
                        self.assertFalse(dish.pork)

    def test_every_cuisine_has_dishes_and_aliases_resolve(self):
        for cuisine, dishes in CUISINES.items():
            self.assertGreaterEqual(len(dishes), 3, cuisine)
        for alias, target in ALIASES.items():
            self.assertIn(target, CUISINES, alias)
            self.assertEqual(canonical(alias), target)

    def test_french_onion_soup_is_not_vegetarian(self):
        soup = next(d for d in CUISINES["french"] if d.name == "French onion soup")
        self.assertNotIn("vegetarian", soup.diet)


class OpeningHours(unittest.TestCase):
    def check(self, hours, now, walk=0.0):
        return places._open_for_meal(hours, *LONDON, walk, now=now)

    def test_open_with_time_for_a_meal(self):
        self.assertIs(self.check("Mo-Su 12:00-22:00", at(18)), True)

    def test_closed(self):
        self.assertIs(self.check("Mo-Su 12:00-22:00", at(11)), False)

    def test_closing_before_a_meal_can_be_eaten(self):
        self.assertIs(self.check("Mo-Su 12:00-22:00", at(21, 30)), False)

    def test_walking_time_counts(self):
        self.assertIs(self.check("Mo-Su 12:00-22:00", at(21, 10), walk=0), True)
        self.assertIs(self.check("Mo-Su 12:00-22:00", at(21, 10), walk=10), False)

    def test_closed_on_arrival_even_if_open_now(self):
        self.assertIs(self.check("Mo-Su 12:00-22:00", at(21, 58), walk=10), False)

    def test_afternoon_break(self):
        self.assertIs(self.check("Mo-Su 12:00-15:00,17:00-22:00", at(14, 40)), False)

    def test_lunch_running_into_dinner_is_not_closing(self):
        hours = 'Mo-Su 12:00-15:00 "lunch", Mo-Su 15:00-22:00 "dinner"'
        self.assertIs(self.check(hours, at(14, 40)), True)

    def test_always_open(self):
        self.assertIs(self.check("24/7", at(3)), True)

    def test_missing_or_broken_hours_are_unknown(self):
        self.assertIsNone(self.check(None, at(18)))
        self.assertIsNone(self.check("", at(18)))
        self.assertIsNone(self.check("this is not opening hours", at(18)))

    def test_summer_time_is_handled(self):
        summer = datetime(2026, 7, 18, 20, 30, tzinfo=UTC)  # 21:30 in London
        self.assertIs(places._open_for_meal("Mo-Su 12:00-22:00", *LONDON, 0, now=summer), False)
        earlier = datetime(2026, 7, 18, 17, 0, tzinfo=UTC)
        self.assertIs(places._open_for_meal("Mo-Su 12:00-22:00", *LONDON, 0, now=earlier), True)


class HalalTag(unittest.TestCase):
    def test_parsing(self):
        self.assertIs(places._halal({"diet:halal": "yes"}), True)
        self.assertIs(places._halal({"diet:halal": "only"}), True)
        self.assertIs(places._halal({"diet:halal": "no"}), False)
        self.assertIsNone(places._halal({}))
        self.assertIsNone(places._halal({"diet:halal": ""}))

    def test_filter(self):
        kebab = next(d for d in CUISINES["turkish"] if d.name == "Iskender kebab")
        pork = next(d for d in CUISINES["british"] if d.name == "Sausage and mash")
        self.assertTrue(allowed(place(halal=True), kebab, ["halal"], []))
        self.assertFalse(allowed(place(halal=True), pork, ["halal"], []))
        self.assertFalse(allowed(place(halal=None), kebab, ["halal"], []))
        self.assertFalse(allowed(place(halal=False), kebab, ["halal"], []))
        self.assertTrue(allowed(place(halal=None), kebab, [], []))

    def test_old_saved_places_without_the_key_are_not_assumed_halal(self):
        kebab = next(d for d in CUISINES["turkish"] if d.name == "Iskender kebab")
        old = place()
        del old["halal"]
        self.assertFalse(allowed(old, kebab, ["halal"], []))

    def test_halal_choice_only_from_tagged_places(self):
        prefs = new_prefs()
        prefs["diets"] = ["halal"]
        pool = [place("Plain Grill", ("british",)), place("Halal Grill", ("turkish",), halal=True)]
        picks = choose(pool, [], prefs, {}, "")
        self.assertTrue(picks)
        for pick in picks:
            self.assertEqual(pool[pick.place]["name"], "Halal Grill")
            self.assertFalse(pick.dish.pork)

    def test_other_diets_still_work(self):
        prefs = new_prefs()
        prefs["diets"] = ["vegan"]
        picks = choose([place("Falafel Bar", ("lebanese",))], [], prefs, {}, "")
        self.assertTrue(all("vegan" in p.dish.diet for p in picks))


class Conversation(unittest.TestCase):
    """The whole chat with a fake map, no network and no AI model."""

    def run_chat(self, pool, *messages):
        state, replies = {}, []
        env = {k: "" for k in ("DEEPSEEK_API_KEY", "NEBIUS_API_KEY", "NEBIUS_MODEL_ID")}
        found = (51.5, -0.12, "10 Example Street, Soho, London, England")
        with mock.patch.dict(os.environ, env), \
                mock.patch.object(bot.osm, "geocode", return_value=found), \
                mock.patch.object(bot.osm, "nearby", return_value=pool):
            for text in messages:
                replies.append(asyncio.run(bot.reply(text, state)))
        return replies, state

    def test_reveal_has_walking_time_and_directions(self):
        pool = [place("Alpha Grill", ("turkish",), 7.2), place("Beta Noodles", ("ramen",), 3.1),
                place("Gamma Pizza", ("pizza",), 11.0)]
        replies, state = self.run_chat(pool, "I'm at 10 Example Street, London", "1")
        self.assertIn("Here are 3 dishes", replies[0])
        for name in ("Alpha Grill", "Beta Noodles", "Gamma Pizza"):
            self.assertNotIn(name, replies[0], "the restaurant must stay hidden before the pick")
        reveal = replies[1]
        shown = state["session"]["shown"][0]
        name = state["session"]["places"][shown["place"]]["name"]
        self.assertIn(name, reveal)
        self.assertIn("min walk from", reveal)
        self.assertIn("Map: https://www.google.com/maps/search/", reveal)
        self.assertIn("Walking directions: https://www.google.com/maps/dir/?api=1&origin=51.500000,-0.120000", reveal)
        self.assertIn("travelmode=walking", reveal)

    def test_reveal_without_a_saved_origin_still_works(self):
        session = {"label": "Soho", "places": [place("Alpha Grill")],
                   "shown": [{"place": 0, "cuisine": "turkish", "dish": "Iskender kebab"}]}
        text = bot._reveal(session, 0)
        self.assertIn("Map: https://", text)
        self.assertNotIn("Walking directions", text)

    def test_names_with_slashes_do_not_break_the_link(self):
        links = bot._map_links(place("Fish/Chips & Co"), None)
        self.assertIn("Fish%2FChips%20%26%20Co", links[0])

    def test_halal_request_with_no_halal_places(self):
        pool = [place("Alpha Grill", ("turkish",)), place("Beta Noodles", ("ramen",))]
        replies, _ = self.run_chat(pool, "I'm at 10 Example Street, London. I only eat halal")
        self.assertIn("none had a dish that fits", replies[0])


if __name__ == "__main__":
    unittest.main()

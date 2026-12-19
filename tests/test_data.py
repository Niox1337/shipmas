"""Offline checks for the data layer. Run with: uv run python -m unittest discover -s tests"""

import asyncio
import os
import unittest
from collections import Counter
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

from blind_bite import bot, places
from blind_bite.dishes import ALIASES, CUISINES, canonical
from blind_bite.recommend import allowed, choose, learn_pick, new_prefs
from blind_bite.understand import ALLERGENS, keywords

UTC = ZoneInfo("UTC")
LONDON = (51.5074, -0.1278)
ANIMAL_ALLERGENS = {"dairy", "egg", "fish", "shellfish", "molluscs"}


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
                        self.assertFalse(dish.allergens & {"fish", "shellfish", "molluscs"})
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


class Allergens(unittest.TestCase):
    """The 14 allergens UK and EU law requires, and the umbrella words people use."""

    def test_all_fourteen_are_modelled(self):
        self.assertEqual(len(ALLERGENS), 14)
        for name in ("celery", "mustard", "lupin", "molluscs", "sulphites"):
            self.assertIn(name, ALLERGENS)

    def test_the_word_shellfish_covers_crustaceans_and_molluscs(self):
        self.assertEqual(keywords("I am allergic to shellfish").allergies, {"shellfish", "molluscs"})
        self.assertEqual(keywords("I cannot eat prawns").allergies, {"shellfish", "molluscs"})
        self.assertEqual(keywords("no mussels, I have a mollusc allergy").allergies, {"molluscs"})

    def test_molluscs_are_a_hard_filter(self):
        moules = next(d for d in CUISINES["seafood"] if d.name == "Moules frites")
        self.assertEqual(moules.allergens, {"molluscs", "dairy", "sulphites"})
        self.assertFalse(allowed(place(), moules, [], ["molluscs"]))
        self.assertFalse(allowed(place(), moules, [], ["shellfish"]))
        self.assertTrue(allowed(place(), moules, [], []))

    def test_a_dislike_of_celery_filters_like_any_ingredient(self):
        soup = next(d for d in CUISINES["french"] if d.name == "French onion soup")
        self.assertIn("celery", soup.ingredients)
        self.assertFalse(allowed(place(), soup, [], [], ["celery"]))


class CuisineCoverage(unittest.TestCase):
    """Values OpenStreetMap really uses, each of which used to drop a whole restaurant."""

    REAL_TAGS = (
        "asian", "east_asian", "asian_fusion", "bubble_tea", "boba", "noodle", "noodles",
        "mediterranean", "donut", "doughnut", "gelato", "ice_cream", "salad", "juice",
        "pie_and_mash", "pasty", "tex-mex", "peruvian", "argentinian", "brazilian",
        "african", "nigerian", "english", "arab", "falafel", "hotpot", "bagel",
        "barbecue", "cake", "pizza", "sushi",
    )
    NEW_CUISINES = (
        "asian", "bubble_tea", "noodle", "mediterranean", "dessert",
        "salad", "pie_shop", "latin_american", "african",
    )

    def test_every_common_map_tag_resolves_to_dishes(self):
        for tag in self.REAL_TAGS:
            with self.subTest(tag=tag):
                self.assertIsNotNone(canonical(tag), tag)

    def test_the_new_cuisines_have_enough_dishes(self):
        for cuisine in self.NEW_CUISINES:
            with self.subTest(cuisine=cuisine):
                self.assertGreaterEqual(len(CUISINES[cuisine]), 3)


class Learning(unittest.TestCase):
    def test_a_pick_only_learns_traits_the_dish_actually_has(self):
        prefs = new_prefs()
        shown = [{"place": 0, "cuisine": "burger", "dish": "Cheeseburger"}]
        learn_pick(prefs, shown, 0, 0.0)
        self.assertAlmostEqual(prefs["attrs"]["warm"], 0.3)
        self.assertEqual(prefs["attrs"]["spicy"], 0.0, "a dish without chilli is no evidence for mild food")
        self.assertEqual(prefs["attrs"]["light"], 0.0)

    def test_a_bad_rating_lowers_only_the_traits_the_dish_had(self):
        prefs = new_prefs()
        prefs["attrs"] = {"warm": 0.0, "spicy": 0.0, "light": 0.0}
        shown = [{"place": 0, "cuisine": "burger", "dish": "Cheeseburger"}]
        learn_pick(prefs, shown, 0, 0.0)
        from blind_bite.recommend import _nudge

        _nudge(prefs, shown[0], -1.5, -0.3)
        self.assertLess(prefs["attrs"]["warm"], 0.3)
        self.assertEqual(prefs["attrs"]["spicy"], 0.0)
        self.assertEqual(prefs["attrs"]["light"], 0.0)

    def test_a_recent_meal_can_never_erase_a_taste(self):
        """A dish eaten yesterday is at most RECENT_PENALTY_CAP worse, so learned taste still shows."""
        from blind_bite.recommend import RECENT_PENALTY_CAP, score

        dish = CUISINES["burger"][0]
        spot = place("Test Place", ("burger",))
        session = {"budget": None}
        fresh = score(spot, "burger", dish, new_prefs(), session, {"dishes": {}, "cuisines": {}})[0]
        yesterday = {"dishes": {dish.name: 0.75}, "cuisines": {"burger": 0.75}}
        eaten = score(spot, "burger", dish, new_prefs(), session, yesterday)[0]
        self.assertAlmostEqual(fresh - eaten, RECENT_PENALTY_CAP)


class Hygiene(unittest.TestCase):
    """Tying a place to its official food hygiene rating, with no network."""

    @staticmethod
    def row(name, rating="5", when="2025-05-15T00:00:00", metres=10, lat=51.5, lon=-0.12) -> dict:
        return {
            "BusinessName": name,
            "RatingValue": rating,
            "RatingDate": when,
            "geocode": {"latitude": str(lat + metres / 111320), "longitude": str(lon)},
        }

    def test_the_same_name_next_door_is_matched(self):
        found = places._best_hygiene("Greggs", 51.5, -0.12, [self.row("Greggs")])
        self.assertEqual(found["rating"], 5)
        self.assertEqual(found["date"], "2025-05-15")

    def test_a_company_suffix_does_not_stop_the_match(self):
        found = places._best_hygiene(
            "Hoxton Chicken & Pizza", 51.5, -0.12, [self.row("Hoxton Chicken & Pizza Ltd", metres=40)]
        )
        self.assertEqual(found["rating"], 5)

    def test_a_different_business_next_door_is_refused(self):
        found = places._best_hygiene("Birley Sandwiches", 51.5, -0.12, [self.row("B Kitchen", metres=30)])
        self.assertIsNone(found)

    def test_a_match_far_away_is_refused(self):
        rows = [self.row("Greggs", metres=400)]
        self.assertIsNone(places._best_hygiene("Greggs", 51.5, -0.12, rows))

    def test_a_place_not_yet_inspected_shows_nothing(self):
        rows = [self.row("Greggs", rating="AwaitingInspection")]
        self.assertIsNone(places._best_hygiene("Greggs", 51.5, -0.12, rows))

    def test_the_line_names_the_agency_and_the_date(self):
        line = bot._hygiene_line({"rating": 4, "date": "2024-02-03"})
        self.assertEqual(
            line, "Hygiene rating: 4 out of 5, inspected 3 February 2024 (Food Standards Agency)."
        )

    def test_no_rating_means_no_line(self):
        self.assertEqual(bot._hygiene_line(None), "")


class Conversation(unittest.TestCase):
    """The whole chat with a fake map, no network and no AI model."""

    def run_chat(self, pool, *messages, rating=None):
        state, replies = {}, []
        env = {k: "" for k in ("DEEPSEEK_API_KEY", "NEBIUS_API_KEY", "NEBIUS_MODEL_ID")}
        found = (51.5, -0.12, "10 Example Street, Soho, London, England")
        with mock.patch.dict(os.environ, env), \
                mock.patch.object(bot.osm, "geocode", return_value=found), \
                mock.patch.object(bot.osm, "hygiene", return_value=rating), \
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

    def test_the_reveal_carries_the_hygiene_rating(self):
        pool = [place("Alpha Grill", ("turkish",), 7.2)]
        replies, _ = self.run_chat(
            pool, "I'm at 10 Example Street, London", "1", rating={"rating": 5, "date": "2025-05-15"}
        )
        self.assertIn("Hygiene rating: 5 out of 5, inspected 15 May 2025", replies[1])
        self.assertIn("Food Standards Agency", replies[1])

    def test_a_broken_rating_service_does_not_break_the_reveal(self):
        pool = [place("Alpha Grill", ("turkish",), 7.2)]
        state, replies = {}, []
        env = {k: "" for k in ("DEEPSEEK_API_KEY", "NEBIUS_API_KEY", "NEBIUS_MODEL_ID")}
        with mock.patch.dict(os.environ, env), \
                mock.patch.object(bot.osm, "geocode", return_value=(51.5, -0.12, "Soho, London")), \
                mock.patch.object(bot.osm, "nearby", return_value=pool), \
                mock.patch.object(bot.osm, "hygiene", side_effect=RuntimeError("down")):
            for text in ("I'm at 10 Example Street, London", "1"):
                replies.append(asyncio.run(bot.reply(text, state)))
        self.assertIn("is from Alpha Grill", replies[1])
        self.assertNotIn("Hygiene", replies[1])

    def test_names_with_slashes_do_not_break_the_link(self):
        links = bot._map_links(place("Fish/Chips & Co"), None)
        self.assertIn("Fish%2FChips%20%26%20Co", links[0])

    def test_halal_request_with_no_halal_places(self):
        pool = [place("Alpha Grill", ("turkish",)), place("Beta Noodles", ("ramen",))]
        replies, _ = self.run_chat(pool, "I'm at 10 Example Street, London. I only eat halal")
        self.assertIn("none had a dish that fits", replies[0])

    def test_the_heading_repeats_the_address_the_person_typed(self):
        pool = [place("Alpha Grill", ("turkish",))]
        replies, _ = self.run_chat(pool, "I'm at 10 Example Street, London")
        self.assertIn("near 10 Example Street, London:", replies[0])
        self.assertNotIn("Royal Opera", replies[0])

    def test_unknown_hours_are_said_once_not_once_per_dish(self):
        pool = [place("Alpha Grill", ("turkish",), open_=None), place("Beta Noodles", ("ramen",), open_=None)]
        replies, _ = self.run_chat(pool, "I'm at 10 Example Street, London")
        self.assertNotIn("hours not listed", replies[0])
        self.assertEqual(replies[0].count("Opening hours are not on OpenStreetMap"), 1)

    def test_one_round_does_not_repeat_a_single_reason(self):
        walks = [3.0, 3.0, 4.0, 12.0, 13.0, 14.0]
        cuisines = ["italian", "thai", "mexican", "greek", "indian", "korean"]
        pool = [
            place(f"Place {index}", (cuisine,), walk)
            for index, (cuisine, walk) in enumerate(zip(cuisines, walks))
        ]
        prefs = new_prefs()
        picks = choose(pool, [], prefs, {"budget": 2}, "")
        text = bot._suggestion({"label": "Soho", "places": pool}, picks, prefs, set())
        lines = [line for line in text.splitlines() if line[:1].isdigit()]
        self.assertEqual(len(lines), 6)
        reasons = [line.rsplit(", ", 1)[-1].rstrip(")") for line in lines]
        self.assertGreaterEqual(len(set(reasons)), 3, reasons)
        self.assertLessEqual(max(Counter(reasons).values()), 4, reasons)


if __name__ == "__main__":
    unittest.main()

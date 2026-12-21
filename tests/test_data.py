"""Offline checks for the data layer. Run with: uv run python -m unittest discover -s tests"""

import asyncio
import json
import os
import unittest
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

from blind_bite import bot, places, understand
from blind_bite.dishes import ALIASES, CUISINES, UK_ONLY, canonical
from blind_bite.photos import PHOTOS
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
        fresh = score(spot, "burger", dish, new_prefs(), session, {"dishes": {}, "cuisines": {}})
        yesterday = {"dishes": {dish.name: 0.75}, "cuisines": {"burger": 0.75}}
        eaten = score(spot, "burger", dish, new_prefs(), session, yesterday)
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

    def test_outside_britain_no_call_is_made(self):
        self.assertFalse(places._in_britain(30.27, -97.74))
        self.assertTrue(places._in_britain(51.51, -0.12))


class RestaurantPhoto(unittest.TestCase):
    @mock.patch.dict(os.environ, GOOGLE_MAPS_API_KEY="")
    @mock.patch.object(places, "_fetch_json")
    def test_missing_credential_skips_both_calls(self, fetch):
        self.assertIsNone(places.google_photo("Alpha Grill", *LONDON))
        fetch.assert_not_called()

    @mock.patch.dict(os.environ, GOOGLE_MAPS_API_KEY="test-secret")
    @mock.patch.object(places, "_fetch_json")
    def test_photo_match_requests_and_credit(self, fetch):
        lat, lon = LONDON
        centre = {"latitude": lat, "longitude": lon}
        photo = {"name": "places/a/photos/b", "authorAttributions": [
            {"displayName": "Sam", "uri": "//example.org/sam"}
        ]}
        nearby = {"displayName": {"text": "Alpha Grill Ltd"}, "location": centre, "photos": [photo]}
        wrong = {**nearby, "displayName": {"text": "Beta Grill"}}
        far = {**nearby, "location": {**centre, "latitude": lat + 0.002}}
        fetch.return_value = {"places": [wrong, far]}
        self.assertIsNone(places.google_photo("Alpha Grill", lat, lon))
        fetch.assert_called_once()
        fetch.reset_mock()
        fetch.side_effect = [{"places": [wrong, far, nearby]}, {"photoUri": "https://example.org/photo"}]
        self.assertEqual(places.google_photo("Alpha Grill", lat, lon), {
            "url": "https://example.org/photo", "author": "Sam", "author_url": "https://example.org/sam"
        })
        search, media = [call.args[0] for call in fetch.call_args_list]
        self.assertEqual(search.get_method(), "POST")
        self.assertEqual(search.full_url, "https://places.googleapis.com/v1/places:searchText")
        self.assertEqual(json.loads(search.data), {
            "textQuery": "Alpha Grill", "pageSize": 3,
            "locationBias": {"circle": {"center": centre, "radius": 150}},
        })
        self.assertEqual(search.get_header("X-goog-fieldmask"), "places.displayName,places.location,places.photos")
        self.assertEqual(media.get_method(), "GET")
        self.assertEqual(media.full_url, "https://places.googleapis.com/v1/places/a/photos/b/media?maxWidthPx=800&skipHttpRedirect=true")
        for call in fetch.call_args_list:
            request, timeout = call.args
            self.assertEqual(timeout, 3)
            self.assertEqual(request.get_header("X-goog-api-key"), "test-secret")
            self.assertNotIn("test-secret", request.full_url)
        fetch.side_effect = [{"places": [nearby]}, TimeoutError()]
        self.assertIsNone(places.google_photo("Alpha Grill", lat, lon))


class Conversation(unittest.TestCase):
    """Exercise the chat with local fixtures for every external service."""

    def setUp(self):
        self.state = {}
        self.enterContext(mock.patch.dict(os.environ, DEEPSEEK_API_KEY="", NEBIUS_API_KEY="", GOOGLE_MAPS_API_KEY=""))
        self.enterContext(mock.patch.object(places, "geocode", return_value=(51.5, -0.12, "Soho, London")))
        self.nearby = self.enterContext(mock.patch.object(places, "nearby", return_value=[place("Alpha Grill")]))
        self.hygiene = self.enterContext(mock.patch.object(places, "hygiene", return_value=None))
        self.photo = self.enterContext(mock.patch.object(places, "google_photo", return_value=None))

    def send(self, message):
        if isinstance(message, dict):
            message = json.dumps(message)
        return asyncio.run(bot.reply(message, self.state))

    def children(self):
        return self.state["card"]["root"]["children"]

    def buttons(self):
        return [button for row in self.children()[-2:] for button in row["children"]]

    def test_only_photographed_dishes_are_scored_and_photos_never_repeat(self):
        pool = [place(f"Grill {n}") for n in range(6)]
        first, second = CUISINES["turkish"][:2]
        with mock.patch.dict(PHOTOS, {first.name: "same", second.name: "same"}, clear=True), \
                mock.patch("blind_bite.recommend.score", return_value=1) as score:
            picks = choose(pool, [], new_prefs(), {})
            self.assertEqual(len(picks), 1)
            self.assertEqual({call.args[2].name for call in score.call_args_list}, set(PHOTOS))

    def test_grid_shows_only_photos_and_numbered_buttons(self):
        cuisines = ("thai", "pizza", "indian", "korean", "ramen", "mexican")
        for sizes in ([2, 2], [3, 2], [3, 3]):
            self.nearby.return_value = [place(f"Secret {c}", (c,)) for c in cuisines[:sum(sizes)]]
            bubble = self.send("10 Example Street, London")
            self.assertIn("near 10 Example Street, London", bubble)
            rows = self.children()[:-2]
            self.assertEqual([len(row["children"]) for row in rows], sizes)
            actions = [button["action"]["selection"]["action"] for button in self.buttons()]
            self.assertEqual(actions, ["spicier", "cheaper", "more_dishes", "show_names"])
            self.assertEqual([len(row["children"]) for row in self.children()[-2:]], [2, 2])
            session = self.state["session"]
            cells = [cell for row in rows for cell in row["children"]]
            names = [item["dish"] for item in session["shown"]]
            for n, cell in enumerate(cells, 1):
                image, button = cell["children"]
                self.assertEqual(image, {"type": "image", "src": PHOTOS[names[n - 1]],
                                         "aspect_ratio": "1:1", "alt": f"Option {n}"})
                self.assertEqual(button["label"], f"Pick {n}")
                self.assertEqual(button["action"]["selection"], {"dish_number": str(n), "round_id": session["round_id"]})
            text = bubble + json.dumps(self.state["card"])
            for name in names:
                text = text.replace(PHOTOS[name], "")
            for word in [*names, "Secret", "price", "inexpensive", "min walk", "badge", "reason", "£"]:
                self.assertNotIn(word, text)
            self.assertEqual(self.send("list"), "\n".join(f"{n}. {name}" for n, name in enumerate(names, 1)))
        self.assertIn(names[5], self.send("6"))

    def test_credit_once_across_rounds_and_addresses_with_old_preferences(self):
        self.state["prefs"] = {"likes": ["turkish"]}
        self.nearby.return_value = [place(f"Grill {n}") for n in range(7)]
        self.assertIn(bot.CREDIT, self.send("Soho, London"))
        self.state.pop("card")
        self.state = json.loads(json.dumps(self.state))
        for message in ("more", "Covent Garden, London"):
            response = self.send(message)
            self.assertIn("card", self.state)
            self.assertNotIn("OpenStreetMap", response)
            self.assertEqual(len(response.splitlines()), 1)

    def test_taps_are_bound_to_the_round_even_when_the_dish_is_the_same(self):
        self.nearby.return_value = [place("Secret", ("sushi",))]
        self.send("Soho, London")
        row = self.children()[0]
        more = self.buttons()[2]
        pick = row["children"][0]["children"][1]["action"]["selection"]
        prose = f"I chose dish_number 1 with round_id {pick['round_id']}."
        messages = [pick, {"selection": pick, "approved": True}, prose]
        for message in [*messages, "dish number 1"]:
            self.assertIn("Secret", self.send(message))
        self.send("Covent Garden, London")
        for message in [*messages, more["action"]["selection"], {"dish_number": "1"}]:
            self.assertEqual(self.send(message), bot.OLD_CARD)
            self.assertFalse(self.state["session"]["picked"])

    def test_buttons_make_the_next_round_spicier_or_cheaper(self):
        self.nearby.return_value = [place(f"Grill {n}") for n in range(12)]
        self.send("Soho, London")
        spicier, cheaper, _, _ = self.buttons()
        self.assertIn("Pick a photo", self.send(spicier["action"]["selection"]))
        self.assertTrue(self.state["session"]["spicy"])
        cheaper = self.buttons()[1]
        self.send(cheaper["action"]["selection"])
        self.assertEqual(self.state["session"]["budget"], 2)
        self.assertEqual(self.send(spicier["action"]["selection"]), bot.OLD_CARD)

    def test_places_with_a_poor_hygiene_rating_are_replaced(self):
        self.nearby.return_value = [place("Dirty", walk=1), place("Clean", walk=9)]
        self.hygiene.side_effect = lambda name, lat, lon: {"rating": 1 if name == "Dirty" else 4}
        self.send("Soho, London")
        shown = [self.state["session"]["places"][item["place"]]["name"] for item in self.state["session"]["shown"]]
        self.assertEqual(shown, ["Clean"])
        self.hygiene.side_effect = lambda name, lat, lon: {"rating": 2}
        self.assertIn("No matches nearby", self.send("Covent Garden, London"))

    def test_an_amount_sets_the_budget_and_stays_out_of_the_address(self):
        wishes = keywords("Spicy lunch near Covent Garden for about $15")
        self.assertEqual((wishes.address, wishes.budget, wishes.spicy), ("Covent Garden", 2, True))
        wishes = keywords("I'm at 10 Example Street, London, under £10")
        self.assertEqual((wishes.address, wishes.budget), ("10 Example Street, London", 1))
        self.assertEqual(keywords("Soho, London. Treat me, 40 pounds").budget, 3)

    def test_a_wished_cuisine_without_a_match_is_named(self):
        with mock.patch.dict(PHOTOS, {d.name: PHOTOS[d.name] for d in CUISINES["turkish"] if d.name in PHOTOS}, clear=True):
            self.nearby.return_value = [place("Alpha Grill"), place("Beta", ("persian",))]
            self.assertIn("No persian match nearby.", self.send("I'm in Soho, London. Persian please"))

    def test_reveal_without_photo_includes_directions_and_hygiene(self):
        self.hygiene.return_value = {"rating": 5, "date": "2025-05-15"}
        self.send("Soho, London")
        answer = self.send("1")
        heading, detail, badge, walk, more = self.children()
        self.assertEqual(heading["value"], "Alpha Grill")
        self.assertIn("5 min on foot", detail["value"])
        self.assertIn("5/5", badge["label"])
        self.assertIn("15 May 2025", badge["label"])
        self.assertTrue(walk["primary"])
        self.assertFalse(more["primary"])
        url = walk["action"]["redirect"]
        self.assertTrue(url.endswith("?api=1&destination=51.510000,-0.120000&travelmode=walking"))
        for value in ("Alpha Grill", "1 Test Road, W1", detail["value"], url, "menu and allergens"):
            self.assertIn(value, answer)
        self.assertNotIn("opening hours", answer)
        self.assertNotIn("Photo:", answer)
        self.assertEqual(self.send(walk["action"]["selection"]), bot.ENJOY)

    def test_photo_and_credit_survive_hygiene_failure_and_stay_out_of_storage(self):
        self.photo.return_value = {"url": "https://example.org/photo", "author": "Sam",
                                   "author_url": "https://example.org/sam"}
        self.hygiene.side_effect = RuntimeError("down")
        self.nearby.return_value = [place("Fish/Chips & Co", open_=None)]
        self.assertNotIn("opening hours", self.send("Soho, London"))
        answer = self.send("1")
        image, credit, heading, detail, walk, more = self.children()
        self.assertEqual(image["src"], "https://example.org/photo")
        self.assertEqual(credit["value"], "Photo: Sam · Google Maps")
        self.assertIn("[Sam](https://example.org/sam)", answer)
        self.assertIn("opening hours", answer)
        self.assertIn("Fish%2FChips%20%26%20Co", answer)
        self.state.pop("card")
        self.assertNotIn("example.org", json.dumps(self.state))
        self.assertNotIn("Sam", json.dumps(self.state))

    def test_photo_failure_does_not_hide_the_rating_or_directions(self):
        self.photo.side_effect = TimeoutError()
        self.hygiene.return_value = {"rating": 3}
        self.send("Soho, London")
        answer = self.send("1")
        self.assertIn("Alpha Grill", answer)
        self.assertIn("3/5", answer)
        self.assertIn("travelmode=walking", answer)
        self.assertNotIn("Google Maps", answer)
        self.assertNotIn("image", json.dumps(self.state["card"]))

    def test_unchecked_restrictions_and_halal_filter(self):
        answer = self.send("I'm in Soho, London. I'm allergic to kiwi. Kosher, no ginger.")
        self.assertIn("restaurant", answer)
        self.assertIn("couldn’t check your allergy", answer)
        self.assertIn("kosher", answer)
        self.assertIn("ginger", answer)
        self.assertIn("marked halal", self.send("I'm in Soho, London. I only eat halal"))
        self.assertNotIn("card", self.state)


    def test_a_slow_answer_says_something_first(self):
        heard = []

        async def slow(text, state, notify):
            await asyncio.sleep(0.2)
            return "done"

        async def note(text):
            heard.append(text)

        with mock.patch.object(bot, "_reply", slow), \
                mock.patch.object(bot, "SLOW_ACK_SECONDS", 0.05):
            self.assertEqual(asyncio.run(bot.reply("hello", {}, note)), "done")
        self.assertEqual(heard, [bot.SLOW_ACK])

    def test_a_quick_answer_adds_no_second_message(self):
        heard = []

        async def quick(text, state, notify):
            return "done"

        async def note(text):
            heard.append(text)

        with mock.patch.object(bot, "_reply", quick):
            asyncio.run(bot.reply("hello", {}, note))
        self.assertEqual(heard, [])

    def test_a_started_search_says_so_only_if_the_answer_is_not_ready(self):
        async def note(text, heard):
            heard.append(text)

        async def search(text, state, notify):
            await notify("Looking nearby…")
            await asyncio.sleep(0.1)
            return "done"

        heard = []
        with mock.patch.object(bot, "_reply", search), \
                mock.patch.object(bot, "EARLY_ACK_SECONDS", 0.02), \
                mock.patch.object(bot, "SLOW_ACK_SECONDS", 5):
            asyncio.run(bot.reply("hello", {}, lambda text: note(text, heard)))
        self.assertEqual(heard, ["Looking nearby…"])

        heard = []

        async def fast(text, state, notify):
            await notify("Looking nearby…")
            return "done"

        with mock.patch.object(bot, "_reply", fast):
            asyncio.run(bot.reply("hello", {}, lambda text: note(text, heard)))
        self.assertEqual(heard, [])

    def test_the_show_names_button_lists_the_dishes_and_keeps_the_round(self):
        self.nearby.return_value = [place(f"Secret {c}", (c,)) for c in ("thai", "pizza")]
        self.send("Soho, London")
        names = [item["dish"] for item in self.state["session"]["shown"]]
        button = self.buttons()[-1]
        self.assertEqual(button["label"], "Show names")
        round_id = button["action"]["selection"]["round_id"]
        self.assertEqual(
            self.send(button["action"]["selection"]),
            "\n".join(f"{n}. {name}" for n, name in enumerate(names, 1)),
        )
        self.assertIn("Secret", self.send({"dish_number": "1", "round_id": round_id}))

    def test_a_wish_the_model_missed_survives(self):
        empty = {"address": None, "budget": None, "spicy": None, "warm": None, "light": None}
        with mock.patch.object(understand, "_provider", return_value=("u", "k", "m", {})), \
                mock.patch.object(understand, "_call_model", return_value=empty):
            wishes = asyncio.run(understand.understand("spicy lunch near Covent Garden for about $15"))
        self.assertEqual(wishes.address, "Covent Garden")
        self.assertEqual(wishes.budget, 2)
        self.assertTrue(wishes.spicy)

    def test_a_british_address_keeps_the_british_dishes(self):
        self.nearby.return_value = [place("Cod Plaice", ("fish_and_chips",))]
        self.send("Soho, London")
        names = [item["dish"] for item in self.state["session"]["shown"]]
        self.assertIn("Chip butty", names)

    def test_an_address_abroad_drops_the_british_dishes_and_says_why(self):
        self.enterContext(mock.patch.object(places, "geocode", return_value=(30.2672, -97.7431, "Downtown Austin, Texas")))
        self.nearby.return_value = [place("Cod Plaice", ("fish_and_chips",))]
        bubble = self.send("Austin, Texas")
        names = [item["dish"] for item in self.state["session"]["shown"]]
        self.assertTrue(names)
        self.assertFalse(set(names) & UK_ONLY)
        self.assertIn(bot.CREDIT_ABROAD, bubble)
        self.assertNotIn("Photos show typical dishes", bubble)

    def test_every_cuisine_still_has_a_dish_outside_britain(self):
        names = {dish.name for dishes in CUISINES.values() for dish in dishes}
        self.assertLessEqual(UK_ONLY, names)
        for cuisine, dishes in CUISINES.items():
            with self.subTest(cuisine=cuisine):
                self.assertTrue([d for d in dishes if d.name not in UK_ONLY])

    def test_britain_is_the_area_the_food_agency_covers(self):
        self.assertTrue(places.in_britain(*LONDON))
        self.assertFalse(places.in_britain(30.2672, -97.7431))


if __name__ == "__main__":
    unittest.main()

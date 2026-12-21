# Blind Bite

A food agent on [ASI:One](https://asi1.ai/ai/blindbite) for people who cannot decide what to eat. Send an address, look at six photos and pick the one that makes you hungry. Only then do you find out which nearby restaurant it leads to.

It learns from every pick, so the photos fit you better over time.

**Try it:** open [asi1.ai/ai/blindbite](https://asi1.ai/ai/blindbite) and send:

```text
I'm at Covent Garden, London. Something warm, not too expensive
```

## What it does

- Finds restaurants within 1,200 metres of any address, using live OpenStreetMap data.
- Shows up to six photos and nothing else. No names, prices or distances, so you choose with your eyes.
- Reveals the restaurant after the pick, with the walking time, a button for walking directions, its official food hygiene rating when one can be matched and a Google Maps photo when a key is set.
- Understands free text such as "anything but sushi" or "I've got a cold and want something soothing".
- Leaves out closed places, places with a food hygiene rating of 0 to 2, dishes that break a vegetarian, vegan or halal diet and dishes that typically contain your allergens.
- Puts **Spicier**, **Cheaper**, **Other dishes** and **Show names** buttons under the photos, so you can steer without typing.
- Learns your taste, and shows or deletes it whenever you ask.

If the photos do not appear, tap **Show names** for the dish names and reply with a number. Typing `list` does the same.

## What you can say

| Message | Effect |
| --- | --- |
| `help` | Shows how to start |
| `10 Example Street, London` | Searches nearby. Add wishes such as `warm and cheap` |
| `same place`, `something spicy near me` | Uses the last address. The agent cannot see your current location |
| `my home is 10 Example Street, London`, `save this as work` | Saves a named address or the last address |
| `near home`, `I'm at work` | Searches at the saved address |
| `list` | Shows numbered dish names without the restaurants |
| `1` to `6` | Reveals the place behind that photo in the current round |
| `more` | Looks for other dishes at places you have not seen in this search |
| `too far`, `too expensive` | Gives distance or price more weight |
| `about £15`, `under $10` | Sets the budget. Up to 12 is cheap, up to 25 is moderate |
| `anything but sushi` | Avoids sushi for this meal |
| `I hate sushi`, `I love Thai` | Remembers a preference for later meals |
| `I'm vegan`, `I'm allergic to peanuts` | Saves a diet or allergy and screens typical dishes |
| `loved it`, `it was ok`, `it was awful` | Rates the last meal once |
| `my taste` | Shows stored preferences, recent picks and addresses |
| `forget sushi`, `remove my nut allergy`, `forget home`, `forget my address` | Removes a preference, allergy, saved place or last address |
| `forget me` | Deletes your agent state, including the first suggestion flag |

## Limits

- **Check the menu and allergens with the restaurant.** Dishes and photos illustrate the cuisine. They do not confirm what is on the menu, the ingredients, cross-contamination or the price.
- Only dishes in `PHOTOS` qualify. Missing photos, unmapped cuisines and restrictions can leave fewer than six choices. Wikimedia filenames can identify food if you inspect the image URL.
- The search keeps up to 100 nearby places. Walking time uses straight-line distance multiplied by 1.3 at 80 metres per minute. Actual routes vary. Places marked closed on arrival or during a 45-minute meal are excluded. If hours are unknown, the reveal tells you to check.
- Vegetarian and vegan filters use typical ingredients. Halal requires a place tagged `diet:halal=yes` or `diet:halal=only` and a dish without pork. Kosher and pescatarian requests cannot be checked.
- Allergy screening covers celery, dairy, egg, fish, gluten, lupin, molluscs, mustard, tree nuts, peanuts, sesame, shellfish, soy and sulphites. Other allergies are unchecked. No dish in the current set lists lupin.
- Both optional lookups require a name score of at least 0.88 within 120 metres of the mapped restaurant. A close match can still be wrong. Only numeric Food Standards Agency (FSA) ratings from 0 to 5 appear. A missing match or failed lookup leaves out that item, and outside Britain no FSA call is made. About two of every three restaurants in central London could be matched to an FSA record in testing, so some reveals show no rating.
- One answer is capped at 14 seconds. A note that a search has started appears only if the answer is not ready within 1.2 seconds, and if nothing has been sent after 2.5 seconds a short line says it is still checking. A timeout ends with a message asking to try again.

## How the ranking works

There is no trained model. Each dish gets a weighted sum of features scaled from 0 to 1, and every user has their own weights, updated right after each message.

| Dimension | Based on |
| --- | --- |
| Cuisine | What you picked, skipped, rated or said you like |
| Distance | Walking time from the address |
| Price | Your budget, or a slight lean towards cheaper food |
| Warm, spicy, light | Your wish for this meal, otherwise your past picks |
| Time of day | Local time at the address |
| Recent meals | Lowers dishes and cuisines you picked in the last few days, up to a fixed cap so a favourite can be offered again |

Missing photos, known closures, supported dietary restrictions, known allergens and disliked ingredients rule out dishes before scoring. A high score never overrides them. The first four suggestions are the best matches. The last two explore. They favour cuisines you have not seen yet, then draw at random from the good matches with better odds for the ones you have seen least. This keeps the agent learning without ignoring your wishes. When you ask for a cuisine, dishes from that cuisine come first.

| What you do | What it learns |
| --- | --- |
| Rate a meal | The strongest signal, positive or negative |
| Pick a dish | Strongly positive for that dish, slightly negative for the others |
| Ask for more | Slightly negative for the cuisines shown |
| Complain about distance or price | That dimension counts more |
| State a lasting opinion | Stored directly |

## Architecture

```mermaid
flowchart LR
    U[ASI:One user] <-->|Chat Protocol| A[agent.py]
    A --> B[bot.py]
    B --> N[understand.py]
    N --> M[Language model or keyword rules]
    B --> P[places.py]
    P --> O[OpenStreetMap]
    P --> F[Food Standards Agency]
    P --> G[Google Places when configured]
    B --> R[recommend.py]
    D[dishes.py] --> R
    H[photos.py] --> B
    H --> R
    S[(Taste per user)] <--> A
```

| File in `src/blind_bite/` | Purpose |
| --- | --- |
| `agent.py` | Connects to ASI:One and stores the state of each user |
| `bot.py` | Conversation flow and replies |
| `understand.py` | Turns a message into wishes, with a language model or keyword rules |
| `places.py` | Looks up addresses, restaurants, hygiene ratings and optional restaurant photos |
| `dishes.py` | Typical dishes and their allergens per cuisine |
| `photos.py` | Wikimedia Commons links for dishes with CC0 or public domain photos |
| `recommend.py` | Filters, ranking and learning |
| `edits.py` | Rules for removing single preferences and saving places |
| `fetch_users_ping.py` | Hackathon user counter, adapted from the official [shipmas-starter](https://github.com/nerdconf/shipmas-starter) |

Built with Python 3.12 and [uAgents](https://uagents.fetch.ai/docs). The language model only interprets messages. It never chooses dishes and never decides on allergies alone.

## Run it

You need [uv](https://docs.astral.sh/uv/). Copy the example settings and fill in `AGENT_SEED`. Everything else is optional.

```bash
cp .env.example .env
```

```bash
uv run --env-file .env blind-bite
```

| Variable | Purpose |
| --- | --- |
| `AGENT_SEED` | Secret that fixes the agent's address. Keep it private and do not change it |
| `DEEPSEEK_API_KEY` | Understands messages with [DeepSeek](https://api-docs.deepseek.com) |
| `NEBIUS_API_KEY`, `NEBIUS_MODEL_ID` | Uses [Nebius Token Factory](https://tokenfactory.nebius.com) when no DeepSeek key is set. Not tested with a real key yet |
| `GOOGLE_MAPS_API_KEY` | Optional Google Places Text Search and Place Photos access for restaurant photos. Walking links work without it |
| `MS_PROJECT_ID`, `MS_INGEST_KEY` | Enable the hackathon user counter together |
| `MS_USERS_ENDPOINT` | Overrides the counter endpoint |

Without a model key, or when the model fails, keyword rules take over.

The tests run offline without credentials.

```bash
uv run python -m unittest discover -s tests
```

Only one copy may run with the same `AGENT_SEED`. The live agent runs on Railway and redeploys on every push to `main`. `railway.json` holds its start command, and user data is stored on a volume mounted at `/data`.

## Where data goes

- OpenStreetMap’s Nominatim receives the search address. Overpass receives coordinates. Nominatim also supplies nearby results if Overpass fails. The agent caches address and place lookups in memory.
- Choice photos load from Wikimedia Commons. The first successful suggestion shows a typical dish notice. The agent remembers that it showed it.
- On a pick, the FSA receives the restaurant coordinates. The agent matches business names locally and caches the rating lookup in memory.
- With `GOOGLE_MAPS_API_KEY` set, Google Places receives the restaurant name and coordinates at the same time as the FSA lookup. A matched photo request sends its resource name. Both calls use the credential in a header. The photo URL and author credit go into the outgoing chat. The agent neither caches Google results nor saves them in user state.
- Following the map link sends the restaurant name and coordinates to Google Maps. Walking directions include only the restaurant coordinates, and Google Maps starts them from the device location when it is available. These links are part of the chat even without a photo.
- With a language model configured, messages sent for interpretation go to DeepSeek or Nebius and can include addresses and dietary details. Button selections and `list` are handled locally.
- The optional counter receives a project ID, channel and hashed sender ID.
- The agent stores preferences, restrictions, meal history, saved addresses and search state per sender. Search state includes the address, coordinates, nearby places and current round. `forget me` clears this state. It does not delete messages from ASI:One.

Place data © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors. Food hygiene ratings © Food Standards Agency, published under the [Open Government Licence](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).

## Status

- [x] Agent Chat Protocol with a published manifest
- [x] Registered on Agentverse as `@blindbite`
- [x] Running in the cloud
- [ ] Avatar, description and README on the Agentverse profile
- [ ] Full conversation tested on ASI:One with the cloud version

Planned: user ratings, busyness and weather, none of which has a free and lawful source, and real menus, which have to come from the restaurants themselves.

## Team

| Part | Scope | Owner |
| --- | --- | --- |
| Agent and learning | Conversation, ASI:One, reveal, taste, ranking | Niox1337 |
| Data | Addresses, restaurants, dishes, hygiene ratings | Teammate |

Each change goes on its own branch. Keys belong in `.env` and never in the repository.

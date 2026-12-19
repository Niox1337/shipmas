# Blind Bite

A food agent on [ASI:One](https://asi1.ai/ai/blindbite) for people who cannot decide what to eat. Send an address and it suggests six dishes from real places nearby. You only find out which restaurant a dish comes from after you pick it.

It learns from every pick, so the suggestions fit you better over time.

**Try it:** open [asi1.ai/ai/blindbite](https://asi1.ai/ai/blindbite) and send:

```text
I'm at Covent Garden, London. Something warm, not too expensive
```

## What it does

- Finds restaurants within a short walk of any address, using live OpenStreetMap data.
- Understands free text such as "anything but sushi" or "I've got a cold and want something soothing".
- Hides the restaurant until you pick, then shows its name, address, walking time, its official food hygiene rating when one can be matched, a map link and walking directions.
- Filters out places that are closed or close before you could finish a meal, dishes that break a vegetarian, vegan or halal diet, and dishes that typically contain your allergens.
- Says why it suggests each dish, without giving the restaurant away.
- Learns your taste, and shows or deletes it whenever you ask.

## What you can say

| Message | Effect |
| --- | --- |
| An address, with or without wishes | Starts a new search |
| `same place`, `something spicy near me` | Searches again at your last address. ASI:One does not share your location with agents |
| `my home is 10 Example Street, London` | Saves an address as home or work, only when you ask |
| `near home`, `I'm at work` | Searches at the saved address |
| `1` to `6` | Reveals the restaurant |
| `more` | Shows other dishes |
| `too far`, `too expensive` | Adjusts the search and remembers what matters to you |
| `anything but sushi` | Applies to this meal only |
| `I hate sushi`, `I love thai` | Remembered for later meals |
| `loved it`, `it was awful` | Rates the last meal you picked |
| `my taste` | Shows what it has learned |
| `forget sushi`, `remove my nut allergy`, `forget home` | Removes one thing |
| `forget me` | Deletes everything |

## Limits

- Dishes are **typical for the type of restaurant**, not taken from its real menu. Prices are estimates for the same reason.
- It can screen for the 14 allergens that UK and EU law requires a business to declare: celery, cereals with gluten, crustaceans, egg, fish, lupin, milk, molluscs, mustard, tree nuts, peanut, sesame, soy and sulphites. For any other allergy it tells you to ask the restaurant. Always confirm allergies with the restaurant.
- Halal dishes come only from places marked `diet:halal` on OpenStreetMap. Many halal places are not marked, so there may be few results.
- Kosher and pescatarian diets cannot be checked, and it says so.
- It knows 174 typical dishes from 44 cuisines, and maps 94 map cuisine tags onto them. A place whose tag is still unmapped, such as `international` or `regional`, is skipped.
- Lupin is modelled, but no dish in the set normally contains it, so a lupin allergy only adds the warning to ask the restaurant.
- Many places on OpenStreetMap have no opening hours. Those places stay in the list, and one line under it says the hours are missing rather than repeating it on every dish.
- Hygiene ratings come from the Food Standards Agency, are only shown when a place is matched by name within 120 m, and cover England, Wales and Northern Ireland. Scotland reports pass or fail instead, so it shows nothing. In central London about two places in three can be matched.
- There are no user ratings, busyness or weather data. None of them has a free and lawful source we can use.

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

Closed places, diets, allergies and disliked ingredients are hard filters. A high score never overrides them. The first four suggestions are the best matches. The last two explore. They favour cuisines you have not seen yet, then draw at random from the good matches with better odds for the ones you have seen least. This keeps the agent learning without ignoring your wishes. When you ask for a cuisine, dishes from that cuisine come first.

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
    B --> R[recommend.py]
    D[dishes.py] --> R
    S[(Taste per user)] <--> A
```

| File in `src/blind_bite/` | Purpose |
| --- | --- |
| `agent.py` | Connects to ASI:One and stores the state of each user |
| `bot.py` | Conversation flow and replies |
| `understand.py` | Turns a message into wishes, with a language model or keyword rules |
| `places.py` | Looks up addresses, nearby restaurants and their hygiene ratings |
| `dishes.py` | Typical dishes and their allergens per cuisine |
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
| `MS_PROJECT_ID`, `MS_INGEST_KEY` | Hackathon user counter |

Without a model key, or when the model fails, keyword rules take over.

The tests need no network and no keys:

```bash
uv run python -m unittest discover -s tests
```

Only one copy may run with the same `AGENT_SEED`. The live agent runs on Railway and redeploys on every push to `main`. `railway.json` holds its start command, and user data is stored on a volume mounted at `/data`.

## Where data goes

- The address goes to OpenStreetMap's Nominatim, and its coordinates to Overpass. When Overpass does not answer within 5 seconds, Nominatim also supplies the restaurants.
- When a restaurant is revealed, its name and coordinates go to the Food Standards Agency's food hygiene rating API, which needs no key and covers only the UK. The rating is cached in memory for the life of the process.
- Nominatim's [usage policy](https://operations.osmfoundation.org/policies/nominatim/) allows at most one request per second for the whole app and requires caching and attribution. The code follows it.
- With a model key, the text of messages goes to DeepSeek or Nebius. Restaurant data does not.
- With the user counter on, a hashed user ID goes to the hackathon platform.
- Taste, allergies, recent meals, the last address and any saved home or work address are stored where the agent runs. `forget me` deletes them.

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

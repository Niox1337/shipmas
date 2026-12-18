from dataclasses import dataclass


@dataclass(frozen=True)
class Dish:
    name: str
    price: int
    warm: bool
    spicy: bool
    light: bool
    diet: frozenset
    allergens: frozenset


def _dish(name, price, traits="", diet="", allergens=""):
    """Build a dish from compact strings: traits use w, s, l and diet is vegetarian or vegan."""
    diets = {"vegetarian": {"vegetarian"}, "vegan": {"vegetarian", "vegan"}}.get(diet, set())
    return Dish(
        name,
        price,
        "w" in traits,
        "s" in traits,
        "l" in traits,
        frozenset(diets),
        frozenset(allergens.split()),
    )


CUISINES = {
    "italian": [
        _dish("Spaghetti carbonara", 2, "w", "", "gluten egg dairy"),
        _dish("Beef lasagne", 2, "w", "", "gluten egg dairy"),
        _dish("Mushroom risotto", 2, "w", "vegetarian", "dairy"),
        _dish("Penne arrabbiata", 1, "ws", "vegan", "gluten"),
    ],
    "pizza": [
        _dish("Margherita pizza", 1, "w", "vegetarian", "gluten dairy"),
        _dish("Pepperoni pizza", 2, "ws", "", "gluten dairy"),
        _dish("Vegetable pizza", 2, "w", "vegetarian", "gluten dairy"),
    ],
    "japanese": [
        _dish("Chicken katsu curry", 2, "w", "", "gluten egg soy"),
        _dish("Salmon teriyaki rice bowl", 2, "w", "", "fish soy gluten sesame"),
        _dish("Tempura udon", 2, "w", "", "gluten egg soy fish shellfish"),
        _dish("Pork gyoza", 1, "w", "", "gluten soy sesame"),
    ],
    "ramen": [
        _dish("Tonkotsu ramen", 2, "w", "", "gluten egg soy sesame fish"),
        _dish("Spicy miso ramen", 2, "ws", "", "gluten egg soy sesame fish"),
        _dish("Vegetable ramen", 2, "w", "vegetarian", "gluten soy sesame egg"),
    ],
    "sushi": [
        _dish("Salmon and tuna sushi set", 3, "l", "", "fish soy gluten"),
        _dish("Cucumber and avocado rolls", 2, "l", "vegan", "soy gluten sesame"),
        _dish("California rolls", 2, "l", "", "fish shellfish egg soy gluten sesame"),
    ],
    "chinese": [
        _dish("Kung pao chicken", 2, "ws", "", "peanut soy gluten sesame"),
        _dish("Sweet and sour chicken", 2, "w", "", "gluten egg soy"),
        _dish("Egg fried rice", 1, "w", "vegetarian", "egg soy gluten sesame"),
        _dish("Mapo tofu", 2, "ws", "", "soy gluten sesame"),
    ],
    "cantonese": [
        _dish("Roast duck with rice", 2, "w", "", "soy gluten sesame"),
        _dish("Wonton noodle soup", 2, "wl", "", "gluten shellfish egg soy sesame"),
        _dish("Beef chow fun", 2, "w", "", "gluten soy sesame"),
        _dish("Steamed fish with ginger", 3, "wl", "", "fish soy gluten sesame"),
    ],
    "indian": [
        _dish("Chicken tikka masala", 2, "w", "", "dairy nuts"),
        _dish("Palak paneer", 2, "w", "vegetarian", "dairy nuts"),
        _dish("Chana masala", 1, "ws", "vegan", ""),
        _dish("Lamb rogan josh", 2, "ws", "", "dairy nuts"),
        _dish("Vegetable biryani", 2, "w", "vegetarian", "dairy nuts"),
    ],
    "thai": [
        _dish("Pad thai", 2, "w", "", "peanut egg fish shellfish soy gluten"),
        _dish("Green curry with chicken", 2, "ws", "", "fish shellfish"),
        _dish("Tom yum soup", 2, "wsl", "", "shellfish fish"),
        _dish("Massaman curry", 2, "w", "", "peanut fish shellfish"),
    ],
    "korean": [
        _dish("Bibimbap", 2, "w", "", "egg soy sesame gluten"),
        _dish("Korean fried chicken", 2, "ws", "", "gluten soy sesame egg"),
        _dish("Kimchi stew", 2, "ws", "", "fish shellfish soy gluten sesame"),
        _dish("Japchae noodles", 2, "w", "", "soy sesame gluten egg"),
    ],
    "vietnamese": [
        _dish("Beef pho", 2, "wl", "", "fish soy gluten"),
        _dish("Banh mi", 1, "", "", "gluten egg fish soy sesame"),
        _dish("Fresh summer rolls", 1, "l", "", "shellfish peanut fish soy"),
        _dish("Grilled pork vermicelli bowl", 2, "l", "", "fish peanut soy"),
    ],
    "burger": [
        _dish("Cheeseburger", 2, "w", "", "gluten dairy egg sesame"),
        _dish("Crispy chicken burger", 2, "w", "", "gluten egg dairy sesame"),
        _dish("Veggie burger", 2, "w", "vegetarian", "gluten soy sesame egg dairy"),
        _dish("Cheesy chips", 1, "w", "vegetarian", "dairy"),
    ],
    "sandwich": [
        _dish("Chicken Caesar wrap", 1, "", "", "gluten dairy egg fish"),
        _dish("Cheese and pickle sandwich", 1, "", "vegetarian", "gluten dairy"),
        _dish("Falafel wrap", 1, "", "vegan", "gluten sesame"),
        _dish("Tuna melt", 1, "w", "", "gluten dairy fish egg"),
    ],
    "chicken": [
        _dish("Fried chicken and fries", 2, "w", "", "gluten egg dairy"),
        _dish("Peri-peri chicken and rice", 2, "ws", "", ""),
        _dish("Buffalo wings", 2, "ws", "", "dairy gluten"),
    ],
    "kebab": [
        _dish("Doner kebab wrap", 1, "w", "", "gluten dairy sesame"),
        _dish("Chicken shish with rice", 2, "w", "", "dairy"),
        _dish("Falafel and hummus plate", 2, "l", "vegan", "sesame gluten"),
    ],
    "turkish": [
        _dish("Iskender kebab", 2, "w", "", "gluten dairy"),
        _dish("Red lentil soup", 1, "wl", "vegan", "gluten"),
        _dish("Menemen with bread", 1, "w", "vegetarian", "egg gluten dairy"),
        _dish("Mixed meze platter", 2, "l", "vegetarian", "sesame nuts dairy gluten"),
    ],
    "lebanese": [
        _dish("Chicken shawarma plate", 2, "w", "", "sesame gluten dairy"),
        _dish("Hummus with warm pitta", 1, "w", "vegan", "sesame gluten"),
        _dish("Fattoush salad", 1, "l", "vegan", "gluten sesame"),
        _dish("Lamb kofta", 2, "w", "", "gluten sesame dairy"),
    ],
    "mexican": [
        _dish("Chicken burrito", 2, "w", "", "gluten dairy"),
        _dish("Beef tacos", 2, "ws", "", "dairy gluten"),
        _dish("Bean and cheese quesadilla", 1, "w", "vegetarian", "gluten dairy"),
        _dish("Fish tacos", 2, "w", "", "fish gluten dairy egg"),
    ],
    "french": [
        _dish("French onion soup", 2, "w", "vegetarian", "gluten dairy"),
        _dish("Croque monsieur", 2, "w", "", "gluten dairy egg"),
        _dish("Steak frites", 3, "w", "", "dairy"),
        _dish("Ratatouille", 2, "wl", "vegan", ""),
    ],
    "spanish": [
        _dish("Patatas bravas", 1, "ws", "vegetarian", "egg"),
        _dish("Spanish omelette", 1, "w", "vegetarian", "egg"),
        _dish("Seafood paella", 3, "w", "", "fish shellfish"),
        _dish("Garlic prawns", 2, "ws", "", "shellfish"),
    ],
    "british": [
        _dish("Sunday roast", 3, "w", "", "gluten dairy egg"),
        _dish("Shepherd's pie", 2, "w", "", "dairy gluten"),
        _dish("Sausage and mash", 2, "w", "", "gluten dairy"),
        _dish("Full English breakfast", 2, "w", "", "gluten egg dairy soy"),
    ],
    "fish_and_chips": [
        _dish("Battered cod and chips", 2, "w", "", "fish gluten"),
        _dish("Fishcake and chips", 2, "w", "", "fish gluten egg"),
        _dish("Pie and chips", 2, "w", "", "gluten dairy egg"),
        _dish("Chip butty", 1, "w", "vegetarian", "gluten dairy"),
    ],
    "steak_house": [
        _dish("Ribeye steak and chips", 3, "w", "", "dairy"),
        _dish("Chicken Caesar salad", 2, "l", "", "gluten dairy egg fish"),
        _dish("BBQ ribs", 3, "w", "", "soy gluten"),
    ],
    "american": [
        _dish("Mac and cheese", 2, "w", "vegetarian", "gluten dairy"),
        _dish("Pancakes with maple syrup", 2, "w", "vegetarian", "gluten dairy egg"),
        _dish("Hot dog", 1, "w", "", "gluten"),
        _dish("Club sandwich", 2, "", "", "gluten egg dairy"),
    ],
    "coffee_shop": [
        _dish("Avocado toast with egg", 2, "l", "vegetarian", "gluten egg"),
        _dish("Cheese toastie", 1, "w", "vegetarian", "gluten dairy"),
        _dish("Soup of the day with bread", 1, "wl", "vegetarian", "gluten dairy"),
        _dish("Banana bread", 1, "", "vegetarian", "gluten egg dairy nuts"),
    ],
    "greek": [
        _dish("Chicken souvlaki pitta", 1, "w", "", "gluten dairy"),
        _dish("Moussaka", 2, "w", "", "dairy gluten egg"),
        _dish("Greek salad", 1, "l", "vegetarian", "dairy"),
        _dish("Spinach and feta pie", 1, "w", "vegetarian", "gluten dairy egg"),
    ],
}

ALIASES = {
    "italian_pizza": "pizza",
    "pasta": "italian",
    "dim_sum": "cantonese",
    "sichuan": "chinese",
    "curry": "indian",
    "fried_chicken": "chicken",
    "chicken_wings": "chicken",
    "shawarma": "lebanese",
    "middle_eastern": "lebanese",
    "tapas": "spanish",
    "bbq": "american",
    "steak": "steak_house",
    "breakfast": "coffee_shop",
    "coffee": "coffee_shop",
    "sandwiches": "sandwich",
    "fish_and_chip": "fish_and_chips",
    "burgers": "burger",
}


def canonical(cuisine: str) -> str | None:
    """Return the name used in CUISINES for an OSM cuisine value, or None when unmapped."""
    key = cuisine.strip().lower().replace(" ", "_")
    key = ALIASES.get(key, key)
    return key if key in CUISINES else None

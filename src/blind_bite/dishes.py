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
    ingredients: frozenset

    @property
    def pork(self) -> bool:
        return "pork" in self.ingredients


INGREDIENTS = frozenset(
    "beef pork chicken lamb duck fish shellfish egg cheese mushroom coriander onion garlic "
    "celery tomato peppers aubergine olives pickles potato rice beans tofu coconut".split()
)


def _dish(name, price, traits="", diet="", allergens="", ingredients=""):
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
        frozenset(ingredients.split()),
    )


CUISINES = {
    "italian": [
        _dish("Spaghetti carbonara", 2, "w", "", "gluten egg dairy", "pork egg cheese garlic"),
        _dish("Beef lasagne", 2, "w", "", "gluten egg dairy", "beef tomato cheese onion garlic"),
        _dish("Mushroom risotto", 2, "w", "vegetarian", "dairy", "mushroom rice cheese onion garlic"),
        _dish("Penne arrabbiata", 1, "ws", "vegan", "gluten", "tomato garlic"),
    ],
    "pizza": [
        _dish("Margherita pizza", 1, "w", "vegetarian", "gluten dairy", "tomato cheese"),
        _dish("Pepperoni pizza", 2, "ws", "", "gluten dairy", "pork tomato cheese"),
        _dish("Vegetable pizza", 2, "w", "vegetarian", "gluten dairy", "tomato cheese peppers mushroom onion olives"),
    ],
    "japanese": [
        _dish("Chicken katsu curry", 2, "w", "", "gluten egg soy", "chicken rice egg onion"),
        _dish("Salmon teriyaki rice bowl", 2, "w", "", "fish soy gluten sesame", "fish rice"),
        _dish("Tempura udon", 2, "w", "", "gluten egg soy fish shellfish", "shellfish fish onion"),
        _dish("Pork gyoza", 1, "w", "", "gluten soy sesame", "pork garlic"),
    ],
    "ramen": [
        _dish("Tonkotsu ramen", 2, "w", "", "gluten egg soy sesame fish", "pork egg onion garlic"),
        _dish("Spicy miso ramen", 2, "ws", "", "gluten egg soy sesame fish", "pork egg onion garlic"),
        _dish("Vegetable ramen", 2, "w", "vegetarian", "gluten soy sesame egg", "egg mushroom onion"),
    ],
    "sushi": [
        _dish("Salmon and tuna sushi set", 3, "l", "", "fish soy gluten", "fish rice"),
        _dish("Cucumber and avocado rolls", 2, "l", "vegan", "soy gluten sesame", "rice"),
        _dish("California rolls", 2, "l", "", "fish shellfish egg soy gluten sesame", "shellfish fish egg rice"),
    ],
    "chinese": [
        _dish("Kung pao chicken", 2, "ws", "", "peanut soy gluten sesame", "chicken garlic peppers onion"),
        _dish("Sweet and sour chicken", 2, "w", "", "gluten egg soy", "chicken peppers onion egg"),
        _dish("Egg fried rice", 1, "w", "vegetarian", "egg soy gluten sesame", "egg rice onion"),
        _dish("Mapo tofu", 2, "ws", "", "soy gluten sesame", "tofu pork garlic onion"),
    ],
    "cantonese": [
        _dish("Roast duck with rice", 2, "w", "", "soy gluten sesame", "duck rice"),
        _dish("Wonton noodle soup", 2, "wl", "", "gluten shellfish egg soy sesame", "pork shellfish egg onion"),
        _dish("Beef chow fun", 2, "w", "", "gluten soy sesame", "beef onion garlic"),
        _dish("Steamed fish with ginger", 3, "wl", "", "fish soy gluten sesame", "fish onion"),
    ],
    "indian": [
        _dish("Chicken tikka masala", 2, "w", "", "dairy nuts", "chicken tomato onion garlic coriander"),
        _dish("Palak paneer", 2, "w", "vegetarian", "dairy nuts", "cheese onion garlic tomato"),
        _dish("Chana masala", 1, "ws", "vegan", "", "beans tomato onion garlic coriander"),
        _dish("Lamb rogan josh", 2, "ws", "", "dairy nuts", "lamb tomato onion garlic"),
        _dish("Vegetable biryani", 2, "w", "vegetarian", "dairy nuts", "rice onion coriander potato"),
    ],
    "thai": [
        _dish("Pad thai", 2, "w", "", "peanut egg fish shellfish soy gluten", "egg tofu shellfish rice garlic"),
        _dish("Green curry with chicken", 2, "ws", "", "fish shellfish", "chicken coconut aubergine garlic"),
        _dish("Tom yum soup", 2, "wsl", "", "shellfish fish", "shellfish mushroom coriander tomato"),
        _dish("Massaman curry", 2, "w", "", "peanut fish shellfish", "beef potato coconut onion"),
    ],
    "korean": [
        _dish("Bibimbap", 2, "w", "", "egg soy sesame gluten", "beef egg rice mushroom garlic"),
        _dish("Korean fried chicken", 2, "ws", "", "gluten soy sesame egg", "chicken garlic"),
        _dish("Kimchi stew", 2, "ws", "", "fish shellfish soy gluten sesame", "pork tofu garlic onion pickles"),
        _dish("Japchae noodles", 2, "w", "", "soy sesame gluten egg", "beef mushroom onion garlic"),
    ],
    "vietnamese": [
        _dish("Beef pho", 2, "wl", "", "fish soy gluten", "beef onion coriander rice"),
        _dish("Banh mi", 1, "", "", "gluten egg fish soy sesame", "pork pickles coriander egg"),
        _dish("Fresh summer rolls", 1, "l", "", "shellfish peanut fish soy", "shellfish rice coriander pork"),
        _dish("Grilled pork vermicelli bowl", 2, "l", "", "fish peanut soy", "pork rice coriander pickles"),
    ],
    "burger": [
        _dish("Cheeseburger", 2, "w", "", "gluten dairy egg sesame mustard", "beef cheese onion pickles tomato"),
        _dish("Crispy chicken burger", 2, "w", "", "gluten egg dairy sesame", "chicken pickles egg"),
        _dish("Veggie burger", 2, "w", "vegetarian", "gluten soy sesame egg dairy", "beans cheese tomato pickles"),
        _dish("Cheesy chips", 1, "w", "vegetarian", "dairy", "potato cheese"),
    ],
    "sandwich": [
        _dish("Chicken Caesar wrap", 1, "", "", "gluten dairy egg fish mustard", "chicken cheese egg fish"),
        _dish("Cheese and pickle sandwich", 1, "", "vegetarian", "gluten dairy", "cheese pickles"),
        _dish("Falafel wrap", 1, "", "vegan", "gluten sesame", "beans tomato onion pickles"),
        _dish("Tuna melt", 1, "w", "", "gluten dairy fish egg", "fish cheese onion"),
    ],
    "chicken": [
        _dish("Fried chicken and fries", 2, "w", "", "gluten egg dairy", "chicken potato"),
        _dish("Peri-peri chicken and rice", 2, "ws", "", "", "chicken rice garlic peppers"),
        _dish("Buffalo wings", 2, "ws", "", "dairy gluten", "chicken cheese"),
    ],
    "kebab": [
        _dish("Doner kebab wrap", 1, "w", "", "gluten dairy sesame", "lamb onion tomato pickles"),
        _dish("Chicken shish with rice", 2, "w", "", "dairy", "chicken rice onion peppers tomato"),
        _dish("Falafel and hummus plate", 2, "l", "vegan", "sesame gluten", "beans tomato garlic pickles"),
    ],
    "turkish": [
        _dish("Iskender kebab", 2, "w", "", "gluten dairy", "lamb tomato"),
        _dish("Red lentil soup", 1, "wl", "vegan", "gluten", "beans onion"),
        _dish("Menemen with bread", 1, "w", "vegetarian", "egg gluten dairy", "egg tomato peppers onion"),
        _dish("Mixed meze platter", 2, "l", "vegetarian", "sesame nuts dairy gluten", "aubergine olives cheese beans garlic tomato"),
    ],
    "lebanese": [
        _dish("Chicken shawarma plate", 2, "w", "", "sesame gluten dairy", "chicken garlic pickles tomato"),
        _dish("Hummus with warm pitta", 1, "w", "vegan", "sesame gluten", "beans garlic"),
        _dish("Fattoush salad", 1, "l", "vegan", "gluten sesame", "tomato onion"),
        _dish("Lamb kofta", 2, "w", "", "gluten sesame dairy", "lamb onion garlic"),
    ],
    "mexican": [
        _dish("Chicken burrito", 2, "w", "", "gluten dairy", "chicken rice beans cheese onion coriander tomato"),
        _dish("Beef tacos", 2, "ws", "", "dairy gluten", "beef cheese onion coriander tomato"),
        _dish("Bean and cheese quesadilla", 1, "w", "vegetarian", "gluten dairy", "beans cheese onion peppers"),
        _dish("Fish tacos", 2, "w", "", "fish gluten dairy egg", "fish coriander onion"),
    ],
    "french": [
        _dish("French onion soup", 2, "w", "", "gluten dairy celery sulphites", "onion cheese beef celery"),
        _dish("Croque monsieur", 2, "w", "", "gluten dairy egg", "pork cheese egg"),
        _dish("Steak frites", 3, "w", "", "dairy", "beef potato"),
        _dish("Ratatouille", 2, "wl", "vegan", "", "aubergine tomato peppers onion garlic"),
    ],
    "spanish": [
        _dish("Patatas bravas", 1, "ws", "vegetarian", "egg", "potato tomato garlic"),
        _dish("Spanish omelette", 1, "w", "vegetarian", "egg", "egg potato onion"),
        _dish("Seafood paella", 3, "w", "", "fish shellfish molluscs sulphites", "shellfish fish rice peppers garlic pork"),
        _dish("Garlic prawns", 2, "ws", "", "shellfish sulphites", "shellfish garlic"),
    ],
    "british": [
        _dish("Sunday roast", 3, "w", "", "gluten dairy egg celery", "beef potato egg celery"),
        _dish("Shepherd's pie", 2, "w", "", "dairy gluten celery", "lamb potato onion celery"),
        _dish("Sausage and mash", 2, "w", "", "gluten dairy", "pork potato onion"),
        _dish("Full English breakfast", 2, "w", "", "gluten egg dairy soy", "pork egg mushroom tomato beans"),
    ],
    "fish_and_chips": [
        _dish("Battered cod and chips", 2, "w", "", "fish gluten", "fish potato"),
        _dish("Fishcake and chips", 2, "w", "", "fish gluten egg", "fish potato"),
        _dish("Pie and chips", 2, "w", "", "gluten dairy egg", "beef potato onion"),
        _dish("Chip butty", 1, "w", "vegetarian", "gluten dairy", "potato"),
    ],
    "steak_house": [
        _dish("Ribeye steak and chips", 3, "w", "", "dairy", "beef potato mushroom"),
        _dish("Chicken Caesar salad", 2, "l", "", "gluten dairy egg fish mustard", "chicken cheese egg fish pork"),
        _dish("BBQ ribs", 3, "w", "", "soy gluten", "pork"),
    ],
    "american": [
        _dish("Mac and cheese", 2, "w", "vegetarian", "gluten dairy", "cheese"),
        _dish("Pancakes with maple syrup", 2, "w", "vegetarian", "gluten dairy egg", "egg"),
        _dish("Hot dog", 1, "w", "", "gluten mustard", "pork beef pickles onion"),
        _dish("Club sandwich", 2, "", "", "gluten egg dairy mustard", "chicken pork egg tomato"),
    ],
    "coffee_shop": [
        _dish("Avocado toast with egg", 2, "l", "vegetarian", "gluten egg", "egg"),
        _dish("Cheese toastie", 1, "w", "vegetarian", "gluten dairy", "cheese"),
        _dish("Soup of the day with bread", 1, "wl", "vegetarian", "gluten dairy celery", "onion celery"),
        _dish("Banana bread", 1, "", "vegetarian", "gluten egg dairy nuts", "egg"),
    ],
    "greek": [
        _dish("Chicken souvlaki pitta", 1, "w", "", "gluten dairy", "chicken tomato onion garlic"),
        _dish("Moussaka", 2, "w", "", "dairy gluten egg", "lamb aubergine potato cheese tomato onion"),
        _dish("Greek salad", 1, "l", "vegetarian", "dairy", "tomato olives cheese onion peppers"),
        _dish("Spinach and feta pie", 1, "w", "vegetarian", "gluten dairy egg", "cheese egg onion"),
    ],
    "seafood": [
        _dish("Fish pie", 2, "w", "", "fish shellfish dairy gluten egg celery", "fish shellfish potato egg cheese celery"),
        _dish("Calamari and chips", 2, "w", "", "molluscs gluten egg", "shellfish potato garlic egg"),
        _dish("Prawn linguine", 2, "w", "", "shellfish gluten dairy egg sulphites", "shellfish garlic tomato egg"),
        _dish("Moules frites", 3, "w", "", "molluscs dairy sulphites", "shellfish potato onion garlic"),
    ],
    "caribbean": [
        _dish("Jerk chicken with rice and peas", 2, "ws", "", "soy gluten", "chicken rice beans coconut onion garlic peppers"),
        _dish("Curry goat with roti", 2, "ws", "", "gluten", "potato onion garlic"),
        _dish("Rice and peas with fried plantain", 1, "w", "vegan", "", "rice beans coconut onion garlic"),
        _dish("Beef patty and coco bread", 1, "w", "", "gluten egg dairy soy", "beef onion garlic coconut"),
    ],
    "portuguese": [
        _dish("Piri-piri chicken and chips", 2, "ws", "", "", "chicken potato garlic peppers"),
        _dish("Bacalhau a bras", 2, "w", "", "fish egg", "fish egg potato onion olives garlic"),
        _dish("Caldo verde soup", 1, "wl", "", "celery", "pork potato onion garlic celery"),
        _dish("Prego steak roll", 1, "w", "", "gluten", "beef garlic"),
    ],
    "persian": [
        _dish("Chelo kebab koobideh", 2, "w", "", "dairy", "beef lamb rice tomato onion"),
        _dish("Joojeh chicken kebab with rice", 2, "w", "", "dairy", "chicken rice tomato onion"),
        _dish("Ghormeh sabzi stew", 2, "w", "", "", "lamb beef beans onion coriander rice"),
        _dish("Kashk-e bademjan aubergine dip", 1, "", "vegetarian", "dairy gluten nuts", "aubergine onion garlic"),
    ],
    "polish": [
        _dish("Pierogi ruskie", 2, "w", "vegetarian", "gluten egg dairy", "potato cheese onion egg"),
        _dish("Bigos hunter's stew", 2, "w", "", "gluten sulphites", "pork beef mushroom onion pickles"),
        _dish("Zurek soup with sausage and egg", 1, "w", "", "gluten egg dairy celery", "pork egg garlic potato celery"),
        _dish("Schnitzel with potatoes", 2, "w", "", "gluten egg dairy", "pork potato egg"),
    ],
    "nepalese": [
        _dish("Chicken momo dumplings", 1, "w", "", "gluten soy sesame", "chicken onion garlic coriander tomato"),
        _dish("Dal bhat set", 2, "w", "vegetarian", "dairy", "rice beans onion garlic coriander tomato potato"),
        _dish("Thukpa noodle soup", 2, "wsl", "", "gluten soy egg", "chicken egg onion garlic coriander"),
        _dish("Vegetable chowmein", 1, "w", "vegetarian", "gluten soy egg sesame", "egg onion garlic peppers"),
    ],
    "malaysian": [
        _dish("Nasi goreng", 2, "ws", "", "egg fish shellfish peanut soy gluten", "rice egg chicken shellfish fish onion garlic"),
        _dish("Chicken satay with peanut sauce", 2, "w", "", "peanut shellfish soy gluten", "chicken onion garlic coconut"),
        _dish("Laksa", 2, "wsl", "", "shellfish fish gluten egg soy nuts peanut", "shellfish fish egg coconut tofu garlic onion coriander"),
        _dish("Roti canai with curry sauce", 1, "w", "", "gluten dairy egg", "beans onion garlic coconut egg"),
    ],
    "vegan": [
        _dish("Vegan burger with chips", 2, "w", "vegan", "gluten soy sesame", "beans potato onion tomato pickles"),
        _dish("Buddha bowl with tahini", 2, "l", "vegan", "sesame soy gluten", "rice beans tofu"),
        _dish("Chickpea and coconut curry", 2, "ws", "vegan", "", "beans coconut tomato onion garlic coriander rice"),
        _dish("Vegan katsu curry", 2, "w", "vegan", "gluten soy sesame", "rice tofu onion potato"),
    ],
    "vegetarian": [
        _dish("Halloumi and falafel wrap", 1, "", "vegetarian", "gluten dairy sesame", "cheese beans tomato onion pickles"),
        _dish("Vegetable lasagne", 2, "w", "vegetarian", "gluten egg dairy", "tomato cheese onion garlic peppers aubergine mushroom"),
        _dish("Mushroom stroganoff with rice", 2, "w", "vegetarian", "dairy gluten", "mushroom rice onion garlic"),
        _dish("Vegetable stir-fry noodles", 1, "w", "vegetarian", "gluten soy sesame egg", "egg onion garlic peppers mushroom"),
    ],
    # Cuisines that OpenStreetMap uses often enough that leaving them out quietly
    # drops whole streets of restaurants.
    "asian": [
        _dish("Teriyaki chicken rice bowl", 2, "w", "", "soy gluten sesame", "chicken rice onion garlic"),
        _dish("Sweet chilli chicken noodles", 2, "ws", "", "gluten soy sesame", "chicken peppers onion garlic"),
        _dish("Vegetable spring rolls", 1, "w", "vegetarian", "gluten soy egg", "egg onion"),
        _dish("Crispy chilli tofu rice", 2, "ws", "vegan", "soy sesame", "tofu rice peppers garlic"),
        _dish("Miso soup with tofu", 1, "wl", "", "soy fish", "tofu onion"),
    ],
    "bubble_tea": [
        _dish("Brown sugar milk tea", 1, "l", "vegetarian", "dairy", ""),
        _dish("Taro milk tea", 2, "l", "vegetarian", "dairy", ""),
        _dish("Fruit tea with popping boba", 2, "l", "vegan", "", ""),
        _dish("Matcha latte", 2, "l", "vegetarian", "dairy", ""),
        _dish("Karaage chicken bites", 2, "w", "", "gluten egg soy", "chicken garlic"),
    ],
    "noodle": [
        _dish("Beef noodle soup", 2, "w", "", "gluten soy celery", "beef onion garlic celery"),
        _dish("Spicy peanut noodles", 1, "ws", "vegan", "gluten peanut soy sesame", "garlic onion"),
        _dish("Vegetable udon stir-fry", 2, "w", "vegetarian", "gluten soy", "mushroom onion peppers"),
        _dish("Prawn noodle soup", 2, "w", "", "gluten shellfish fish", "shellfish onion garlic"),
    ],
    "mediterranean": [
        _dish("Grilled chicken and halloumi plate", 2, "w", "", "dairy", "chicken cheese tomato onion"),
        _dish("Hummus and grilled vegetable plate", 2, "wl", "vegan", "sesame", "beans tomato aubergine garlic"),
        _dish("Grilled sea bass with salad", 3, "wl", "", "fish", "fish tomato onion"),
        _dish("Stuffed vine leaves", 1, "l", "vegan", "", "rice onion"),
    ],
    "dessert": [
        _dish("Glazed ring doughnut", 1, "l", "vegetarian", "gluten dairy egg soy", ""),
        _dish("Gelato cup", 1, "l", "vegetarian", "dairy", ""),
        _dish("Chocolate brownie", 2, "", "vegetarian", "gluten dairy egg", ""),
        _dish("Waffle with ice cream", 2, "w", "vegetarian", "gluten dairy egg", ""),
        _dish("Crepe with chocolate sauce", 1, "wl", "vegetarian", "gluten dairy egg", ""),
    ],
    "salad": [
        _dish("Grilled chicken salad bowl", 2, "l", "", "mustard celery", "chicken tomato onion celery"),
        _dish("Falafel and quinoa bowl", 2, "l", "vegan", "sesame", "beans tomato onion"),
        _dish("Poke-style salmon bowl", 3, "l", "", "fish soy sesame", "fish rice"),
        _dish("Green smoothie", 1, "l", "vegan", "celery", "celery"),
    ],
    "pie_shop": [
        _dish("Steak and ale pie with mash", 2, "w", "", "gluten dairy sulphites celery", "beef potato onion celery"),
        _dish("Chicken and mushroom pie", 2, "w", "", "gluten dairy celery", "chicken mushroom onion celery"),
        _dish("Cheese and onion pasty", 1, "w", "vegetarian", "gluten dairy egg", "cheese onion potato"),
        _dish("Mince and onion pie with gravy", 2, "w", "", "gluten celery", "beef onion celery"),
    ],
    "latin_american": [
        _dish("Ceviche with sweet potato", 2, "l", "", "fish", "fish potato onion coriander"),
        _dish("Lomo saltado", 3, "w", "", "soy gluten", "beef potato onion tomato"),
        _dish("Empanada", 1, "w", "", "gluten dairy egg", "beef onion"),
        _dish("Feijoada with rice", 2, "w", "", "", "pork beans rice onion"),
    ],
    "african": [
        _dish("Jollof rice with chicken", 2, "ws", "", "", "chicken rice tomato onion peppers"),
        _dish("Egusi soup with pounded yam", 2, "w", "", "", "onion tomato"),
        _dish("Suya skewers", 2, "ws", "", "peanut", "beef onion garlic"),
        _dish("Injera with lentil stew", 2, "w", "vegan", "", "beans onion garlic"),
    ],
}

# Dishes that only make sense on a British menu. Outside Britain they read as a
# mistake, so the picker skips them there; every cuisine above keeps at least one
# other dish, so no cuisine disappears from the list.
UK_ONLY = frozenset({
    "Cheese and pickle sandwich",
    "Cheesy chips",
    "Chip butty",
    "Cheese and onion pasty",
    "Cheese toastie",
    "Pie and chips",
    "Full English breakfast",
    "Steak and ale pie with mash",
    "Mince and onion pie with gravy",
    "Sunday roast",
    "Sausage and mash",
})

MEAL_FIT = {
    "breakfast": {
        "Full English breakfast", "Pancakes with maple syrup", "Avocado toast with egg", "Cheese toastie",
        "Banana bread", "Menemen with bread", "Spanish omelette", "Crepe with chocolate sauce",
    },
    "lunch": {
        "Chicken Caesar wrap", "Cheese and pickle sandwich", "Falafel wrap", "Tuna melt", "Club sandwich",
        "Banh mi", "Fresh summer rolls", "Grilled pork vermicelli bowl", "Beef pho", "Tom yum soup",
        "Red lentil soup", "Soup of the day with bread", "Fattoush salad", "Greek salad",
        "Chicken Caesar salad", "Salmon teriyaki rice bowl", "Chicken katsu curry", "Bibimbap",
        "Chicken burrito", "Chicken souvlaki pitta", "Hummus with warm pitta", "Falafel and hummus plate",
        "French onion soup", "Wonton noodle soup", "Mixed meze platter", "Cucumber and avocado rolls",
        "Salmon and tuna sushi set", "California rolls", "Vegetable ramen", "Chana masala",
        "Halloumi and falafel wrap", "Buddha bowl with tahini", "Prego steak roll", "Beef patty and coco bread",
        "Chicken momo dumplings", "Thukpa noodle soup", "Caldo verde soup", "Roti canai with curry sauce",
        "Grilled chicken salad bowl", "Falafel and quinoa bowl", "Poke-style salmon bowl",
        "Beef noodle soup", "Vegetable spring rolls", "Miso soup with tofu", "Cheese and onion pasty",
    },
    "dinner": {
        "Sunday roast", "Steak frites", "Ribeye steak and chips", "BBQ ribs", "Lamb rogan josh",
        "Chicken tikka masala", "Massaman curry", "Green curry with chicken", "Seafood paella", "Moussaka",
        "Shepherd's pie", "Beef lasagne", "Spaghetti carbonara", "Mushroom risotto", "Lamb kofta",
        "Iskender kebab", "Roast duck with rice", "Steamed fish with ginger", "Kung pao chicken",
        "Mapo tofu", "Beef chow fun", "Kimchi stew", "Garlic prawns", "Ratatouille", "Palak paneer",
        "Vegetable biryani", "Chicken shawarma plate", "Tonkotsu ramen", "Pad thai", "Japchae noodles",
        "Fish pie", "Prawn linguine", "Moules frites", "Curry goat with roti", "Bacalhau a bras",
        "Chelo kebab koobideh", "Joojeh chicken kebab with rice", "Ghormeh sabzi stew", "Bigos hunter's stew",
        "Schnitzel with potatoes", "Dal bhat set", "Laksa", "Vegetable lasagne", "Chickpea and coconut curry",
        "Lomo saltado", "Steak and ale pie with mash", "Chicken and mushroom pie",
        "Mince and onion pie with gravy", "Jollof rice with chicken", "Egusi soup with pounded yam",
        "Feijoada with rice", "Ceviche with sweet potato", "Teriyaki chicken rice bowl",
        "Crispy chilli tofu rice", "Grilled chicken and halloumi plate", "Grilled sea bass with salad",
        "Prawn noodle soup", "Spicy peanut noodles", "Suya skewers", "Injera with lentil stew",
        "Hummus and grilled vegetable plate", "Stuffed vine leaves",
    },
    "late": {
        "Doner kebab wrap", "Cheeseburger", "Crispy chicken burger", "Cheesy chips", "Chip butty",
        "Pepperoni pizza", "Margherita pizza", "Vegetable pizza", "Fried chicken and fries", "Buffalo wings",
        "Korean fried chicken", "Hot dog", "Battered cod and chips", "Tonkotsu ramen", "Spicy miso ramen",
        "Mac and cheese", "Chicken shish with rice", "Pie and chips", "Beef tacos", "Patatas bravas",
        "Vegan burger with chips", "Piri-piri chicken and chips",
        "Glazed ring doughnut", "Chocolate brownie", "Karaage chicken bites",
        "Waffle with ice cream", "Gelato cup",
    },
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
    "pakistani": "indian",
    "bangladeshi": "indian",
    "jamaican": "caribbean",
    "nepali": "nepalese",
    "himalayan": "nepalese",
    "iranian": "persian",
    "indonesian": "malaysian",
    "brunch": "coffee_shop",
    "cafe": "coffee_shop",
    # Values that OpenStreetMap uses in the wild but that have no dish list of
    # their own. Sending them to the nearest honest bucket is better than
    # pretending the restaurant does not exist.
    "east_asian": "asian",
    "asian_fusion": "asian",
    "pan_asian": "asian",
    "taiwanese": "asian",
    "boba": "bubble_tea",
    "bubble_tea_shop": "bubble_tea",
    "noodles": "noodle",
    "udon": "noodle",
    "donut": "dessert",
    "doughnut": "dessert",
    "doughnuts": "dessert",
    "gelato": "dessert",
    "ice_cream": "dessert",
    "ice_cream_parlour": "dessert",
    "cake": "dessert",
    "waffle": "dessert",
    "crepe": "dessert",
    "crepes": "dessert",
    "macaron": "dessert",
    "macaroons": "dessert",
    "patisserie": "dessert",
    "salad_bar": "salad",
    "juice": "salad",
    "juice_bar": "salad",
    "poke": "salad",
    "pie_and_mash": "pie_shop",
    "pies": "pie_shop",
    "pasty": "pie_shop",
    "pastie": "pie_shop",
    "english": "british",
    "irish": "british",
    "scottish": "british",
    "tex-mex": "mexican",
    "tex_mex": "mexican",
    "burrito": "mexican",
    "tacos": "mexican",
    "arab": "lebanese",
    "syrian": "lebanese",
    "falafel": "lebanese",
    "barbecue": "american",
    "bagel": "sandwich",
    "deli": "sandwich",
    "hotpot": "chinese",
    "peruvian": "latin_american",
    "argentinian": "latin_american",
    "brazilian": "latin_american",
    "cuban": "latin_american",
    "nigerian": "african",
    "ghanaian": "african",
    "ethiopian": "african",
    "kenyan": "african",
    "singaporean": "asian",
    "cambodian": "asian",
    "filipino": "asian",
    "japan": "japanese",
    "hawaiian": "american",
    "hot_dog": "american",
    "bar_and_grill": "american",
    "grill": "american",
    "pie": "pie_shop",
    "fish": "seafood",
    "tea": "coffee_shop",
    "teahouse": "coffee_shop",
    "empanada": "latin_american",
    "yoghurt": "dessert",
    "yogurt": "dessert",
    "chocolate": "dessert",
    "snacks": "sandwich",
}


def canonical(cuisine: str) -> str | None:
    """Return the name used in CUISINES for an OSM cuisine value, or None when unmapped."""
    key = cuisine.strip().lower().replace(" ", "_")
    key = ALIASES.get(key, key)
    return key if key in CUISINES else None

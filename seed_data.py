from wardrobe import add_user, add_item, add_preference, list_items, wardrobe_summary

user_id = add_user("Shishir", "Delhi")

my_clothes = [
    # (name, category, color, pattern, formality, season)
    ("Black Polo t-shirt", "top", "black", "plain", "smart-casual", "summer"),
    ("White Polo t-shirt", "top", "white", "plain", "smart-casual", "summer"),
    ("Blue graphic t-shirt", "top", "blue", "printed", "casual", "all"),
    ("Light blue linen shirt", "top", "light blue", "plain", "formal", "all"),
    ("Brown Polo t-shirt", "top", "brown", "plain", "smart-casual", "summer"),
    ("Black baggy jeans", "bottom", "black", "plain", "smart-casual", "all"),
    ("Blue baggy denim jeans", "bottom", "blue", "plain", "casual", "all"),
    ("Dark blue barrel jeans", "bottom", "dark blue", "plain", "smart-casual", "all"),
    ("Dark green formal trousers", "bottom", "dark green", "plain", "smart-casual", "all"),
    ("Pink kurta", "ethnic", "pink", "embroidered", "festive", "all"),
    ("Dark blue sneakers", "footwear", "dark blue", "plain", "casual", "all"),
    ("Black formal shoes", "footwear", "black", "plain", "formal", "all"),
    ("Brown sandals", "footwear", "brown", "plain", "casual", "monsoon"),
    ("Padded Short Blouson", "outerwear", "dark brown", "plain", "smart-casual", "winter"),
    ("Black analog watch", "accessory", "black", "plain", "smart-casual", "all"),
]

for name, category, color, pattern, formality, season in my_clothes:
    add_item(user_id, name, category, color, pattern, formality, season)

add_preference(user_id, "like", "color", "navy")
add_preference(user_id, "avoid", "color", "neon green")
add_preference(user_id, "avoid", "style", "very baggy fits")

print(f"Added {len(my_clothes)} items for user {user_id}\n")

print("Wardrobe summary:")
for row in wardrobe_summary(user_id):
    print(f"  {row['category']}: {row['total']}")

print("\nAll tops:")
for item in list_items(user_id, category="top"):
    print(f"  [{item['id']}] {item['name']} ({item['color']}, {item['formality']})")
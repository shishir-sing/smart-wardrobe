from database import create_tables
from wardrobe import add_user, add_preference

create_tables()
user_id = add_user("Shishir", "Delhi")

add_preference(user_id, "like", "color", "navy")
add_preference(user_id, "avoid", "color", "neon green")
add_preference(user_id, "avoid", "style", "very baggy fits")

print(f"Fresh database ready. User id: {user_id}")
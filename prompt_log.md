gemini-2.5-flash: retired for new users (404)
gemini-3.8-flash: hung, timed out (504)
gemini-3.5-flash: overloaded (503)
gemini-3.5-flash-lite: worked → added a fallback chain
Ungrounded → generic advice, invented items
Grounded → real items with IDs, but violated “avoid baggy” (preferences not in prompt) and ignored the festive kurta
Your result after adding style + formality rules
Dogfooding: even I didn’t want to photograph 25 items in one go. Setup must be gradual
        occasion + weather + wardrobe (SQL) + preferences (SQL)
        → prompt → Gemini (JSON, 3 outfits)
        → Python validation → rejected ones dropped
        → saved to outfits + outfit_items tables → shown to you
Usability: I typed item names instead of IDs, so I changed the input to accept both. Users think in names, not database IDs.
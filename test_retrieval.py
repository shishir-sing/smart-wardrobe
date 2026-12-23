from retriever import retrieve

query = input("Describe the occasion and weather: ")
items, rules = retrieve(1, query)

print("\nRetrieved items (higher score = more relevant):")
for item in sorted(items, key=lambda i: i["score"], reverse=True):
    print(f"  {item['score']:.3f}  [{item['category']}] {item['name']}")

print("\nRetrieved style rules:")
for rule in rules:
    print(f"  - {rule}")
    